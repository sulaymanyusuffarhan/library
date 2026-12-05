"""Account area: profile details, devices, own transactions, profile PIN."""
from __future__ import annotations

import datetime as dt

from conftest import DEFAULT_PASSWORD, auth_headers, make_user

from sqlalchemy import select

from app.models import Channel, ScheduleEntry


def test_profile_update_dob_and_mobile(client, db):
    user = make_user(db, "acct-dob@tbcmax.co.tz", ["public_viewer"], staff=False)
    r = client.patch("/api/v1/auth/me", json={"date_of_birth": "1990-06-15", "mobile": "+255 700 000 000", "full_name": "Test Viewer"},
                     headers=auth_headers(db, user))
    assert r.status_code == 200
    body = r.json()
    assert body["date_of_birth"] == "1990-06-15"
    assert body["mobile"] == "+255 700 000 000"
    assert body["full_name"] == "Test Viewer"


def test_profile_update_rejects_future_dob(client, db):
    user = make_user(db, "acct-dob2@tbcmax.co.tz", ["public_viewer"], staff=False)
    future = (dt.date.today() + dt.timedelta(days=30)).isoformat()
    r = client.patch("/api/v1/auth/me", json={"date_of_birth": future}, headers=auth_headers(db, user))
    assert r.status_code == 422


def test_profile_pin_set_verify_clear(client, db):
    user = make_user(db, "acct-pin@tbcmax.co.tz", ["public_viewer"], staff=False)
    h = auth_headers(db, user)
    r = client.post("/api/v1/auth/pin", json={"pin": "1234"}, headers=h)
    assert r.status_code == 201

    me = client.get("/api/v1/auth/me", headers=h).json()
    assert me["pin_set"] is True

    ok = client.post("/api/v1/auth/pin/verify", json={"pin": "1234"}, headers=h).json()
    assert ok["ok"] is True
    bad = client.post("/api/v1/auth/pin/verify", json={"pin": "9999"}, headers=h).json()
    assert bad["ok"] is False

    r = client.delete("/api/v1/auth/pin", headers=h)
    assert r.status_code == 204
    me = client.get("/api/v1/auth/me", headers=h).json()
    assert me["pin_set"] is False
    r = client.post("/api/v1/auth/pin/verify", json={"pin": "1234"}, headers=h)
    assert r.status_code == 400


def test_device_list_and_remove(client, db):
    user = make_user(db, "acct-dev@tbcmax.co.tz", ["public_viewer"], staff=False)
    other = make_user(db, "acct-dev2@tbcmax.co.tz", ["public_viewer"], staff=False)
    h = auth_headers(db, user)

    r = client.post("/api/v1/auth/devices", json={"name": "Laptop", "platform": "web", "fingerprint": "fp-abc"}, headers=h)
    assert r.status_code == 201

    listed = client.get("/api/v1/auth/devices", headers=h).json()
    assert len(listed["items"]) == 1
    device_id = listed["items"][0]["id"]

    # another user cannot remove it
    r = client.delete(f"/api/v1/auth/devices/{device_id}", headers=auth_headers(db, other))
    assert r.status_code == 404

    r = client.delete(f"/api/v1/auth/devices/{device_id}", headers=h)
    assert r.status_code == 204
    assert client.get("/api/v1/auth/devices", headers=h).json()["items"] == []


def test_own_transactions_scoped_to_caller(client, db):
    user = make_user(db, "acct-tx@tbcmax.co.tz", ["public_viewer"], staff=False)
    r = client.get("/api/v1/billing/transactions/me", headers=auth_headers(db, user))
    assert r.status_code == 200
    assert r.json()["items"] == []


def test_epg_public_returns_channel_with_blocks(client, db):
    ch = db.execute(select(Channel)).scalars().first()
    if ch is None:
        ch = Channel(name="EPG Fixture TV", slug="epg-fixture-tv", kind="tv",
                     description="fixture", is_active=True, hls_url="", stream_status="offline")
        db.add(ch)
        db.commit()
    day = dt.date.today()
    start = dt.datetime(day.year, day.month, day.day, 6, 0)
    db.add(ScheduleEntry(channel_id=ch.id, title="[DEV fixture] Morning block", description="fixture",
                         start_at=start, end_at=start + dt.timedelta(hours=3)))
    db.commit()

    r = client.get(f"/api/v1/catalog/epg?date={day.isoformat()}")
    assert r.status_code == 200
    body = r.json()
    assert body["date"] == day.isoformat()
    match = next((c for c in body["channels"] if c["slug"] == ch.slug), None)
    assert match is not None
    assert any(e["title"] == "[DEV fixture] Morning block" for e in match["epg"])
    # invalid date format is rejected
    r = client.get("/api/v1/catalog/epg?date=notadate")
    assert r.status_code == 422


def test_epg_no_feed_leaks_hls_url(client, db):
    ch = Channel(name="EPG Leak TV", slug="epg-leak-tv", kind="tv",
                 description="fixture", is_active=True, hls_url="", stream_status="offline")
    db.add(ch)
    db.commit()
    r = client.get("/api/v1/catalog/epg")
    assert r.status_code == 200
    match = next((c for c in r.json()["channels"] if c["slug"] == "epg-leak-tv"), None)
    assert match is not None
    assert match["hls_url"] is None
