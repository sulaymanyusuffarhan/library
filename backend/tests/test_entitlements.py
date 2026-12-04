"""Server-side entitlement enforcement and signed playback authorisation.

Key acceptance criteria (spec Part N):
- premium/ppv content cannot be accessed via direct API requests or guessed media URLs.
- entitlement checks live in the backend, not the frontend.
"""
from __future__ import annotations

import datetime as dt

from conftest import create_published_item


def _subscribe(client, headers, package_code="premium", idem="idem-0001"):
    pkgs = client.get("/api/v1/billing/packages").json()["items"]
    pkg = next(p for p in pkgs if p["code"] == package_code)
    r = client.post("/api/v1/billing/checkout", headers=headers, json={
        "kind": "subscription", "package_id": pkg["id"], "idempotency_key": idem})
    assert r.status_code == 201, r.text
    ref = r.json()["reference"]
    r = client.post(f"/api/v1/payments/simulate/{ref}", headers=headers, json={"outcome": "succeeded"})
    assert r.status_code == 200
    return r.json()


def test_free_content_anonymous(client, db):
    create_published_item(db, slug="free-item", status="published", rights_status="tbc_owned")
    r = client.get("/api/v1/catalog/items/free-item")
    assert r.json()["access"]["can_play"] is True


def test_premium_requires_active_subscription(client, db, viewer, viewer_headers, super_headers):
    r = client.post("/api/v1/billing/packages", headers=super_headers, json={
        "code": "premium", "name": "Premium", "price_minor": 10000_00, "billing_cycle": "monthly",
        "device_limit": 2, "entitlements": {"access_types": ["free", "premium"]}})
    assert r.status_code == 201
    create_published_item(db, slug="prem-item", access_type="premium", status="published", rights_status="tbc_owned")
    # anonymous
    assert client.get("/api/v1/catalog/items/prem-item").json()["access"]["reason"] == "requires_premium"
    # registered but not subscribed
    assert client.get("/api/v1/catalog/items/prem-item", headers=viewer_headers).json()["access"]["reason"] == "requires_premium"
    # playback token endpoint refuses
    r = client.post("/api/v1/playback/token", headers=viewer_headers, json={"content_slug": "prem-item"})
    assert r.status_code == 403

    # subscribe → access granted
    _subscribe(client, viewer_headers)
    r = client.get("/api/v1/catalog/items/prem-item", headers=viewer_headers)
    assert r.json()["access"]["can_play"] is True
    assert r.json()["access"]["reason"] == "subscription_active"


def test_playback_token_signed_and_valid(client, db, viewer, viewer_headers):
    from app.services.entitlements import evaluate_access  # noqa: F401
    from app.security import verify_playback_token
    create_published_item(db, slug="token-item", status="published", rights_status="tbc_owned")
    r = client.post("/api/v1/playback/token", headers=viewer_headers, json={"content_slug": "token-item"})
    assert r.status_code == 200, r.text
    body = r.json()
    claims = verify_playback_token(body["token"])
    assert claims is not None
    assert claims["uid"] == viewer.id

    # tampered token rejected
    bad = body["token"][:-2] + ("aa" if not body["token"].endswith("aa") else "bb")
    assert verify_playback_token(bad) is None
    # forged token rejected
    assert verify_playback_token("forged.token") is None


def test_device_limit_enforced(client, db, viewer, viewer_headers):
    from app.models import Package
    db.add(Package(code="limit1", name="Limit One", price_minor=100_00, currency="TZS",
                   billing_cycle="monthly", device_limit=1,
                   entitlements={"access_types": ["free", "premium"]}, is_active=True))
    db.commit()
    create_published_item(db, slug="limited-item", access_type="premium", status="published", rights_status="tbc_owned")
    _subscribe(client, viewer_headers, package_code="limit1", idem="idem-limit")

    d1 = client.post("/api/v1/auth/devices", headers=viewer_headers, json={"name": "A", "fingerprint": "fa"}).json()
    client.post("/api/v1/auth/devices", headers=viewer_headers, json={"name": "B", "fingerprint": "fb"})
    r = client.post("/api/v1/playback/token", headers=viewer_headers,
                    json={"content_slug": "limited-item", "device_id": d1["id"]})
    assert r.status_code == 403
    assert "device limit" in r.json()["error"]["message"].lower()

    # access evaluation also reports it
    r = client.get("/api/v1/catalog/items/limited-item", headers=viewer_headers)
    assert r.json()["access"]["reason"] == "device_limit"


def test_ppv_purchase_flow_and_expiry(client, db, viewer, viewer_headers):
    from app.models import Purchase
    item = create_published_item(db, slug="ppv-item", access_type="ppv", status="published",
                                 rights_status="tbc_owned", ppv_price_minor=5000_00, ppv_window_hours=48)
    # no purchase
    r = client.post("/api/v1/playback/token", headers=viewer_headers, json={"content_slug": "ppv-item"})
    assert r.status_code == 403

    pkgs = None
    r = client.post("/api/v1/billing/checkout", headers=viewer_headers, json={
        "kind": "ppv", "content_id": item.id, "idempotency_key": "idem-ppv-1"})
    assert r.status_code == 201
    ref = r.json()["reference"]
    r = client.post(f"/api/v1/payments/simulate/{ref}", headers=viewer_headers, json={"outcome": "succeeded"})
    assert r.status_code == 200
    assert r.json()["activation"]["access_expires_at"]

    r = client.post("/api/v1/playback/token", headers=viewer_headers, json={"content_slug": "ppv-item"})
    assert r.status_code == 200

    # simulate expiry
    purchase = db.query(Purchase).filter_by(user_id=viewer.id, content_id=item.id).one()
    purchase.access_expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)
    db.commit()
    r = client.post("/api/v1/playback/token", headers=viewer_headers, json={"content_slug": "ppv-item"})
    assert r.status_code == 403


def test_guessing_media_urls_is_blocked(client, db, viewer_headers):
    """Media files of premium content cannot be fetched without a valid token."""
    from app.services.media import ingest_upload
    import io
    item = create_published_item(db, slug="media-guard", access_type="premium", status="published", rights_status="tbc_owned")
    asset = ingest_upload(db, filename="clip.mp4", fileobj=io.BytesIO(b"fake-video-bytes"),
                          content_type="video/mp4", size_bytes=None, content_id=item.id,
                          uploaded_by=None, is_master=False, storage_class="derivatives")
    # no token → 403
    assert client.get(f"/api/v1/media/public/{asset.id}").status_code == 403
    # token for a DIFFERENT content → 403
    other = create_published_item(db, slug="other-item", status="published", rights_status="tbc_owned")
    r = client.post("/api/v1/playback/token", headers=viewer_headers, json={"content_slug": "other-item"})
    # other-item is free → token ok, but wrong cid
    assert r.status_code == 200
    token = r.json()["token"]
    assert client.get(f"/api/v1/media/public/{asset.id}", params={"token": token}).status_code == 403
    # master assets are never served publicly at all
    master = ingest_upload(db, filename="master.mov", fileobj=io.BytesIO(b"master-bytes"),
                           content_type="video/quicktime", size_bytes=None, content_id=item.id,
                           uploaded_by=None, is_master=True)
    assert master.storage_class == "masters"
    assert client.get(f"/api/v1/media/public/{master.id}").status_code == 404
