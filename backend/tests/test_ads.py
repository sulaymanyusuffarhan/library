"""Advertising: campaign management, targeting, server-side event tracking,
budget protection, reporting, permission gates."""
from __future__ import annotations

import datetime as dt

from conftest import create_published_item


def _campaign(client, headers, **over):
    r = client.post("/api/v1/ads/advertisers", headers=headers, json={"name": "Dev Advertiser"})
    adv_id = r.json()["id"]
    payload = {"advertiser_id": adv_id, "name": "Dev Campaign", "placement": "preroll",
               "budget_minor": 100_00, "status": "active", **over}
    r = client.post("/api/v1/ads/campaigns", headers=headers, json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def test_campaign_crud_and_permissions(client, db, super_headers, viewer_headers):
    c = _campaign(client, super_headers)
    assert c["status"] == "active"
    r = client.patch(f"/api/v1/ads/campaigns/{c['id']}", headers=super_headers, json={"status": "paused"})
    assert r.status_code == 200 and r.json()["status"] == "paused"
    # viewers cannot manage ads
    r = client.post("/api/v1/ads/advertisers", headers=viewer_headers, json={"name": "X"})
    assert r.status_code == 403


def test_event_tracking_increments_counters(client, db, super_headers):
    c = _campaign(client, super_headers, targeting={"cpm_minor": 1000})
    for _ in range(5):
        r = client.post("/api/v1/ads/events", json={"campaign_id": c["id"], "event": "impression"})
        assert r.status_code == 200
    client.post("/api/v1/ads/events", json={"campaign_id": c["id"], "event": "click"})
    client.post("/api/v1/ads/events", json={"campaign_id": c["id"], "event": "completion"})
    report = client.get("/api/v1/ads/report", headers=super_headers).json()
    camp = next(i for i in report["items"] if i["id"] == c["id"])
    assert camp["impressions"] == 5 and camp["clicks"] == 1 and camp["completions"] == 1
    assert camp["ctr_pct"] == 20.0
    assert report["totals"]["impressions"] == 5


def test_budget_exhaustion_pauses_campaign(client, db, super_headers):
    c = _campaign(client, super_headers, budget_minor=5, targeting={"cpm_minor": 10_000})  # 10/min → 0.01/impression... cpm 10000 → 10 per impression
    for _ in range(3):
        client.post("/api/v1/ads/events", json={"campaign_id": c["id"], "event": "impression"})
    r = client.get("/api/v1/ads/campaigns", headers=super_headers).json()
    camp = next(i for i in r["items"] if i["id"] == c["id"])
    assert camp["status"] == "paused"
    # paused campaigns reject further events
    r = client.post("/api/v1/ads/events", json={"campaign_id": c["id"], "event": "impression"})
    assert r.status_code == 409


def test_serving_respects_targeting_and_schedule(client, db, super_headers):
    create_published_item(db, slug="ad-target-doc", category="documentary", status="published", rights_status="tbc_owned")
    doc_campaign = _campaign(client, super_headers, targeting={"categories": ["documentary"]})
    client.post("/api/v1/ads/creatives", headers=super_headers,
                json={"campaign_id": doc_campaign["id"], "title": "Doc Ad"})

    r = client.get("/api/v1/ads/serve", params={"placement": "preroll", "category": "documentary"})
    assert r.json()["campaign_id"] == doc_campaign["id"]
    r = client.get("/api/v1/ads/serve", params={"placement": "preroll", "category": "sports"})
    assert r.json()["campaign_id"] is None  # targeting excludes sports
    r = client.get("/api/v1/ads/serve", params={"placement": "preroll"})
    assert r.json()["campaign_id"] is None  # category-targeted campaign never serves untargeted slots

    # out-of-schedule campaign does not serve
    future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)
    future_campaign = _campaign(client, super_headers, name="Future", start_at=future.isoformat())
    client.post("/api/v1/ads/creatives", headers=super_headers,
                json={"campaign_id": future_campaign["id"], "title": "Future Ad"})
    r = client.get("/api/v1/ads/serve", params={"placement": "preroll"})
    assert r.json()["campaign_id"] is None


def test_creative_management(client, db, super_headers):
    c = _campaign(client, super_headers)
    r = client.post("/api/v1/ads/creatives", headers=super_headers,
                    json={"campaign_id": c["id"], "title": "Dev Creative", "duration_seconds": 15})
    assert r.status_code == 201
    r = client.get("/api/v1/ads/serve", params={"placement": "preroll"})
    assert r.json()["creative"] is not None
