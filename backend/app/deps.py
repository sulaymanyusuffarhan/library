"""Shared FastAPI dependencies: DB session, current user, RBAC guards, rate limiting."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Permission, Role, RolePermission, User, UserRole
from .security import decode_access_token

# ---------------------------------------------------------------- rate limiting (in-process MVP; Redis in production)
class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        q = self._hits[key]
        while q and q[0] < now - window_seconds:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many requests. Try again later.")
        q.append(now)


auth_limiter = RateLimiter()
api_limiter = RateLimiter()


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() if request.client is None else (fwd.split(",")[0].strip() or request.client.host))[:64]


# ---------------------------------------------------------------- current user
def _bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return None


def _optional_user(request: Request, db: Session) -> User | None:
    token = _bearer_token(request)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        return None
    try:
        user = db.get(User, int(payload["sub"]))
    except (TypeError, ValueError):
        return None
    if user is None or not user.is_active:
        return None
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = _optional_user(request, db)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.", headers={"WWW-Authenticate": "Bearer"})
    return user


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    return _optional_user(request, db)


# ---------------------------------------------------------------- RBAC
def user_roles(db: Session, user: User) -> list[Role]:
    rows = db.execute(select(Role).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user.id)).scalars().all()
    return list(rows)


def user_permission_codenames(db: Session, user: User) -> set[str]:
    rows = db.execute(
        select(Permission.codename)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(UserRole.user_id == user.id)
    ).scalars().all()
    return set(rows)


def require_permission(codename: str) -> Callable:
    """Dependency factory: 403 unless the authenticated user holds `codename`."""
    def dependency(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> User:
        if codename not in user_permission_codenames(db, user):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Permission denied: {codename}")
        return user
    return dependency


def require_staff() -> Callable:
    def dependency(user: User = Depends(get_current_user)) -> User:
        if not user.is_staff:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff access only.")
        return user
    return dependency
