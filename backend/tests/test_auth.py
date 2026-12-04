"""Authentication, sessions, registration and password policy."""
from __future__ import annotations

from conftest import DEFAULT_PASSWORD, make_user


def test_register_login_me(client, db):
    r = client.post("/api/v1/auth/register", json={"email": "new@tbcmax.co.tz", "full_name": "New Viewer", "password": DEFAULT_PASSWORD})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["access_token"] and body["refresh_token"]
    assert body["user"]["roles"] == ["public_viewer"]

    r = client.post("/api/v1/auth/login", json={"email": "new@tbcmax.co.tz", "password": DEFAULT_PASSWORD})
    assert r.status_code == 200
    token = r.json()["access_token"]

    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == "new@tbcmax.co.tz"


def test_register_weak_password_rejected(client):
    r = client.post("/api/v1/auth/register", json={"email": "weak@tbcmax.co.tz", "full_name": "Weak", "password": "short"})
    assert r.status_code == 422
    r = client.post("/api/v1/auth/register", json={"email": "weak2@tbcmax.co.tz", "full_name": "Weak", "password": "aaaaaaaaaa"})
    assert r.status_code == 422  # no digits


def test_register_duplicate_email_conflict(client, db, viewer):
    r = client.post("/api/v1/auth/register", json={"email": viewer.email, "full_name": "Dup", "password": DEFAULT_PASSWORD})
    assert r.status_code == 409


def test_login_wrong_password_and_suspended(client, db):
    make_user(db, "locked@tbcmax.co.tz", ["public_viewer"], staff=False)
    r = client.post("/api/v1/auth/login", json={"email": "locked@tbcmax.co.tz", "password": "WrongPass123!"})
    assert r.status_code == 401

    user = make_user(db, "suspended@tbcmax.co.tz", ["public_viewer"], staff=False, active=False)
    r = client.post("/api/v1/auth/login", json={"email": "suspended@tbcmax.co.tz", "password": DEFAULT_PASSWORD})
    assert r.status_code == 403


def test_refresh_rotation_and_revocation(client, db, viewer_headers):
    r = client.post("/api/v1/auth/login", json={"email": "viewer@tbcmax.co.tz", "password": DEFAULT_PASSWORD})
    refresh = r.json()["refresh_token"]

    r = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert r.status_code == 200
    new_refresh = r.json()["refresh_token"]
    assert new_refresh != refresh

    # old refresh token is revoked after rotation
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert r.status_code == 401
    # new one works
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert r.status_code == 200


def test_logout_revokes_session(client, db, viewer):
    r = client.post("/api/v1/auth/login", json={"email": "viewer@tbcmax.co.tz", "password": DEFAULT_PASSWORD})
    tokens = r.json()
    r = client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]},
                    headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert r.status_code == 200
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401


def test_access_token_required(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_password_change_revokes_sessions(client, db):
    client.post("/api/v1/auth/register", json={"email": "changer@tbcmax.co.tz", "full_name": "Changer", "password": DEFAULT_PASSWORD})
    r = client.post("/api/v1/auth/login", json={"email": "changer@tbcmax.co.tz", "password": DEFAULT_PASSWORD})
    tokens = r.json()
    r = client.patch("/api/v1/auth/me",
                     json={"current_password": DEFAULT_PASSWORD, "new_password": "N3wStrongPass!"},
                     headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert r.status_code == 200
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": "changer@tbcmax.co.tz", "password": "N3wStrongPass!"})
    assert r.status_code == 200


def test_device_registration(client, db, viewer_headers):
    r = client.post("/api/v1/auth/devices", json={"name": "Phone", "platform": "android", "fingerprint": "fp-1"},
                    headers=viewer_headers)
    assert r.status_code == 201
    r2 = client.post("/api/v1/auth/devices", json={"name": "Phone", "platform": "android", "fingerprint": "fp-1"},
                     headers=viewer_headers)
    assert r2.json()["id"] == r.json()["id"]  # upsert, not duplicate
