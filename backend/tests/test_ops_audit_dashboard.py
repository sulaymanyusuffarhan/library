"""Audit trail coverage, dashboard truthfulness (real rows only), channel management."""
from __future__ import annotations

from conftest import auth_headers, create_published_item, make_user


# ---------------------------------------------------------------- audit
def test_admin_mutations_are_audited(client, db, super_headers, super_admin):
    # create content → audit entry
    r = client.post("/api/v1/admin/content", headers=super_headers, json={
        "slug": "audit-item", "title": "Audit Item", "category": "movie", "access_type": "free", "content_rating": "PG"})
    item_id = r.json()["id"]
    client.post(f"/api/v1/admin/content/{item_id}/workflow", headers=super_headers, json={"action": "submit"})

    logs = client.get("/api/v1/admin/audit-logs", headers=super_headers).json()
    actions = {l["action"] for l in logs["items"]}
    assert "content.create" in actions
    assert "content.workflow.submit" in actions
    entry = next(l for l in logs["items"] if l["action"] == "content.create")
    assert entry["user_id"] == super_admin.id
    assert entry["entity_type"] == "content"


def test_audit_log_access_is_gated(client, db, viewer_headers):
    assert client.get("/api/v1/admin/audit-logs", headers=viewer_headers).status_code == 403


def test_audit_filter_by_action(client, db, super_headers):
    client.post("/api/v1/admin/content", headers=super_headers, json={
        "slug": "audit-item2", "title": "Audit Item 2", "category": "movie", "access_type": "free", "content_rating": "PG"})
    logs = client.get("/api/v1/admin/audit-logs", params={"action": "content.create"}, headers=super_headers).json()
    assert all("content.create" in l["action"] for l in logs["items"])


# ---------------------------------------------------------------- dashboard
def test_dashboard_fresh_system_is_zero_not_fabricated(client, db, super_headers):
    r = client.get("/api/v1/admin/dashboard", headers=super_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["users"]["total"] >= 1  # the admin themselves — real row
    assert body["revenue_minor"]["total"] == 0
    assert body["payments"]["success_rate_pct"] is None  # no payments yet → None, never a fake rate
    assert body["top_programmes"] == []


def test_dashboard_reflects_real_transactions(client, db, super_headers, viewer):
    from app.models import Package, Transaction, utcnow
    pkg = Package(code="dash", name="Dash", price_minor=30000_00, currency="TZS", billing_cycle="monthly",
                  device_limit=2, entitlements={"access_types": ["free", "premium"]})
    db.add(pkg)
    db.commit()
    db.add(Transaction(reference="TXNDASH1", user_id=viewer.id, kind="subscription", package_id=pkg.id,
                       amount_minor=30000_00, currency="TZS", status="succeeded", provider_key="sandbox",
                       provider_ref="SBX-TXNDASH1", idempotency_key="idem-dash", succeeded_at=utcnow()))
    db.add(Transaction(reference="TXNDASH2", kind="ppv", amount_minor=5000_00, currency="TZS",
                       status="succeeded", provider_key="sandbox", provider_ref="SBX-TXNDASH2",
                       idempotency_key="idem-dash2", succeeded_at=utcnow()))
    db.add(Transaction(reference="TXNDASH3", kind="ppv", amount_minor=999, status="failed",
                       provider_key="sandbox", provider_ref="", idempotency_key="idem-dash3",
                       failure_reason="user cancelled"))
    from app.models import Subscription, utcnow as _now
    import datetime as _dt
    db.add(Subscription(user_id=viewer.id, package_id=pkg.id, status="active",
                        started_at=_now(), expires_at=_now() + _dt.timedelta(days=30)))
    db.commit()

    body = client.get("/api/v1/admin/dashboard", headers=super_headers).json()
    assert body["revenue_minor"]["total"] == 30000_00 + 5000_00
    assert body["revenue_minor"]["subscriptions"] == 30000_00
    assert body["revenue_minor"]["ppv"] == 5000_00
    assert body["revenue_minor"]["mrr"] == 30000_00  # one active monthly subscription
    assert body["users"]["active_subscribers"] == 1
    assert body["payments"]["success_rate_pct"] == round(2 / 3 * 100, 1)


def test_dashboard_requires_analytics_permission(client, db, viewer_headers):
    assert client.get("/api/v1/admin/dashboard", headers=viewer_headers).status_code == 403


# ---------------------------------------------------------------- channels
def test_channel_never_goes_online_without_feed(client, db, super_headers):
    r = client.post("/api/v1/admin/channels", headers=super_headers, json={
        "name": "TBC Dev Channel", "slug": "tbc-dev", "kind": "tv", "is_active": True, "hls_url": ""})
    assert r.status_code == 201
    assert r.json()["stream_status"] == "offline"
    assert r.json()["hls_url"] is None

    # configuring a feed still requires an explicit check
    r = client.patch("/api/v1/admin/channels/1", headers=super_headers,
                     json={"hls_url": "https://example.invalid/live.m3u8"})
    assert r.json()["stream_status"] == "offline"
    r = client.post("/api/v1/admin/channels/1/check-feed", headers=super_headers)
    assert r.json()["stream_status"] in ("error", "offline")  # unreachable host in sandbox → never "online"


def test_schedule_entry_validation(client, db, super_headers):
    import datetime as dt
    r = client.post("/api/v1/admin/channels", headers=super_headers, json={
        "name": "TBC Radio Dev", "slug": "tbc-radio-dev", "kind": "radio", "is_active": True})
    channel_id = r.json()["id"]
    now = dt.datetime.now(dt.timezone.utc)
    r = client.post(f"/api/v1/admin/channels/{channel_id}/schedule", headers=super_headers, json={
        "title": "Dev Programme", "start_at": now.isoformat(), "end_at": (now - dt.timedelta(hours=1)).isoformat()})
    assert r.status_code == 422  # end before start
    r = client.post(f"/api/v1/admin/channels/{channel_id}/schedule", headers=super_headers, json={
        "title": "Dev Programme", "start_at": now.isoformat(), "end_at": (now + dt.timedelta(hours=1)).isoformat()})
    assert r.status_code == 201
    r = client.get("/api/v1/catalog/channels/tbc-radio-dev/schedule")
    assert r.json()["schedule"][0]["title"] == "Dev Programme"
