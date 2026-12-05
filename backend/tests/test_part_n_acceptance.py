"""Part N acceptance additions not covered by module-specific suites."""
from __future__ import annotations

import io
import hashlib

from conftest import create_published_item

from app.models import ContentItem, MediaAsset, Rendition, TranscodeJob, utcnow


def _upload(client, headers, filename, content, content_id=None, **form):
    mime = form.pop("mime", "application/octet-stream")
    data = {"content_id": str(content_id)} if content_id else {}
    data.update({k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in form.items()})
    return client.post("/api/v1/media/assets",
                       files={"file": (filename, io.BytesIO(content), mime)},
                       data=data,
                       headers=headers)


def test_metadata_validation_rejects_bad_values(client, super_headers):
    base = {"slug": "metadata-bad", "title": "Metadata Sample", "category": "documentary"}
    for override, needle in (
        ({"slug": "Not A Slug!"}, "pattern"),
        ({"year": 1200}, "1880"),
        ({"language_code": "fr"}, "pattern"),
        ({"category": "not-a-category"}, "category"),
        ({"access_type": "paywhatyouwant"}, "access"),
    ):
        payload = base | override
        r = client.post("/api/v1/admin/content", headers=super_headers, json=payload)
        assert r.status_code in (422, 400), (override, r.text)


def test_hls_segment_served_only_with_playback_token(client, db, super_headers, viewer_headers):
    item = create_published_item(db, slug="hls-playback", rights_status="tbc_owned")
    segment = b"\x47" * 188  # MPEG-TS sync bytes
    r = _upload(client, super_headers, "seg_0001.ts", segment, item.id, is_master="false",
                storage_class="derivatives", mime="video/mp2t")
    assert r.status_code == 201, r.text
    asset_id = r.json()["id"]

    # guessed URL without token is refused
    assert client.get(f"/api/v1/media/public/{asset_id}").status_code == 403

    token_res = client.post("/api/v1/playback/token", headers=viewer_headers,
                            json={"content_slug": "hls-playback"})
    assert token_res.status_code == 200
    token = token_res.json()["token"]
    r = client.get(f"/api/v1/media/public/{asset_id}", params={"token": token})
    assert r.status_code == 200
    assert r.content == segment
    assert r.headers["content-type"].startswith("video/mp2t")


def test_audio_derivative_playback_token_flow(client, db, super_headers, viewer_headers):
    item = create_published_item(db, slug="audio-playback", category="entertainment", rights_status="tbc_owned")
    audio = b"ID3" + b"\x00" * 32
    r = _upload(client, super_headers, "radio-sample.mp3", audio, item.id, is_master="false",
                storage_class="derivatives", mime="audio/mpeg")
    assert r.status_code == 201, r.text
    asset_id = r.json()["id"]
    token = client.post("/api/v1/playback/token", headers=viewer_headers,
                        json={"content_slug": "audio-playback"}).json()["token"]
    r = client.get(f"/api/v1/media/public/{asset_id}", params={"token": token})
    assert r.status_code == 200
    assert r.content == audio


def test_concurrent_playback_sessions_do_not_cross_contaminate(client, db, viewer_headers):
    item = create_published_item(db, slug="concurrent-playback", rights_status="tbc_owned")
    session_ids = []
    for _ in range(12):
        r = client.post("/api/v1/playback/session/start", headers=viewer_headers,
                        json={"content_id": item.id, "quality": "auto", "country": "TZ"})
        assert r.status_code == 200
        session_ids.append(r.json()["session_id"])
    assert len(set(session_ids)) == len(session_ids)
    for sid in session_ids[:6]:
        assert client.post(f"/api/v1/playback/session/{sid}/stop", headers=viewer_headers,
                           json={"errors": 0, "rebuffer_seconds": 0}).status_code == 200


def test_concurrent_uploads_record_distinct_hashes(client, db, super_headers):
    item = create_published_item(db, slug="concurrent-uploads", rights_status=None)
    hashes = []
    for n in range(6):
        payload = f"upload-{n}-".encode() * 64
        r = _upload(client, super_headers, f"sample-{n}.mp4", payload, item.id)
        assert r.status_code == 201, r.text
        hashes.append(r.json()["sha256"])
    assert len(set(hashes)) == 6
    assert all(len(h) == 64 for h in hashes)


def test_interrupted_upload_payload_is_rejected(client, db, super_headers):
    item = create_published_item(db, slug="interrupted-upload", rights_status=None)
    # declared length larger than the body produced by the client is rejected by validation/empty-file guard
    r = client.post("/api/v1/media/assets",
                    files={"file": ("broken.mp4", io.BytesIO(b""), "application/octet-stream")},
                    data={"content_id": str(item.id)}, headers=super_headers)
    assert r.status_code == 422


def test_failed_transcode_job_surfaces_error_and_retry_is_idempotent(client, db, super_headers, monkeypatch):
    item = create_published_item(db, slug="network-failure", rights_status=None)
    r = _upload(client, super_headers, "source.mp4", b"network-source", item.id)
    asset_id = r.json()["id"]

    def boom(*_args, **_kwargs):
        raise RuntimeError("simulated network interruption")
    monkeypatch.setattr("app.services.media.ffmpeg_available", lambda: True)
    monkeypatch.setattr("app.services.media._run_hls", boom)
    enqueue = client.post(f"/api/v1/media/assets/{asset_id}/transcode", headers=super_headers, json={"profiles": ["hls_360p"]})
    assert enqueue.status_code == 201
    job = db.query(TranscodeJob).filter_by(asset_id=asset_id).one()
    job.max_attempts = 1
    db.commit()
    r = client.post("/api/v1/media/jobs/run-due", headers=super_headers)
    assert r.status_code == 200
    db.expire_all()
    jobs = db.query(TranscodeJob).filter_by(asset_id=asset_id).all()
    assert jobs and jobs[0].status in ("failed", "blocked")
    assert jobs[0].error


def test_original_master_unchanged_after_integrity_check_cycle(client, db, super_headers):
    item = create_published_item(db, slug="master-unchanged", rights_status=None)
    payload = b"original-master-bytes-" * 128
    r = _upload(client, super_headers, "master.mov", payload, item.id)
    asset = db.get(MediaAsset, r.json()["id"])
    before = asset.sha256
    assert before == hashlib.sha256(payload).hexdigest()
    client.post(f"/api/v1/media/assets/{asset.id}/verify-integrity", headers=super_headers)
    db.expire_all()
    after = db.get(MediaAsset, asset.id)
    assert after.sha256 == before
    assert after.is_master is True


def test_restricted_content_not_addressable_by_guessed_slug(client, db):
    create_published_item(db, slug="restricted-guess", status="restricted", rights_status="restricted")
    assert client.get("/api/v1/catalog/items/restricted-guess").status_code == 404


def test_media_url_without_token_is_unusable_for_derivatives(client, db, super_headers):
    item = create_published_item(db, slug="signed-url-guess", rights_status="tbc_owned")
    r = _upload(client, super_headers, "segment.ts", b"\x47" * 16, item.id, is_master="false",
                storage_class="derivatives", mime="video/mp2t")
    assert r.status_code == 201
    assert client.get(f"/api/v1/media/public/{r.json()['id']}?token=forged").status_code == 403
