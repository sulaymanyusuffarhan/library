"""Publication workflow + rights gate: restricted content must never be
publicly reachable, including via direct API calls and guessed URLs (Part N)."""
from __future__ import annotations

import datetime as dt

from conftest import create_published_item, publish_via_api


def _create(client, headers, slug="wf-item", **over):
    payload = {
        "slug": slug, "title": f"Workflow {slug}", "category": "documentary",
        "year": 2020, "language_code": "sw", "content_rating": "PG", "access_type": "free",
        **over,
    }
    r = client.post("/api/v1/admin/content", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_full_workflow_to_published(client, db, super_headers):
    item = _create(client, super_headers, slug="wf-full")
    result = publish_via_api(client, super_headers, item["id"])
    assert result["status"] == "published"
    # now publicly visible
    r = client.get(f"/api/v1/catalog/items/{item['slug']}")
    assert r.status_code == 200


def test_publish_blocked_without_rights(client, db, super_headers):
    item = _create(client, super_headers, slug="wf-no-rights")
    # drive to approved
    for action in ("submit", "advance", "advance", "approve"):
        r = client.post(f"/api/v1/admin/content/{item['id']}/workflow", json={"action": action}, headers=super_headers)
        assert r.status_code == 200
    # publish must be blocked: no rights record
    r = client.post(f"/api/v1/admin/content/{item['id']}/workflow", json={"action": "publish"}, headers=super_headers)
    assert r.status_code == 409
    assert "rights" in r.json()["error"]["message"].lower()
    # and still not public
    assert client.get(f"/api/v1/catalog/items/wf-no-rights").status_code == 404

    # rights officer records TBC-owned → publication unblocked
    rr = client.put(f"/api/v1/admin/content/{item['id']}/rights",
                    headers=_headers_for(db, "rights_copyright_officer"),
                    json={"status": "tbc_owned", "owner": "TBC"})
    assert rr.status_code == 200
    r = client.post(f"/api/v1/admin/content/{item['id']}/workflow", json={"action": "publish"}, headers=super_headers)
    assert r.status_code == 200
    assert client.get("/api/v1/catalog/items/wf-no-rights").status_code == 200


def _headers_for(db, role_name):
    from conftest import auth_headers, make_user
    user = make_user(db, f"{role_name}@tbcmax.co.tz", [role_name], staff=True)
    return auth_headers(db, user)


def test_draft_and_unpublished_items_are_404_publicly(client, db, super_headers):
    draft = create_published_item(db, slug="guessed-draft", status="draft", rights_status="tbc_owned")
    unpublished = create_published_item(db, slug="guessed-unpub", status="unpublished", rights_status="tbc_owned")
    restricted = create_published_item(db, slug="guessed-restricted", status="restricted", rights_status="tbc_owned")
    for slug in ("guessed-draft", "guessed-unpub", "guessed-restricted"):
        assert client.get(f"/api/v1/catalog/items/{slug}").status_code == 404
    # and they never appear in listings/shelves/search
    r = client.get("/api/v1/catalog/items")
    slugs = {i["slug"] for i in r.json()["items"]}
    assert not (slugs & {"guessed-draft", "guessed-unpub", "guessed-restricted"})
    r = client.get("/api/v1/catalog/search", params={"q": "guessed"})
    assert all(i["slug"].startswith("guessed") is False for i in r.json()["items"])


def test_non_permitted_rights_statuses_hide_content(client, db):
    for status in ("under_review", "unknown", "restricted", "third_party"):
        item = create_published_item(db, slug=f"rights-{status}", status="published", rights_status=status)
        assert client.get(f"/api/v1/catalog/items/rights-{status}").status_code == 404, status
        assert not item.id in {i["id"] for i in client.get("/api/v1/catalog/items").json()["items"]}


def test_expired_licence_hides_content(client, db):
    past = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
    create_published_item(db, slug="licence-expired", status="published", rights_status="licensed", rights_expiry=past)
    assert client.get("/api/v1/catalog/items/licence-expired").status_code == 404


def test_public_domain_verified_is_visible(client, db):
    create_published_item(db, slug="pd-verified", status="published", rights_status="public_domain_verified")
    assert client.get("/api/v1/catalog/items/pd-verified").status_code == 200


def test_reject_returns_to_draft(client, db, super_headers):
    item = _create(client, super_headers, slug="wf-reject")
    client.post(f"/api/v1/admin/content/{item['id']}/workflow", json={"action": "submit"}, headers=super_headers)
    r = client.post(f"/api/v1/admin/content/{item['id']}/workflow", json={"action": "reject", "comment": "metadata incomplete"}, headers=super_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "draft"


def test_unpublish_and_restrict(client, db, super_headers):
    item = create_published_item(db, slug="wf-live", status="published", rights_status="tbc_owned")
    r = client.post(f"/api/v1/admin/content/{item.id}/workflow", json={"action": "unpublish"}, headers=super_headers)
    assert r.status_code == 200 and r.json()["status"] == "unpublished"
    assert client.get("/api/v1/catalog/items/wf-live").status_code == 404


def test_takedown_acceptance_restricts_content(client, db, super_headers):
    item = create_published_item(db, slug="wf-takedown", status="published", rights_status="tbc_owned")
    r = client.post("/api/v1/admin/takedowns", headers=super_headers,
                    json={"content_id": item.id, "requester": "Complaints Desk", "reason": "rights dispute"})
    assert r.status_code == 201
    r = client.post(f"/api/v1/admin/takedowns/{r.json()['id']}/handle", headers=super_headers, json={"decision": "accepted"})
    assert r.status_code == 200
    assert r.json()["content_status"] == "restricted"
    assert client.get("/api/v1/catalog/items/wf-takedown").status_code == 404


def test_cannot_skip_workflow_stages(client, db, super_headers):
    item = _create(client, super_headers, slug="wf-skip")
    r = client.post(f"/api/v1/admin/content/{item['id']}/workflow", json={"action": "publish"}, headers=super_headers)
    assert r.status_code == 409  # must go through review stages first
    r = client.post(f"/api/v1/admin/content/{item['id']}/workflow", json={"action": "approve"}, headers=super_headers)
    assert r.status_code == 409  # approve only at technical_review
