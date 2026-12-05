"""Phase 5 live broadcasting: source control, EPG, monitoring, sessions."""
from __future__ import annotations

import datetime as dt

from conftest import make_user

from app.models import Channel, ChannelHealthCheck, PlaybackSession, utcnow


def _channel(db, slug="tbc1", kind="tv", status="offline", hls_url=""):
    ch = Channel(name=slug.upper(), slug=slug, kind=kind, description="Test channel",
                 is_active=True, hls_url=hls_url, stream_status=status,
                 audio_bitrates=[64, 128] if kind == "radio" else [])
    db.add(ch)
    db.commit()
    db.refresh(ch)
    return ch


def _now():
    return utcnow().replace(microsecond=0)


def test_feed_check_records_health_history(client, db, super_headers, monkeypatch):
    ch = _channel(db, "tbc1", "tv", "offline", "https://broadcast.tbc.invalid/tbc1.m3u8")

    def fake_probe(url):
        assert url.endswith("tbc1.m3u8")
        return "online", "HTTP 200", 12.5, 200
    monkeypatch.setattr("app.routers.ops._probe_feed", fake_probe)

    r = client.post(f"/api/v1/admin/channels/{ch.id}/check-feed", headers=super_headers)
    assert r.status_code == 200
    assert r.json()["stream_status"] == "online"
    check = db.query(ChannelHealthCheck).filter_by(channel_id=ch.id).one()
    assert check.status == "online" and check.http_status == 200 and check.latency_ms == 12.5

    r = client.get("/api/v1/admin/channels/health", headers=super_headers)
    assert r.status_code == 200
    item = next(i for i in r.json()["items"] if i["channel_id"] == ch.id)
    assert item["stream_status"] == "online"
    assert item["recent_checks"][0]["reason"] == "HTTP 200"
    assert item["availability_last_20"] == 100.0


def test_feed_check_failure_is_recorded_not_raised(client, db, super_headers, monkeypatch):
    ch = _channel(db, "tbc2", "tv", "online", "https://broadcast.tbc.invalid/tbc2.m3u8")

    def fake_probe(_url):
        return "error", "connection refused", 31.0, None
    monkeypatch.setattr("app.routers.ops._probe_feed", fake_probe)

    r = client.post(f"/api/v1/admin/channels/{ch.id}/check-feed", headers=super_headers)
    assert r.status_code == 200
    assert r.json()["stream_status"] == "error"
    assert db.query(ChannelHealthCheck).filter_by(channel_id=ch.id, status="error").count() == 1
    db.expire_all()
    assert db.get(Channel, ch.id).stream_status == "error"


def test_epg_create_rejects_overlap_and_supports_edit_delete(client, db, super_headers):
    ch = _channel(db, "bongofm", "radio")
    start = _now() + dt.timedelta(hours=1)
    body = {"title": "Development News Bulletin", "description": "Synthetic schedule fixture",
            "start_at": start.isoformat(), "end_at": (start + dt.timedelta(hours=1)).isoformat()}
    r = client.post(f"/api/v1/admin/channels/{ch.id}/schedule", headers=super_headers, json=body)
    assert r.status_code == 201
    entry_id = r.json()["id"]

    overlap = {**body, "title": "Overlapping Show", "start_at": (start + dt.timedelta(minutes=30)).isoformat(),
               "end_at": (start + dt.timedelta(minutes=90)).isoformat()}
    r = client.post(f"/api/v1/admin/channels/{ch.id}/schedule", headers=super_headers, json=overlap)
    assert r.status_code == 409

    r = client.patch(f"/api/v1/admin/channels/{ch.id}/schedule/{entry_id}", headers=super_headers,
                     json={"title": "Updated Bulletin"})
    assert r.status_code == 200 and r.json()["title"] == "Updated Bulletin"

    r = client.get(f"/api/v1/admin/channels/{ch.id}/schedule", headers=super_headers)
    assert [e["id"] for e in r.json()["items"]] == [entry_id]

    r = client.delete(f"/api/v1/admin/channels/{ch.id}/schedule/{entry_id}", headers=super_headers)
    assert r.status_code == 204


def test_live_session_heartbeat_and_concurrency(client, db, super_headers, viewer_headers):
    viewer = make_user(db, "phase5-viewer@tbcmax.co.tz", ["public_viewer"], staff=False)
    ch = _channel(db, "tbc1", "tv", "online", "https://broadcast.tbc.invalid/tbc1.m3u8")
    r = client.post("/api/v1/playback/session/start", headers=viewer_headers,
                    json={"channel_id": ch.id, "quality": "auto", "country": "TZ"})
    assert r.status_code == 200
    session_id = r.json()["session_id"]

    r = client.post(f"/api/v1/playback/session/{session_id}/heartbeat", headers=viewer_headers,
                    json={"errors": 1, "rebuffer_seconds": 2.5})
    assert r.status_code == 200
    s = db.get(PlaybackSession, session_id)
    assert s.errors == 1 and s.rebuffer_seconds == 2.5 and s.last_heartbeat_at is not None

    # concurrency view counts fresh heartbeats only
    stale = PlaybackSession(user_id=viewer.id, channel_id=ch.id, quality="auto",
                            started_at=utcnow() - dt.timedelta(minutes=5),
                            last_heartbeat_at=utcnow() - dt.timedelta(minutes=5))
    db.add(stale)
    db.commit()
    r = client.get("/api/v1/admin/channels/health", headers=super_headers)
    item = next(i for i in r.json()["items"] if i["channel_id"] == ch.id)
    assert item["active_viewers"] == 1

    r = client.post(f"/api/v1/playback/session/{session_id}/stop", headers=viewer_headers,
                    json={"errors": 1, "rebuffer_seconds": 2.5})
    assert r.status_code == 200


def test_live_session_blocked_when_channel_offline(client, db, viewer_headers):
    ch = _channel(db, "tbc-taifa", "tv", "offline", "")
    r = client.post("/api/v1/playback/session/start", headers=viewer_headers,
                    json={"channel_id": ch.id, "quality": "auto"})
    assert r.status_code == 409
    assert "not online" in r.json()["error"]["message"]


def test_public_channel_catalog_flags_offline_and_hides_url(client, db):
    _channel(db, "safari", "tv", "offline", "https://broadcast.tbc.invalid/safari.m3u8")
    r = client.get("/api/v1/catalog/channels?kind=tv")
    assert r.status_code == 200
    item = next(i for i in r.json()["items"] if i["slug"] == "safari")
    assert item["stream_status"] == "offline"
    assert item["hls_url"] is None
