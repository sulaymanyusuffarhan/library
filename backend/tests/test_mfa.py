"""Phase 6 MFA gate: staff roles must enrol in TOTP before sessions are issued."""
from __future__ import annotations

from conftest import DEFAULT_PASSWORD, make_user

from app.models import MfaCredential
from app.security import totp_code


def test_staff_login_requires_mfa_enrolment(client, db):
    make_user(db, "phase6-super@tbcmax.co.tz", ["super_admin"], staff=True)
    r = client.post("/api/v1/auth/login", json={"email": "phase6-super@tbcmax.co.tz", "password": DEFAULT_PASSWORD})
    assert r.status_code == 200
    body = r.json()
    assert body["mfa_enrollment_required"] is True
    assert "access_token" not in body
    assert body["mfa_token"]


def test_staff_mfa_enrolment_and_login(client, db):
    user = make_user(db, "phase6-admin@tbcmax.co.tz", ["system_admin"], staff=True)
    r = client.post("/api/v1/auth/login", json={"email": user.email, "password": DEFAULT_PASSWORD})
    enrol_token = r.json()["mfa_token"]

    r = client.post("/api/v1/auth/mfa/enroll", json={"mfa_token": enrol_token})
    assert r.status_code == 200
    secret = r.json()["secret"]
    assert r.json()["otpauth_url"].startswith("otpauth://totp/")

    bad = client.post("/api/v1/auth/mfa/enable", json={"mfa_token": enrol_token, "totp_code": "000000"})
    assert bad.status_code == 401

    r = client.post("/api/v1/auth/mfa/enable", json={"mfa_token": enrol_token, "totp_code": totp_code(secret)})
    assert r.status_code == 200
    assert r.json()["access_token"]
    assert db.query(MfaCredential).filter_by(user_id=user.id, enabled=True).count() == 1

    # next login needs a code; challenge token completes the flow
    r = client.post("/api/v1/auth/login", json={"email": user.email, "password": DEFAULT_PASSWORD})
    assert r.json()["mfa_required"] is True
    challenge = r.json()["mfa_token"]
    r = client.post("/api/v1/auth/mfa/challenge", json={"mfa_token": challenge, "totp_code": totp_code(secret)})
    assert r.status_code == 200
    assert r.json()["refresh_token"]


def test_viewer_login_is_not_mfa_gated(client, db):
    make_user(db, "phase6-viewer@tbcmax.co.tz", ["public_viewer"], staff=False)
    r = client.post("/api/v1/auth/login", json={"email": "phase6-viewer@tbcmax.co.tz", "password": DEFAULT_PASSWORD})
    assert r.status_code == 200
    assert r.json().get("access_token")
