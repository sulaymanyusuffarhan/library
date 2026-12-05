"""Token-gated HLS derivative delivery (never the master, never public).

Covers the playback path used in production once FFmpeg packages an archive
master into HLS renditions:
- every request (playlist AND segments) requires a signed playback token
- playlist rewrites segment URIs to carry the same short-lived token
- filename/profile allowlists block traversal and fabrication
- unpublished or rights-blocked titles get 404, not leaked paths
"""
from __future__ import annotations

import io
import os
import tempfile

from conftest import create_published_item


def _upload_derivative(client, headers, filename, payload: bytes, item_id: int):
    return client.post(
        "/api/v1/media/assets",
        files={"file": (filename, io.BytesIO(payload), "video/mp4")},
        data={"content_id": str(item_id), "is_master": "false", "storage_class": "derivatives"},
        headers=headers)


def _write_hls(client, db, item_id: int, upload_body: dict):
    """Simulate what the transcode worker writes into derivatives storage."""
    from app.models import Rendition
    from app.services.storage import get_storage

    asset_uid = upload_body["asset_uid"]
    asset_id = upload_body["id"]
    uid_dir = f"hls/{asset_uid}/hls_360p"
    m3u8 = (
        "#EXTM3U\n"
        "#EXT-X-VERSION:3\n"
        "#EXT-X-TARGETDURATION:6\n"
        "#EXTINF:6.000,\n"
        "seg_0000.ts\n"
        "#EXTINF:6.000,\n"
        "seg_0001.ts\n"
        "#EXT-X-ENDLIST\n"
    )
    storage = get_storage()
    with tempfile.NamedTemporaryFile("w", suffix=".m3u8", delete=False) as f:
        f.write(m3u8)
        m3u8_path = f.name
    with tempfile.NamedTemporaryFile("wb", suffix=".ts", delete=False) as f:
        f.write(b"\x47" + b"\x00" * 187)
        seg_path = f.name
    try:
        res = storage.put_file("derivatives", uid_dir + "/hls_360p.m3u8", m3u8_path)
        playlist_key = res["object_key"]  # same shape the transcode worker records
        storage.put_file("derivatives", uid_dir + "/seg_0000.ts", seg_path)
        storage.put_file("derivatives", uid_dir + "/seg_0001.ts", seg_path)
    finally:
        os.unlink(m3u8_path)
        os.unlink(seg_path)
    db.add(Rendition(asset_id=asset_id, profile="hls_360p", container="hls",
                     hls_master_path=playlist_key,
                     bitrate_kbps=800, width=640, height=360))
    db.commit()
    return asset_id


def test_hls_requires_publish_and_token(client, db, viewer_headers, super_headers):
    item = create_published_item(db, slug="hls-item", status="published", rights_status="tbc_owned")
    r = _upload_derivative(client, super_headers, "playback.mp4", b"\x00" * 512, item.id)
    assert r.status_code == 201
    asset_id = _write_hls(client, db, item.id, r.json())

    # anonymous: playlist and segment are refused
    assert client.get(f"/api/v1/media/hls/{asset_id}/hls_360p/hls_360p.m3u8").status_code == 403
    assert client.get(f"/api/v1/media/hls/{asset_id}/hls_360p/seg_0000.ts").status_code == 403

    # entitled viewer gets a token; playlist_url points at the gated HLS route
    r = client.post("/api/v1/playback/token", headers=viewer_headers, json={"content_slug": "hls-item"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["playlist_url"].startswith(f"/api/v1/media/hls/{asset_id}/hls_360p/hls_360p.m3u8?token=")
    token = body["token"]

    # playlist served; segment URIs rewritten to carry the same token
    r = client.get(f"/api/v1/media/hls/{asset_id}/hls_360p/hls_360p.m3u8", params={"token": token})
    assert r.status_code == 200
    assert "application/vnd.apple.mpegurl" in r.headers["content-type"]
    assert f"seg_0000.ts?token={token}" in r.text
    assert f"seg_0001.ts?token={token}" in r.text

    # segments play with the same token
    r = client.get(f"/api/v1/media/hls/{asset_id}/hls_360p/seg_0000.ts", params={"token": token})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("video/mp2t")

    # tampered token rejected
    assert client.get(f"/api/v1/media/hls/{asset_id}/hls_360p/seg_0000.ts",
                      params={"token": token[:-2] + "xx"}).status_code == 403

    # traversal / profile fabrication refused
    assert client.get(f"/api/v1/media/hls/{asset_id}/hls_360p/..%2F..%2Fsecret", params={"token": token}).status_code in (404, 422)
    assert client.get(f"/api/v1/media/hls/{asset_id}/..%2Fmasters/hls_360p.m3u8", params={"token": token}).status_code in (404, 422)
    assert client.get(f"/api/v1/media/hls/{asset_id}/hls_9999x/hls_9999x.m3u8", params={"token": token}).status_code == 404


def test_hls_not_visible_until_published_and_rights_active(client, db, super_headers, viewer_headers):
    item = create_published_item(db, slug="hls-draft", status="draft", rights_status=None)
    r = _upload_derivative(client, super_headers, "playback.mp4", b"\x00" * 256, item.id)
    asset_id = _write_hls(client, db, item.id, r.json())
    # forge a syntactically valid token for this content id, but the item is unpublished
    from app.security import create_playback_token
    token, _ = create_playback_token(viewer_headers and 1 or 1, None, item.id, "fakeuid")
    r = client.get(f"/api/v1/media/hls/{asset_id}/hls_360p/hls_360p.m3u8", params={"token": token})
    assert r.status_code == 404


def test_hls_404_for_master_only_item(client, db, super_headers, viewer_headers):
    item = create_published_item(db, slug="hls-master-only", status="published", rights_status="tbc_owned")
    r = client.post(
        "/api/v1/media/assets",
        files={"file": ("master.mp4", io.BytesIO(b"master-bytes"), "video/mp4")},
        data={"content_id": str(item.id), "is_master": "true", "storage_class": "masters"},
        headers=super_headers)
    assert r.status_code == 201
    asset_id = r.json()["id"]
    from app.security import create_playback_token
    token, _ = create_playback_token(1, None, item.id, "fakeuid")
    r = client.get(f"/api/v1/media/hls/{asset_id}/hls_360p/hls_360p.m3u8", params={"token": token})
    assert r.status_code == 404  # masters are never served, and no rendition exists
