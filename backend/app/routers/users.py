"""Staff user administration: list, create, update, suspend, roles."""
from __future__ import annotations

import secrets
import string

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import client_ip, require_permission
from ..models import Role, User, UserRole, utcnow
from ..rbac import ROLE_DESCRIPTIONS, STAFF_ROLES
from ..security import hash_password, validate_password_policy
from ..serializers import user_dto

router = APIRouter(prefix="/users", tags=["users (staff)"])


class UserCreateIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    roles: list[str] = Field(min_length=1)
    send_reset: bool = True  # initial password is generated, shown once to the creating admin


class UserUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    is_active: bool | None = None


class RolesIn(BaseModel):
    roles: list[str] = Field(min_length=1)


def _temp_password() -> str:
    alphabet = string.ascii_letters + string.digits
    return "Tbc-" + "".join(secrets.choice(alphabet) for _ in range(12)) + "#7"


@router.get("")
def list_users(q: str = "", role: str = "", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
               db: Session = Depends(get_db), _admin: User = Depends(require_permission("user.view"))):
    stmt = select(User)
    if q:
        stmt = stmt.where(or_(User.email.ilike(f"%{q}%"), User.full_name.ilike(f"%{q}%")))
    if role:
        stmt = stmt.join(UserRole, UserRole.user_id == User.id).join(Role, Role.id == UserRole.role_id).where(Role.name == role)
    total = len(db.execute(stmt).scalars().all())
    users = db.execute(stmt.order_by(User.id).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [user_dto(db, u) for u in users], "page": page, "page_size": page_size, "total": total,
            "pages": (total + page_size - 1) // page_size}


@router.get("/roles")
def list_roles(db: Session = Depends(get_db), _admin: User = Depends(require_permission("user.view"))):
    roles = db.execute(select(Role).order_by(Role.id)).scalars().all()
    return [{"name": r.name, "description": r.description or ROLE_DESCRIPTIONS.get(r.name, ""), "is_system": r.is_system} for r in roles]


@router.post("", status_code=201)
def create_user(body: UserCreateIn, request: Request, db: Session = Depends(get_db),
                admin: User = Depends(require_permission("user.create"))):
    if db.execute(select(User).where(User.email == body.email.lower())).scalars().first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    role_rows = db.execute(select(Role).where(Role.name.in_(body.roles))).scalars().all()
    found = {r.name for r in role_rows}
    missing = set(body.roles) - found
    if missing:
        raise HTTPException(status_code=422, detail=f"Unknown roles: {', '.join(sorted(missing))}")
    is_staff = any(r.name in STAFF_ROLES for r in role_rows)
    password = _temp_password()
    user = User(email=body.email.lower(), full_name=body.full_name.strip(),
                password_hash=hash_password(password), is_staff=is_staff)
    db.add(user)
    db.flush()
    for r in role_rows:
        db.add(UserRole(user_id=user.id, role_id=r.id))
    db.commit()
    audit(db, user_id=admin.id, action="user.create", entity_type="user", entity_id=user.id,
          detail={"email": user.email, "roles": body.roles}, ip_address=client_ip(request))
    db.commit()
    result = user_dto(db, user)
    if body.send_reset:
        # Shown ONCE to the creating administrator; never stored in plain text, never logged.
        result["initial_password"] = password
        result["notice"] = "Share this one-time password securely; the user must change it at first login."
    return result


@router.patch("/{user_id}")
def update_user(user_id: int, body: UserUpdateIn, request: Request, db: Session = Depends(get_db),
                admin: User = Depends(require_permission("user.update"))):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    changes = {}
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
        changes["full_name"] = user.full_name
    if body.is_active is not None and body.is_active is False:
        raise HTTPException(status_code=400, detail="Use the suspend endpoint for deactivation (audited workflow).")
    db.commit()
    audit(db, user_id=admin.id, action="user.update", entity_type="user", entity_id=user.id, detail=changes, ip_address=client_ip(request))
    db.commit()
    return user_dto(db, user)


@router.post("/{user_id}/suspend")
def suspend_user(user_id: int, request: Request, db: Session = Depends(get_db),
                 admin: User = Depends(require_permission("user.suspend"))):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot suspend your own account.")
    user.is_active = False
    from ..models import AuthSession
    for s in db.execute(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))).scalars():
        s.revoked_at = utcnow()
    db.commit()
    audit(db, user_id=admin.id, action="user.suspend", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
    db.commit()
    return user_dto(db, user)


@router.post("/{user_id}/reactivate")
def reactivate_user(user_id: int, request: Request, db: Session = Depends(get_db),
                    admin: User = Depends(require_permission("user.suspend"))):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    user.is_active = True
    db.commit()
    audit(db, user_id=admin.id, action="user.reactivate", entity_type="user", entity_id=user.id, ip_address=client_ip(request))
    db.commit()
    return user_dto(db, user)


@router.put("/{user_id}/roles")
def set_roles(user_id: int, body: RolesIn, request: Request, db: Session = Depends(get_db),
              admin: User = Depends(require_permission("role.assign"))):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    role_rows = db.execute(select(Role).where(Role.name.in_(body.roles))).scalars().all()
    missing = set(body.roles) - {r.name for r in role_rows}
    if missing:
        raise HTTPException(status_code=422, detail=f"Unknown roles: {', '.join(sorted(missing))}")
    for link in db.execute(select(UserRole).where(UserRole.user_id == user.id)).scalars():
        db.delete(link)
    db.flush()
    for r in role_rows:
        db.add(UserRole(user_id=user.id, role_id=r.id))
    user.is_staff = any(r.name in STAFF_ROLES for r in role_rows)
    db.commit()
    audit(db, user_id=admin.id, action="user.roles_set", entity_type="user", entity_id=user.id,
          detail={"roles": body.roles}, ip_address=client_ip(request))
    db.commit()
    return user_dto(db, user)
