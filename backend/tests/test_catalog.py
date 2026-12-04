"""Public catalogue: shelves, filters, search, engagement (favourites/history/continue watching)."""
from __future__ import annotations

from conftest import create_published_item


def _seed_catalog(db):
    create_published_item(db, slug="doc-kilimanjaro", title="Kilimanjaro Sample", category="documentary",
                          year=2024, is_featured=True, synopsis="Mountain sample")
    create_published_item(db, slug="series-dar", title="Dar Stories Sample", category="tv_series",
                          year=2025, access_type="premium", is_tbc_original=True)
    create_published_item(db, slug="hist-archive", title="History Sample", category="historical_archive",
                          year=1970, synopsis="archive sample")
    create_published_item(db, slug="kids-science", title="Kids Science Sample", category="kids_education",
                          year=2024, language_code="en")
    create_published_item(db, slug="draft-hidden", title="Draft Hidden", category="movie", status="draft",
                          rights_status="tbc_owned")


def test_shelves_only_contain_visible_content(client, db):
    _seed_catalog(db)
    r = client.get("/api/v1/catalog/shelves")
    assert r.status_code == 200
    body = r.json()
    for key, items in body.items():
        assert all(i["slug"] != "draft-hidden" for i in items), f"draft leaked into shelf {key}"
    featured = {i["slug"] for i in body["featured"]}
    assert "doc-kilimanjaro" in featured
    originals = {i["slug"] for i in body["tbc_originals"]}
    assert "series-dar" in originals


def test_items_listing_filters(client, db):
    _seed_catalog(db)
    r = client.get("/api/v1/catalog/items", params={"category": "documentary"})
    assert all(i["category"] == "documentary" for i in r.json()["items"])
    r = client.get("/api/v1/catalog/items", params={"year": 2025})
    assert {i["slug"] for i in r.json()["items"]} == {"series-dar"}
    r = client.get("/api/v1/catalog/items", params={"q": "Mountain"})
    assert [i["slug"] for i in r.json()["items"]] == ["doc-kilimanjaro"]


def test_search_filters(client, db):
    _seed_catalog(db)
    r = client.get("/api/v1/catalog/search", params={"q": "sample", "language": "en"})
    assert {i["slug"] for i in r.json()["items"]} == {"kids-science"}
    r = client.get("/api/v1/catalog/search", params={"content_type": "historical_archive"})
    assert {i["slug"] for i in r.json()["items"]} == {"hist-archive"}


def test_detail_page_payload(client, db):
    _seed_catalog(db)
    r = client.get("/api/v1/catalog/items/doc-kilimanjaro")
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "Kilimanjaro Sample"
    assert body["access"]["can_play"] is True
    assert body["access"]["reason"] == "free"
    assert body["availability"] == "available"
    assert "rights" in body and "notes" not in str(body["rights"])  # internal notes never public
    assert isinstance(body["related"], list)


def test_detail_page_includes_contributors(client, db):
    """Regression: detail serialisation must not 500 when an item has contributors."""
    from app.models import ContentItem, Contributor, ContentContributor

    create_published_item(db, slug="with-contribs", title="Contrib Sample", category="tv_series")
    item = db.query(ContentItem).filter_by(slug="with-contribs").one()
    contrib = Contributor(name="Fixture Presenter (synthetic)", role_type="presenter")
    db.add(contrib)
    db.commit()
    db.add(ContentContributor(content_id=item.id, contributor_id=contrib.id, credit="Host", role_type="presenter"))
    db.commit()

    r = client.get("/api/v1/catalog/items/with-contribs")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["contributors"] == [{"name": "Fixture Presenter (synthetic)", "role_type": "presenter", "credit": "Host"}]


def test_premium_item_access_reflects_subscription(client, db, viewer_headers):
    _seed_catalog(db)
    r = client.get("/api/v1/catalog/items/series-dar", headers=viewer_headers)
    assert r.json()["access"]["can_play"] is False
    assert r.json()["access"]["reason"] == "requires_premium"


def test_favourites_and_history(client, db, viewer_headers):
    _seed_catalog(db)
    r = client.post("/api/v1/catalog/favourites/doc-kilimanjaro", headers=viewer_headers)
    assert r.status_code == 201
    r = client.get("/api/v1/catalog/favourites", headers=viewer_headers)
    assert [i["slug"] for i in r.json()["items"]] == ["doc-kilimanjaro"]

    client.post("/api/v1/catalog/history/doc-kilimanjaro/position",
                json={"position_seconds": 120}, headers=viewer_headers)
    r = client.get("/api/v1/catalog/continue-watching", headers=viewer_headers)
    assert r.json()["items"][0]["slug"] == "doc-kilimanjaro"
    assert r.json()["items"][0]["position_seconds"] == 120

    r = client.delete("/api/v1/catalog/favourites/doc-kilimanjaro", headers=viewer_headers)
    assert r.status_code == 200
    assert client.get("/api/v1/catalog/favourites", headers=viewer_headers).json()["items"] == []


def test_anonymous_access_block_on_engagement(client, db):
    assert client.get("/api/v1/catalog/favourites").status_code == 401
    assert client.get("/api/v1/catalog/continue-watching").status_code == 401


def test_channels_listed_offline_without_feeds(client, db):
    from app.models import Channel
    db.add(Channel(name="TBC 1", slug="tbc1", kind="tv", is_active=True, hls_url="", stream_status="offline"))
    db.add(Channel(name="TBC Radio", slug="tbc-radio", kind="radio", is_active=True, hls_url="", stream_status="offline",
                   audio_bitrates=[64, 128]))
    db.commit()
    r = client.get("/api/v1/catalog/channels")
    items = r.json()["items"]
    assert len(items) == 2
    # never presented as live without an authorised feed
    assert all(i["stream_status"] == "offline" and i["hls_url"] is None for i in items)
