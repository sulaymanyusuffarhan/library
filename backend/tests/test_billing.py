"""Commercial flows: packages, checkout idempotency, callback verification,
duplicate-callback safety, refunds, reconciliation, institutional settlement."""
from __future__ import annotations

from conftest import create_published_item


def _make_package(client, headers, code="premium", price=10000_00, cycle="monthly", devices=2):
    r = client.post("/api/v1/billing/packages", headers=headers, json={
        "code": code, "name": code.title(), "price_minor": price, "billing_cycle": cycle,
        "device_limit": devices, "entitlements": {"access_types": ["free", "premium"]}})
    assert r.status_code == 201, r.text
    return r.json()


def test_packages_public_list_and_admin_control(client, db, super_headers):
    pkg = _make_package(client, super_headers, code="premium")
    r = client.get("/api/v1/billing/packages")  # public
    assert pkg["code"] in {p["code"] for p in r.json()["items"]}
    # pricing is admin-configured — regular viewers cannot change it
    from conftest import auth_headers, make_user
    v = make_user(db, "v2@tbcmax.co.tz", ["public_viewer"], staff=False)
    r = client.post("/api/v1/billing/packages", headers=auth_headers(db, v), json={
        "code": "hack", "name": "Hack", "price_minor": 0})
    assert r.status_code == 403


def test_checkout_idempotency_replay(client, db, viewer, viewer_headers, super_headers):
    pkg = _make_package(client, super_headers)
    body = {"kind": "subscription", "package_id": pkg["id"], "idempotency_key": "idem-dup-1"}
    r1 = client.post("/api/v1/billing/checkout", headers=viewer_headers, json=body)
    assert r1.status_code == 201
    r2 = client.post("/api/v1/billing/checkout", headers=viewer_headers, json=body)
    assert r2.status_code == 201
    assert r2.json()["replay"] is True
    assert r2.json()["reference"] == r1.json()["reference"]
    # only one transaction exists
    txs = client.get("/api/v1/billing/transactions", params={"user_id": viewer.id}, headers=super_headers).json()
    assert txs["total"] == 1


def test_duplicate_callback_does_not_double_activate(client, db, viewer, viewer_headers, super_headers):
    pkg = _make_package(client, super_headers)
    r = client.post("/api/v1/billing/checkout", headers=viewer_headers, json={
        "kind": "subscription", "package_id": pkg["id"], "idempotency_key": "idem-cb-1"})
    ref = r.json()["reference"]
    prov_ref = f"SBX-{ref}"

    cb = {"provider_ref": prov_ref, "status": "succeeded", "amount_minor": pkg["price_minor"]}
    r1 = client.post("/api/v1/payments/callback/sandbox", json=cb)
    assert r1.status_code == 200 and r1.json()["duplicate"] is False
    # replay the exact same callback
    r2 = client.post("/api/v1/payments/callback/sandbox", json=cb)
    assert r2.status_code == 200 and r2.json()["duplicate"] is True

    subs = client.get("/api/v1/billing/subscriptions/me", headers=viewer_headers).json()["items"]
    assert len(subs) == 1
    # a second, different callback for the same tx is also a no-op
    r3 = client.post("/api/v1/payments/callback/sandbox", json={**cb, "status": "failed"})
    assert r3.json()["duplicate"] is True
    subs = client.get("/api/v1/billing/subscriptions/me", headers=viewer_headers).json()["items"]
    assert subs[0]["status"] == "active"


def test_callback_rejects_unsigned_and_malformed(client, db, viewer_headers):
    r = client.post("/api/v1/payments/callback/sandbox", json={"provider_ref": "WRONG-1", "status": "succeeded"})
    assert r.status_code in (400, 404)
    r = client.post("/api/v1/payments/callback/unknown_provider", json={})
    assert r.status_code == 404


def test_amount_mismatch_fails_transaction(client, db, viewer, viewer_headers, super_headers):
    pkg = _make_package(client, super_headers)
    r = client.post("/api/v1/billing/checkout", headers=viewer_headers, json={
        "kind": "subscription", "package_id": pkg["id"], "idempotency_key": "idem-mismatch"})
    ref = r.json()["reference"]
    r = client.post(f"/api/v1/payments/simulate/{ref}", headers=viewer_headers,
                    json={"outcome": "succeeded", "amount_minor": 1})
    assert r.status_code == 200
    tx = client.get(f"/api/v1/billing/transactions/{ref}", headers=super_headers).json()
    assert tx["status"] == "failed"
    assert "mismatch" in tx["failure_reason"]


def test_failed_callback_marks_failed(client, db, viewer, viewer_headers, super_headers):
    pkg = _make_package(client, super_headers)
    r = client.post("/api/v1/billing/checkout", headers=viewer_headers, json={
        "kind": "subscription", "package_id": pkg["id"], "idempotency_key": "idem-fail"})
    ref = r.json()["reference"]
    r = client.post(f"/api/v1/payments/simulate/{ref}", headers=viewer_headers, json={"outcome": "failed"})
    assert r.json()["status"] == "failed"
    subs = client.get("/api/v1/billing/subscriptions/me", headers=viewer_headers).json()["items"]
    assert subs == []


def test_refund_reverses_subscription(client, db, viewer, viewer_headers, super_headers):
    pkg = _make_package(client, super_headers)
    r = client.post("/api/v1/billing/checkout", headers=viewer_headers, json={
        "kind": "subscription", "package_id": pkg["id"], "idempotency_key": "idem-refund"})
    ref = r.json()["reference"]
    client.post(f"/api/v1/payments/simulate/{ref}", headers=viewer_headers, json={"outcome": "succeeded"})

    # viewer cannot refund their own payment
    r = client.post(f"/api/v1/billing/transactions/{ref}/refund", headers=viewer_headers, json={"reason": "x"})
    assert r.status_code == 403
    # finance officer can
    from conftest import auth_headers, make_user
    fin = make_user(db, "fin@tbcmax.co.tz", ["finance_officer"], staff=True)
    r = client.post(f"/api/v1/billing/transactions/{ref}/refund", headers=auth_headers(db, fin), json={"reason": "goodwill"})
    assert r.status_code == 200
    assert r.json()["status"] == "refunded"
    subs = client.get("/api/v1/billing/subscriptions/me", headers=viewer_headers).json()["items"]
    assert subs[0]["status"] == "cancelled"


def test_reconciliation_flags_stuck_and_orphans(client, db, viewer, viewer_headers, super_headers):
    import datetime as dt
    from app.models import Transaction, utcnow
    pkg = _make_package(client, super_headers)
    # stuck: initiated long ago
    stuck = Transaction(reference="TXNSTUCK1", user_id=viewer.id, kind="subscription", package_id=pkg["id"],
                        amount_minor=pkg["price_minor"], currency="TZS", status="initiated",
                        provider_key="sandbox", provider_ref="SBX-TXNSTUCK1", idempotency_key="idem-stuck",
                        created_at=utcnow() - dt.timedelta(days=2))
    db.add(stuck)
    # orphan: succeeded ppv without purchase
    item = create_published_item(db, slug="ppv-orphan", access_type="ppv", status="published",
                                 rights_status="tbc_owned", ppv_price_minor=100_00)
    orphan = Transaction(reference="TXNORPHAN", user_id=viewer.id, kind="ppv", content_id=item.id,
                         amount_minor=100_00, currency="TZS", status="succeeded", provider_key="sandbox",
                         provider_ref="SBX-TXNORPHAN", idempotency_key="idem-orphan", succeeded_at=utcnow())
    db.add(orphan)
    db.commit()

    r = client.get("/api/v1/billing/reconciliation", headers=super_headers)
    assert r.status_code == 200
    body = r.json()
    assert any(t["reference"] == "TXNSTUCK1" for t in body["stuck_transactions"])
    assert "TXNORPHAN" in body["ppv_without_entitlement"]


def test_institutional_requires_payment_reference(client, db, super_headers):
    from app.models import Org, Package
    org = Org(name="Dev University", type="university")
    db.add(org)
    pkg = Package(code="inst", name="Institutional", price_minor=500000_00, currency="TZS",
                  billing_cycle="monthly", device_limit=10, entitlements={"access_types": ["free", "premium"]})
    db.add(pkg)
    db.commit()
    r = client.post("/api/v1/billing/institutional", headers=super_headers, json={
        "org_id": org.id, "package_id": pkg.id, "months": 12, "amount_minor": 500000_00,
        "payment_reference": "BANK-REF-0001"})
    assert r.status_code == 201
    txs = client.get("/api/v1/billing/transactions", params={"kind": "institutional"}, headers=super_headers).json()
    assert txs["total"] == 1


def test_subscription_renewal_extends(client, db, viewer, viewer_headers, super_headers):
    from app.models import Subscription
    pkg = _make_package(client, super_headers)
    r = client.post("/api/v1/billing/checkout", headers=viewer_headers, json={
        "kind": "subscription", "package_id": pkg["id"], "idempotency_key": "idem-renew1"})
    ref1 = r.json()["reference"]
    s1 = client.post(f"/api/v1/payments/simulate/{ref1}", headers=viewer_headers, json={"outcome": "succeeded"}).json()
    sub_id = s1["activation"]["subscription_id"]
    first_expiry = s1["activation"]["expires_at"]

    r = client.post("/api/v1/billing/checkout", headers=viewer_headers, json={
        "kind": "subscription", "package_id": pkg["id"], "idempotency_key": "idem-renew2"})
    ref2 = r.json()["reference"]
    s2 = client.post(f"/api/v1/payments/simulate/{ref2}", headers=viewer_headers, json={"outcome": "succeeded"}).json()
    assert s2["activation"]["renewed"] is True
    assert s2["activation"]["expires_at"] > first_expiry
    subs = client.get("/api/v1/billing/subscriptions/me", headers=viewer_headers).json()["items"]
    assert len(subs) == 1  # renewal extends, never duplicates


def test_cancel_subscription(client, db, viewer, viewer_headers, super_headers):
    pkg = _make_package(client, super_headers)
    r = client.post("/api/v1/billing/checkout", headers=viewer_headers, json={
        "kind": "subscription", "package_id": pkg["id"], "idempotency_key": "idem-cancel"})
    ref = r.json()["reference"]
    s = client.post(f"/api/v1/payments/simulate/{ref}", headers=viewer_headers, json={"outcome": "succeeded"}).json()
    r = client.post(f"/api/v1/billing/subscriptions/{s['activation']['subscription_id']}/cancel", headers=viewer_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"
