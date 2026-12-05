"""Media ingestion integrity: validation, checksums, immutable masters,
durable job queue behaviour, integrity verification, digitisation records."""
from __future__ import annotations

import hashlib
import io

from conftest import create_published_item


def _upload(client, headers, filename, content, content_id=None, **form):
    return client.post("/api/v1/media/assets",
                       files={"file": (filename, io.BytesIO(content), "application/octet-stream")},
                       data={"content_id": str(content_id)} if content_id else {},
                       headers=headers, **form)


def test_upload_validates_extension(client, db, super_headers):
    item = create_published_item(db, slug="media-item", rights_status=None)
    r = _upload(client, super_headers, "virus.exe", b"MZ...", item.id)
    assert r.status_code == 422
    r = _upload(client, super_headers, "script.sh", b"#!/bin/sh", item.id)
    assert r.status_code == 422
    r = _upload(client, super_headers, "clip.mp4", b"\x00\x01fake", item.id)
    assert r.status_code == 201, r.text


def test_upload_empty_rejected(client, db, super_headers):
    item = create_published_item(db, slug="media-item2", rights_status=None)
    r = _upload(client, super_headers, "empty.mp4", b"", item.id)
    assert r.status_code == 422


def test_checksum_recorded_and_correct(client, db, super_headers):
    item = create_published_item(db, slug="media-item3", rights_status=None)
    payload = b"archival-audio-bytes-" * 100
    r = _upload(client, super_headers, "recording.wav", payload, item.id)
    assert r.status_code == 201
    body = r.json()
    assert body["sha256"] == hashlib.sha256(payload).hexdigest()
    assert body["size_bytes"] == len(payload)
    assert body["is_master"] is True
    assert body["storage_class"] == "masters"


def test_master_is_immutable_via_api(client, db, super_headers):
    item = create_published_item(db, slug="media-item4", rights_status=None)
    r = _upload(client, super_headers, "master.mov", b"original-master", item.id)
    asset_id = r.json()["id"]
    # deletion of masters is refused (spec Part B.8)
    r = client.delete(f"/api/v1/media/assets/{asset_id}", headers=super_headers)
    assert r.status_code == 409
    # derivatives can be deleted
    r2 = client.post(
        "/api/v1/media/assets",
        files={"file": ("derivative.mp4", io.BytesIO(b"derived"), "application/octet-stream")},
        data={"content_id": str(item.id), "is_master": "false", "storage_class": "derivatives"},
        headers=super_headers)
    assert r2.status_code == 201
    r = client.delete(f"/api/v1/media/assets/{r2.json()['id']}", headers=super_headers)
    assert r.status_code == 204


def test_transcode_jobs_and_no_upscaling(client, db, super_headers):
    from app.models import MediaAsset
    item = create_published_item(db, slug="job-item", rights_status=None)
    r = _upload(client, super_headers, "sd-source.mp4", b"sd-video", item.id)
    asset_id = r.json()["id"]
    # simulate a probed 360p archival source
    asset = db.get(MediaAsset, asset_id)
    asset.height = 360
    db.commit()

    # requesting an HD profile for an SD source must be refused (no upscaling)
    r = client.post(f"/api/v1/media/assets/{asset_id}/transcode", headers=super_headers,
                    json={"profiles": ["hls_1080p"]})
    assert r.status_code == 422
    assert "upscal" in r.json()["error"]["message"].lower()

    # legitimate profiles enqueue
    r = client.post(f"/api/v1/media/assets/{asset_id}/transcode", headers=super_headers,
                    json={"profiles": ["hls_360p"]})
    assert r.status_code == 201
    assert r.json()["enqueued"][0]["profile"] == "hls_360p"

    # idempotent: enqueuing again does not duplicate
    r = client.post(f"/api/v1/media/assets/{asset_id}/transcode", headers=super_headers,
                    json={"profiles": ["hls_360p"]})
    assert r.json()["enqueued"] == []


def test_jobs_block_gracefully_without_ffmpeg(client, db, super_headers):
    from app.services.media import ffmpeg_available
    item = create_published_item(db, slug="job-item2", rights_status=None)
    r = _upload(client, super_headers, "audio.wav", b"RIFFfake", item.id)
    asset_id = r.json()["id"]
    client.post(f"/api/v1/media/assets/{asset_id}/transcode", headers=super_headers, json={"profiles": ["audio_128k"]})
    r = client.post("/api/v1/media/jobs/run-due", headers=super_headers)
    assert r.status_code == 200
    jobs = client.get("/api/v1/media/jobs", params={"asset_id": asset_id}, headers=super_headers).json()["items"]
    assert jobs, "job should exist"
    if not ffmpeg_available():
        # without FFmpeg the job parks in `blocked` with an explicit reason — never silent success
        assert jobs[0]["status"] == "blocked"
        assert "FFmpeg" in jobs[0]["error"]
    else:
        assert jobs[0]["status"] in ("succeeded", "queued", "running", "failed")


def test_integrity_verification(client, db, super_headers):
    from app.models import PreservationEvent
    item = create_published_item(db, slug="integrity-item", rights_status=None)
    r = _upload(client, super_headers, "preserve.flac", b"flac-bytes", item.id)
    asset_id = r.json()["id"]
    r = client.post(f"/api/v1/media/assets/{asset_id}/verify-integrity", headers=super_headers)
    assert r.status_code == 200
    assert r.json()["match"] is True
    events = db.query(PreservationEvent).filter_by(asset_id=asset_id).order_by(PreservationEvent.id).all()
    assert [e.event_type for e in events] == ["ingest", "integrity_check"]


def test_digitisation_record(client, db, super_headers):
    import datetime as dt
    r = client.post("/api/v1/media/digitisation", headers=super_headers, json={
        "physical_format": "Betacam SP", "condition": "good", "operator_name": "Officer A",
        "equipment": "Decoder-1", "digitised_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "qc_report_ref": "QC-001", "qc_passed": True, "preservation_location": "Vault A / Shelf 3"})
    assert r.status_code == 201
    r = client.get("/api/v1/media/digitisation", headers=super_headers)
    assert r.json()["items"][0]["physical_format"] == "Betacam SP"


def test_asset_requires_permission(client, db, viewer_headers):
    r = _upload(client, viewer_headers, "nope.mp4", b"x", None)
    assert r.status_code == 403
    assert client.get("/api/v1/media/assets", headers=viewer_headers).status_code == 403
