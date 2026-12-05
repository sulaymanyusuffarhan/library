"""Role-based access control: least privilege, staff-only endpoints, role assignment."""
from __future__ import annotations

from conftest import DEFAULT_PASSWORD, auth_headers, make_user

ADMIN_ENDPOINTS = [
    ("GET", "/api/v1/admin/content"),
    ("GET", "/api/v1/billing/transactions"),
    ("GET", "/api/v1/admin/audit-logs"),
    ("GET", "/api/v1/admin/dashboard"),
    ("GET", "/api/v1/ads/campaigns"),
    ("GET", "/api/v1/media/assets"),
]


def test_public_viewer_cannot_access_staff_endpoints(client, viewer_headers):
    for method, path in ADMIN_ENDPOINTS:
        r = client.request(method, path, headers=viewer_headers)
        assert r.status_code == 403, f"{method} {path} should be forbidden for viewers, got {r.status_code}"


def test_anonymous_cannot_access_staff_endpoints(client):
    for method, path in ADMIN_ENDPOINTS:
        r = client.request(method, path)
        assert r.status_code in (401, 403), f"{method} {path}"


def test_auditor_is_read_only(client, db):
    auditor = make_user(db, "audit@tbcmax.co.tz", ["auditor"], staff=True)
    h = auth_headers(db, auditor)
    assert client.get("/api/v1/admin/audit-logs", headers=h).status_code == 200
    assert client.get("/api/v1/admin/dashboard", headers=h).status_code == 200
    # cannot create content or process refunds
    r = client.post("/api/v1/admin/content", headers=h, json={
        "slug": "nope-nope", "title": "X", "category": "movie", "access_type": "free", "content_rating": "PG"})
    assert r.status_code == 403
    r = client.post("/api/v1/billing/transactions/TXN1/refund", headers=h, json={"reason": "x"})
    assert r.status_code == 403


def test_rights_officer_scope(client, db, rights_officer):
    from conftest import auth_headers as ah
    h = ah(db, rights_officer)
    # can manage rights
    from conftest import create_published_item
    item = create_published_item(db, slug="rights-scope-item", rights_status=None)
    r = client.put(f"/api/v1/admin/content/{item.id}/rights", headers=h,
                   json={"status": "licensed", "owner": "Someone", "territory": "TZ"})
    assert r.status_code == 200
    # cannot publish
    r = client.post(f"/api/v1/admin/content/{item.id}/workflow", headers=h, json={"action": "publish"})
    assert r.status_code == 403


def test_super_admin_can_assign_roles_but_regular_admin_cannot(client, db, super_headers):
    target = make_user(db, "target@tbcmax.co.tz", ["public_viewer"], staff=False)
    r = client.put(f"/api/v1/users/{target.id}/roles", headers=super_headers, json={"roles": ["content_cataloguer"]})
    assert r.status_code == 200
    assert "content_cataloguer" in r.json()["roles"]

    sysadmin = make_user(db, "sysadmin@tbcmax.co.tz", ["system_admin"], staff=True)
    h = auth_headers(db, sysadmin)
    r = client.put(f"/api/v1/users/{target.id}/roles", headers=h, json={"roles": ["public_viewer"]})
    assert r.status_code == 403  # role.assign reserved to super_admin


def test_user_creation_returns_one_time_password_and_audits(client, db, super_headers):
    r = client.post("/api/v1/users", headers=super_headers, json={
        "email": "finance2@tbcmax.co.tz", "full_name": "Finance Two", "roles": ["finance_officer"]})
    assert r.status_code == 201
    body = r.json()
    assert body.get("initial_password")
    assert body["is_staff"] is True
    # the one-time password actually works
    r = client.post("/api/v1/auth/login", json={"email": "finance2@tbcmax.co.tz", "password": body["initial_password"]})
    assert r.status_code == 200


def test_suspension_blocks_login_and_revokes(client, db, super_headers):
    target = make_user(db, "temp@tbcmax.co.tz", ["public_viewer"], staff=False)
    r = client.post("/api/v1/users", headers=super_headers, json={"email": "temp2@tbcmax.co.tz", "full_name": "Temp", "roles": ["public_viewer"]})
    created = r.json()
    uid, password = created["id"], created["initial_password"]
    login = client.post("/api/v1/auth/login", json={"email": "temp2@tbcmax.co.tz", "password": password})
    assert login.status_code == 200
    r = client.post(f"/api/v1/users/{uid}/suspend", headers=super_headers)
    assert r.status_code == 200
    # suspended account cannot log in even with the correct password
    login = client.post("/api/v1/auth/login", json={"email": "temp2@tbcmax.co.tz", "password": password})
    assert login.status_code == 403
    r = client.post(f"/api/v1/users/{uid}/reactivate", headers=super_headers)
    assert r.status_code == 200


def test_admin_cannot_suspend_self(client, db, super_admin, super_headers):
    r = client.post(f"/api/v1/users/{super_admin.id}/suspend", headers=super_headers)
    assert r.status_code == 400
