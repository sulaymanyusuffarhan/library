"""Authentication: registration, login, refresh, logout, profile, devices."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import get_settings
from ..db import get_db
from ..deps import auth_limiter, client_ip, get_current_user, get_db as _gdb, user_roles
from ..models import AuthSession, Device, MfaCredential, Role, User, UserRole, utcnow
from ..security import (create_access_token, create_mfa_token, decode_access_token, decode_mfa_token,
                        generate_totp_secret, hash_password, hash_token, new_refresh_token,
                        otpauth_url, refresh_expiry, validate_password_policy, verify_password, verify_totp)
from ..serializers import user_dto

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=10, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    totp_code: str | None = Field(default=None, pattern=r"^\d{6}$")


class MfaChallengeIn(BaseModel):
    mfa_token: str
    totp_code: str = Field(pattern=r"^\d{6}$")


class MfaEnrollIn(BaseModel):
    mfa_token: str


class RefreshIn(BaseModel):
    refresh_token: str


class ProfileIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    current_password: str | None = None
    new_password: str | None = Field(default=None, min_length=10, max_length=128)
    date_of_birth: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$", max_length=10)
    mobile: str | None = Field(default=None, min_length=7, max_length=40, pattern=r"^[0-9+().\- \t]+$")


class PinIn(BaseModel):
    pin: str = Field(pattern=r"^\d{4,6}$")


class PinVerifyIn(BaseModel):
    pin: str = Field(pattern=r"^\d{4,6}$")


class DeviceIn(BaseModel):
    name: str = Field(default="", max_length=120)
    platform: str = Field(default="", max_length=40)
    fingerprint: str = Field(default="", max_length=120)


def _issue_session(db: Session, user: User, request: Request, *, mfa: bool = False) -> dict:
    roles = [r.name for r in user_roles(db, user)]
    access, _exp = create_access_token(user.id, roles, mfa=mfa)
    refresh = new_refresh_token()
    db.add(AuthSession(user_id=user.id, token_hash=hash_token(refresh), expires_at=refresh_expiry(),
                       ip_address=client_ip(request), user_agent=request.headers.get("user-agent", "")[:300]))
    db.commit()
    return {"access_token": access, "token_type": "bearer", "refresh_token": refresh,
            "expires_in_minutes": get_settings().ACCESS_TOKEN_TTL_MINUTES, "user": user_dto(db, user)}


def _privileged_roles(db: Session, user: User) -> list[str]:
    # Every staff role is privileged; only public_viewer/premium_subscriber are exempt.
    exempt = {"public_viewer", "premium_subscriber"}
    return sorted({r.name for r in user_roles(db, user)} - exempt) if user.is_staff else []


def _requires_mfa(db: Session, user: User) -> bool:
    return get_settings().MFA_ENFORCE_FOR_PRIVILEGED and bool(_privileged_roles(db, user))


def _get_viewer_role(db: Session) -> Role:
    role = db.execute(select(Role).where(Role.name == "public_viewer")).scalars().first()
    if role is None:
        raise HTTPException(status_code=500, detail="System roles not seeded. Run the seed script.")
    return role


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    auth_limiter.check(f"register:{client_ip(request)}", 5, 300)
    policy_error = validate_password_policy(body.password)
    if policy_error:
        raise HTTPException(status_code=422, detail=policy_error)
    if db.execute(select(User).where(User.email == body.email.lower())).scalars().first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(email=body.email.lower(), full_name=body.full_name.strip(),
                password_hash=hash_password(body.password), is_staff=False)
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=_get_viewer_role(db).id))
    db.commit()
    audit(db, user_id=user.id, action="auth.register", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
    db.commit()
    return _issue_session(db, user, request)


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    auth_limiter.check(f"login:{client_ip(request)}", 10, 300)
    user = db.execute(select(User).where(User.email == body.email.lower())).scalars().first()
    # constant-ish behaviour: same error for unknown email and bad password
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account suspended. Contact TBC support.")
    mfa_required = _requires_mfa(db, user)
    credential = db.execute(select(MfaCredential).where(MfaCredential.user_id == user.id)).scalars().first()
    if mfa_required:
        if credential is None or not credential.enabled:
            return {"mfa_enrollment_required": True, "mfa_token": create_mfa_token(user.id, purpose="enroll"),
                    "message": "MFA enrolment is required for staff roles before a session can be issued."}
        if not body.totp_code:
            return {"mfa_required": True, "mfa_token": create_mfa_token(user.id, purpose="challenge")}
        if not verify_totp(credential.secret, body.totp_code):
            audit(db, user_id=user.id, action="auth.mfa_failed", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
            db.commit()
            raise HTTPException(status_code=401, detail="Invalid authenticator code.")
        credential.last_used_at = utcnow()
    user.last_login_at = utcnow()
    db.commit()
    audit(db, user_id=user.id, action="auth.login", entity_type="user", entity_id=user.id, ip_address=client_ip(request),
          detail={"mfa": mfa_required})
    db.commit()
    return _issue_session(db, user, request, mfa=mfa_required)


@router.post("/mfa/challenge")
def mfa_challenge(body: MfaChallengeIn, request: Request, db: Session = Depends(get_db)):
    payload = decode_mfa_token(body.mfa_token, purpose="challenge")
    if payload is None:
        raise HTTPException(status_code=401, detail="MFA challenge expired or invalid.")
    user = db.get(User, int(payload["sub"]))
    credential = db.execute(select(MfaCredential).where(MfaCredential.user_id == user.id)).scalars().first() if user else None
    if user is None or not user.is_active or credential is None or not credential.enabled:
        raise HTTPException(status_code=401, detail="MFA credential unavailable.")
    if not verify_totp(credential.secret, body.totp_code):
        raise HTTPException(status_code=401, detail="Invalid authenticator code.")
    credential.last_used_at = utcnow()
    user.last_login_at = utcnow()
    db.commit()
    audit(db, user_id=user.id, action="auth.mfa_challenge", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
    db.commit()
    return _issue_session(db, user, request, mfa=True)


@router.post("/mfa/enroll")
def mfa_enroll(body: MfaEnrollIn, request: Request, db: Session = Depends(get_db)):
    # Accepts the short-lived enrolment token issued only after password verification.
    token = body.mfa_token
    payload = decode_mfa_token(token, purpose="enroll")
    if payload is None:
        raise HTTPException(status_code=401, detail="MFA enrolment token expired or invalid.")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active or not _requires_mfa(db, user):
        raise HTTPException(status_code=403, detail="MFA self-enrolment is for active staff roles only.")
    credential = db.execute(select(MfaCredential).where(MfaCredential.user_id == user.id)).scalars().first()
    if credential and credential.enabled:
        raise HTTPException(status_code=409, detail="MFA is already enabled for this account.")
    secret = generate_totp_secret()
    if credential is None:
        credential = MfaCredential(user_id=user.id, secret=secret, enabled=False)
        db.add(credential)
    else:
        credential.secret = secret
        credential.enabled = False
    db.commit()
    audit(db, user_id=user.id, action="auth.mfa_enroll_start", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
    db.commit()
    return {"secret": secret, "otpauth_url": otpauth_url(secret, user.email), "issuer": "TBC MAX", "account": user.email}


@router.post("/mfa/enable")
def mfa_enable(body: MfaChallengeIn, request: Request, db: Session = Depends(get_db)):
    payload = decode_mfa_token(body.mfa_token, purpose="enroll")
    if payload is None:
        raise HTTPException(status_code=401, detail="MFA enrolment token expired or invalid.")
    user = db.get(User, int(payload["sub"]))
    credential = db.execute(select(MfaCredential).where(MfaCredential.user_id == user.id)).scalars().first() if user else None
    if user is None or credential is None:
        raise HTTPException(status_code=404, detail="Start MFA enrolment before enabling it.")
    if not verify_totp(credential.secret, body.totp_code):
        raise HTTPException(status_code=401, detail="Invalid authenticator code.")
    credential.enabled = True
    credential.enrolled_at = utcnow()
    credential.last_used_at = utcnow()
    user.mfa_enabled = True
    db.commit()
    audit(db, user_id=user.id, action="auth.mfa_enabled", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
    db.commit()
    return _issue_session(db, user, request, mfa=True)


@router.post("/refresh")
def refresh(body: RefreshIn, request: Request, db: Session = Depends(get_db)):
    auth_limiter.check(f"refresh:{client_ip(request)}", 30, 300)
    session = db.execute(select(AuthSession).where(AuthSession.token_hash == hash_token(body.refresh_token))).scalars().first()
    if session is None or session.revoked_at is not None or session.expires_at < utcnow():
        raise HTTPException(status_code=401, detail="Refresh token invalid or expired.")
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Account unavailable.")
    # rotate: revoke old session, issue new pair
    session.revoked_at = utcnow()
    result = _issue_session(db, user, request)
    audit(db, user_id=user.id, action="auth.refresh", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
    db.commit()
    return result


@router.post("/logout")
def logout(request: Request, body: RefreshIn | None = None, db: Session = Depends(get_db),
           user: User = Depends(get_current_user)):
    if body and body.refresh_token:
        session = db.execute(select(AuthSession).where(AuthSession.token_hash == hash_token(body.refresh_token))).scalars().first()
        if session and session.user_id == user.id:
            session.revoked_at = utcnow()
    db.commit()
    audit(db, user_id=user.id, action="auth.logout", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
    db.commit()
    return {"ok": True}


@router.get("/me")
def me(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from ..deps import user_permission_codenames
    return {**user_dto(db, user), "permissions": sorted(user_permission_codenames(db, user))}


@router.patch("/me")
def update_me(body: ProfileIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if body.full_name:
        user.full_name = body.full_name.strip()
    if body.date_of_birth is not None:
        try:
            parsed = dt.date.fromisoformat(body.date_of_birth)
        except ValueError:
            raise HTTPException(status_code=422, detail="date_of_birth must be an ISO date (YYYY-MM-DD).")
        if parsed > dt.date.today():
            raise HTTPException(status_code=422, detail="date_of_birth cannot be in the future.")
        user.date_of_birth = parsed
    if body.mobile is not None:
        user.mobile = body.mobile.strip() or None
    if body.new_password:
        if not body.current_password or not verify_password(body.current_password, user.password_hash):
            raise HTTPException(status_code=400, detail="Current password required to set a new password.")
        policy_error = validate_password_policy(body.new_password)
        if policy_error:
            raise HTTPException(status_code=422, detail=policy_error)
        user.password_hash = hash_password(body.new_password)
        # revoke all refresh sessions on password change
        for s in db.execute(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))).scalars():
            s.revoked_at = utcnow()
    db.commit()
    audit(db, user_id=user.id, action="auth.profile_update", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
    db.commit()
    return user_dto(db, user)


@router.post("/devices", status_code=201)
def register_device(body: DeviceIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Register/refresh a device for entitlement device-limit enforcement."""
    device = None
    if body.fingerprint:
        device = db.execute(select(Device).where(Device.user_id == user.id, Device.fingerprint == body.fingerprint)).scalars().first()
    if device is None:
        device = Device(user_id=user.id, name=body.name, platform=body.platform, fingerprint=body.fingerprint)
        db.add(device)
    else:
        device.name = body.name or device.name
        device.platform = body.platform or device.platform
        device.last_seen_at = utcnow()
    db.commit()
    db.refresh(device)
    return {"id": device.id, "name": device.name, "platform": device.platform}


@router.get("/devices")
def my_devices(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.execute(select(Device).where(Device.user_id == user.id).order_by(Device.last_seen_at.desc())).scalars().all()
    return {"items": [{"id": d.id, "name": d.name, "platform": d.platform,
                       "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
                       "created_at": d.created_at.isoformat() if d.created_at else None} for d in rows]}


@router.delete("/devices/{device_id}", status_code=204)
def delete_device(device_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    device = db.execute(select(Device).where(Device.id == device_id, Device.user_id == user.id)).scalars().first()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found.")
    db.delete(device)
    db.commit()
    audit(db, user_id=user.id, action="auth.device_remove", entity_type="device", entity_id=device_id, ip_address=client_ip(request))
    db.commit()
    return None


def _hash_pin(pin: str) -> str:
    return hash_password(pin)


@router.post("/pin", status_code=201)
def set_pin(body: PinIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    user.profile_pin_hash = _hash_pin(body.pin)
    db.commit()
    audit(db, user_id=user.id, action="auth.pin_set", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
    db.commit()
    return {"pin_set": True}


@router.post("/pin/verify")
def verify_pin(body: PinVerifyIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not user.profile_pin_hash:
        raise HTTPException(status_code=400, detail="No profile PIN is set.")
    ok = verify_password(body.pin, user.profile_pin_hash)
    return {"ok": ok}


@router.delete("/pin", status_code=204)
def clear_pin(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    user.profile_pin_hash = None
    db.commit()
    audit(db, user_id=user.id, action="auth.pin_clear", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
    db.commit()
    return None
