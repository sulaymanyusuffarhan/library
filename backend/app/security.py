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


def create_access_token(user_id: int, roles: list[str]) -> tuple[str, dt.datetime]:
    settings = get_settings()
    now = dt.datetime.now(dt.timezone.utc)
    exp = now + dt.timedelta(minutes=settings.ACCESS_TOKEN_TTL_MINUTES)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": "access",
        "roles": roles,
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
