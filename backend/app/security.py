"""Password hashing, JWT access tokens, refresh sessions, password policy.

No secrets are hardcoded: signing keys come from configuration (environment).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import secrets
from typing import Any

import bcrypt
import jwt

from .config import get_settings

JWT_ALGORITHM = "HS256"

# Strong password policy (server-side enforced).
PASSWORD_MIN_LENGTH = 10


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def validate_password_policy(password: str) -> str | None:
    """Return an error message, or None if acceptable."""
    if len(password) < PASSWORD_MIN_LENGTH:
        return f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain both letters and numbers."
    return None


def create_access_token(user_id: int, roles: list[str], *, mfa: bool = False) -> tuple[str, dt.datetime]:
    settings = get_settings()
    now = dt.datetime.now(dt.timezone.utc)
    exp = now + dt.timedelta(minutes=settings.ACCESS_TOKEN_TTL_MINUTES)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": "access",
        "roles": roles,
        "mfa": mfa,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": secrets.token_hex(8),
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=JWT_ALGORITHM)
    return token, exp


def decode_access_token(token: str) -> dict[str, Any] | None:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None
    if payload.get("type") != "access":
        return None
    return payload


def create_mfa_token(user_id: int, *, purpose: str) -> str:
    """Short-lived challenge/setup token. It cannot be used as an access token."""
    settings = get_settings()
    now = dt.datetime.now(dt.timezone.utc)
    exp = now + dt.timedelta(minutes=10)
    payload = {"sub": str(user_id), "type": "mfa", "purpose": purpose,
               "iat": int(now.timestamp()), "exp": int(exp.timestamp()), "jti": secrets.token_hex(8)}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_mfa_token(token: str, *, purpose: str) -> dict[str, Any] | None:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None
    if payload.get("type") != "mfa" or payload.get("purpose") != purpose:
        return None
    return payload


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _base32_decode_no_padding(secret: str) -> bytes:
    padding = "=" * (-len(secret) % 8)
    return base64.b32decode((secret + padding).upper())


def totp_code(secret: str, *, at: int | None = None, period: int = 30, digits: int = 6) -> str:
    counter = int((at if at is not None else dt.datetime.now(dt.timezone.utc).timestamp()) // period)
    digest = hmac.new(_base32_decode_no_padding(secret), counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = int.from_bytes(digest[offset:offset + 4], "big") & 0x7FFFFFFF
    return str(value % (10 ** digits)).zfill(digits)


def verify_totp(secret: str, code: str, *, window: int = 1, at: int | None = None) -> bool:
    if not re.fullmatch(r"\d{6}", code or ""):
        return False
    now = int(at if at is not None else dt.datetime.now(dt.timezone.utc).timestamp())
    return any(hmac.compare_digest(totp_code(secret, at=now + drift * 30), code) for drift in range(-window, window + 1))


def otpauth_url(secret: str, account: str, *, issuer: str = "TBC MAX") -> str:
    from urllib.parse import quote

    return f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def refresh_expiry() -> dt.datetime:
    settings = get_settings()
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=settings.REFRESH_TOKEN_TTL_DAYS)


# ---- playback tokens (signed, time-limited; validated by media origin/edge)
import base64
import hmac
import json


def create_playback_token(user_id: int, device_id: int | None, content_id: int, asset_uid: str, ttl_seconds: int = 300) -> tuple[str, dt.datetime]:
    settings = get_settings()
    exp = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=ttl_seconds)
    body = {"uid": user_id, "did": device_id, "cid": content_id, "ast": asset_uid, "exp": int(exp.timestamp())}
    raw = base64.urlsafe_b64encode(json.dumps(body, separators=(",", ":")).encode()).decode().rstrip("=")
    sig = hmac.new(settings.PLAYBACK_SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}", exp


def verify_playback_token(token: str) -> dict[str, Any] | None:
    settings = get_settings()
    try:
        raw, sig = token.rsplit(".", 1)
    except ValueError:
        return None
    expected = hmac.new(settings.PLAYBACK_SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return None
    try:
        body = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode())
    except (ValueError, json.JSONDecodeError):
        return None
    if dt.datetime.fromtimestamp(body.get("exp", 0), dt.timezone.utc) < dt.datetime.now(dt.timezone.utc):
        return None
    return body
