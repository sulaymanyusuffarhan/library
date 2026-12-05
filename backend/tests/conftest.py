"""Shared test fixtures.

Environment is configured BEFORE any app module import: in-memory SQLite,
ephemeral secrets, temp storage. No real credentials are involved.
"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_TMP = tempfile.mkdtemp(prefix="tbcmax-test-")
os.environ.update({
    "APP_ENV": "development",
    "DATABASE_URL": "sqlite://",
    "STORAGE_DIR": _TMP,
    "SECRET_KEY": "test-secret-key-0123456789-abcdefghij",
    "PLAYBACK_SECRET": "test-playback-secret-0123456789-abcdef",
    "WORKER_ENABLED": "false",
    "CORS_ORIGINS": "http://localhost:5173",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import get_sessionmaker, reset_engine_for_tests  # noqa: E402
from app.models import Permission, Role, RolePermission, User, UserRole  # noqa: E402
from app.rbac import PERMISSIONS, ROLE_PERMISSIONS  # noqa: E402
from app.security import create_access_token, hash_password  # noqa: E402

DEFAULT_PASSWORD = "Str0ngPassw0rd!"


def seed_rbac(session) -> None:
    for codename, description, module in PERMISSIONS:
        if not session.query(Permission).filter_by(codename=codename).first():
            session.add(Permission(codename=codename, description=description, module=module))
    session.commit()
    perms = {p.codename: p for p in session.query(Permission).all()}
    for role_name, codenames in ROLE_PERMISSIONS.items():
        role = session.query(Role).filter_by(name=role_name).first()
        if role is None:
            role = Role(name=role_name, description=role_name, is_system=True)
            session.add(role)
            session.commit()
            session.refresh(role)
        existing = {rp.permission_id for rp in session.query(RolePermission).filter_by(role_id=role.id)}
        for code in codenames:
            if perms[code].id not in existing:
                session.add(RolePermission(role_id=role.id, permission_id=perms[code].id))
    session.commit()


def make_user(session, email: str, roles: list[str], *, staff: bool | None = None,
              active: bool = True, password: str = DEFAULT_PASSWORD) -> User:
    user = session.query(User).filter_by(email=email).first()
    if user is None:
        user = User(email=email, full_name=email.split("@")[0].title(), password_hash=hash_password(password),
                    is_active=active,
                    is_staff=(email.split("@")[0] not in ("viewer", "subscriber")) if staff is None else staff)
        session.add(user)
        session.flush()
    role_rows = session.query(Role).filter(Role.name.in_(roles)).all()
    for r in role_rows:
        if not session.query(UserRole).filter_by(user_id=user.id, role_id=r.id).first():
            session.add(UserRole(user_id=user.id, role_id=r.id))
    session.commit()
    session.refresh(user)
    return user


def auth_headers(session, user: User) -> dict:
    role_names = [r.name for r in session.query(Role).join(UserRole, UserRole.role_id == Role.id).filter(UserRole.user_id == user.id)]
    access, _ = create_access_token(user.id, role_names)
    return {"Authorization": f"Bearer {access}"}


@pytest.fixture(autouse=True)
def _reset_rate_limiters():
    from app.deps import api_limiter, auth_limiter
    auth_limiter._hits.clear()
    api_limiter._hits.clear()
    yield
    auth_limiter._hits.clear()
    api_limiter._hits.clear()


@pytest.fixture()
def db():
    reset_engine_for_tests("sqlite://")
    session = get_sessionmaker()()
    seed_rbac(session)
    yield session
    session.close()


@pytest.fixture()
def client(db):
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def super_admin(db):
    user = make_user(db, "super@tbcmax.co.tz", ["super_admin"], staff=True)
    return user


@pytest.fixture()
def super_headers(db, super_admin):
    return auth_headers(db, super_admin)


@pytest.fixture()
def approver(db):
    return make_user(db, "approver@tbcmax.co.tz", ["publication_approver"], staff=True)


@pytest.fixture()
def rights_officer(db):
    return make_user(db, "rights@tbcmax.co.tz", ["rights_copyright_officer"], staff=True)


@pytest.fixture()
def cataloguer(db):
    return make_user(db, "cataloguer@tbcmax.co.tz", ["content_cataloguer"], staff=True)


@pytest.fixture()
def viewer(db):
    return make_user(db, "viewer@tbcmax.co.tz", ["public_viewer"], staff=False)


@pytest.fixture()
def viewer_headers(db, viewer):
    return auth_headers(db, viewer)


def create_published_item(session, slug="sample-item", title="Sample Item", category="documentary",
                          access_type="free", status="published", rights_status="tbc_owned",
                          rights_expiry=None, **kwargs):
    """Helper: create a content item (+ optionally rights) directly in the DB."""
    from app.models import ContentItem, RightRecord, utcnow
    year = kwargs.pop("year", 2024)
    language_code = kwargs.pop("language_code", "sw")
    item = ContentItem(slug=slug, title=title, category=category, access_type=access_type,
                       status=status, year=year, language_code=language_code, content_rating="PG",
                       published_at=utcnow() if status == "published" else None, **kwargs)
    session.add(item)
    session.commit()
    session.refresh(item)
    if rights_status is not None:
        session.add(RightRecord(content_id=item.id, owner="TBC", status=rights_status,
                                territory="TZ", licence_end=rights_expiry,
                                permitted_use=["streaming"]))
        session.commit()
    return item


def publish_via_api(client, headers, item_id, with_rights: bool = True) -> dict:
    """Drive an item through the full workflow to published.

    `with_rights` records a TBC-owned rights record first — the API enforces
    the rights gate at publication (spec Part B.9), so publishing without one
    must be blocked (see test_publish_blocked_without_rights)."""
    if with_rights:
        r = client.put(f"/api/v1/admin/content/{item_id}/rights", headers=headers,
                       json={"status": "tbc_owned", "owner": "TBC"})
        assert r.status_code == 200, r.text
    for action in ("submit", "advance", "advance", "approve", "publish"):
        r = client.post(f"/api/v1/admin/content/{item_id}/workflow", json={"action": action}, headers=headers)
        assert r.status_code == 200, f"{action}: {r.text}"
    return r.json()
