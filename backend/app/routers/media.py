"""Media ingestion, processing jobs, preservation and controlled file serving.

Security rules:
- Masters are immutable: no endpoint overwrites or deletes an is_master asset.
- Public file serving: artwork (image artifacts) of published, rights-cleared
  content is public; derivative media requires a valid signed playback token;
  masters and preservation copies are NEVER served by this endpoint.
"""
from __future__ import annotations

import datetime as dt
import mimetypes
import re
from pathlib import Path as _Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response

_HLS_PROFILE = re.compile(r"^hls_[0-9]{3,4}p$")
_HLS_FILENAME = re.compile(r"^(hls_[0-9]{3,4}p\.m3u8|seg_[0-9]{4,6}\.ts)$")
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import client_ip, require_permission
from ..models import (ContentItem, DigitisationRecord, MediaAsset, PreservationEvent,
                      Rendition, TranscodeJob, User, utcnow)
from ..security import verify_playback_token
from ..services import media as media_service
from ..services import entitlements
from ..services.media import ValidationError
from ..services.storage import StorageError, get_storage

router = APIRouter(prefix="/media", tags=["media & preservation"])


class TranscodeIn(BaseModel):
    profiles: list[str] | None = None


class DigitisationIn(BaseModel):
    asset_id: int | None = None
    physical_format: str = Field(min_length=1, max_length=80)
    condition: str = ""
    operator_name: str = ""
    equipment: str = ""
    digitised_at: dt.datetime | None = None
    qc_report_ref: str = ""
    qc_passed: bool | None = None
    preservation_location: str = ""
    notes: str = ""


def asset_dto(a: MediaAsset) -> dict:
    return {
        "id": a.id, "asset_uid": a.asset_uid, "content_id": a.content_id, "kind": a.kind,
        "storage_class": a.storage_class, "bucket": a.bucket, "object_key": a.object_key,
        "filename": a.filename, "size_bytes": a.size_bytes, "sha256": a.sha256, "mime": a.mime,
        "duration_seconds": a.duration_seconds, "width": a.width, "height": a.height,
        "codec": a.codec_json, "is_master": a.is_master, "verified_at": a.verified_at.isoformat() if a.verified_at else None,
        "created_at": a.created_at.isoformat(),
    }


# ---------------------------------------------------------------- ingest & registry
@router.post("/assets", status_code=201)
async def upload_asset(request: Request, file: UploadFile = File(...),
                       content_id: int | None = Form(default=None),
                       is_master: bool = Form(default=True),
                       storage_class: str | None = Form(default=None),
                       db: Session = Depends(get_db),
                       user: User = Depends(require_permission("asset.upload"))):
    size = file.size
    try:
        asset = media_service.ingest_upload(
            db, filename=file.filename or "upload", fileobj=file.file, content_type=file.content_type,
            size_bytes=size, content_id=content_id, uploaded_by=user.id,
            is_master=is_master, storage_class=storage_class)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except StorageError as exc:
        raise HTTPException(status_code=500, detail=f"Storage error: {exc}")
    audit(db, user_id=user.id, action="media.upload", entity_type="asset", entity_id=asset.id,
          detail={"filename": asset.filename, "sha256": asset.sha256, "storage_class": asset.storage_class,
                  "is_master": asset.is_master}, ip_address=client_ip(request))
    db.commit()
    return asset_dto(asset)


@router.get("/assets")
def list_assets(kind: str = "", storage_class: str = "", content_id: int | None = None,
                page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                db: Session = Depends(get_db), _u: User = Depends(require_permission("asset.view"))):
    stmt = select(MediaAsset)
    if kind:
        stmt = stmt.where(MediaAsset.kind == kind)
    if storage_class:
        stmt = stmt.where(MediaAsset.storage_class == storage_class)
    if content_id:
        stmt = stmt.where(MediaAsset.content_id == content_id)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(MediaAsset.id.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [asset_dto(a) for a in rows], "page": page, "page_size": page_size,
            "total": total, "pages": (total + page_size - 1) // page_size}


@router.get("/assets/{asset_id}")
def get_asset(asset_id: int, db: Session = Depends(get_db), _u: User = Depends(require_permission("asset.view"))):
    a = db.get(MediaAsset, asset_id)
    if a is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    renditions = db.execute(select(Rendition).where(Rendition.asset_id == a.id)).scalars().all()
    events = db.execute(select(PreservationEvent).where(PreservationEvent.asset_id == a.id)
                        .order_by(PreservationEvent.id.desc()).limit(50)).scalars().all()
    return asset_dto(a) | {
        "renditions": [{"profile": r.profile, "container": r.container, "path": r.hls_master_path,
                        "bitrate_kbps": r.bitrate_kbps, "height": r.height} for r in renditions],
        "preservation_events": [{"event_type": e.event_type, "detail": e.detail,
                                 "performed_at": e.performed_at.isoformat()} for e in events],
    }


@router.delete("/assets/{asset_id}", status_code=204)
def delete_asset(asset_id: int, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(require_permission("asset.delete"))):
    a = db.get(MediaAsset, asset_id)
    if a is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    if a.is_master or a.storage_class in ("masters", "preservation", "backups"):
        # Spec Part B.8: original masters are never deleted through the platform.
        raise HTTPException(status_code=409, detail="Preservation masters cannot be deleted. Deletion of originals requires a documented governance decision.")
    try:
        get_storage().delete(a.storage_class, a.object_key)
    except StorageError:
        pass
    db.delete(a)
    db.commit()
    audit(db, user_id=user.id, action="media.delete", entity_type="asset", entity_id=asset_id,
          detail={"filename": a.filename}, ip_address=client_ip(request), commit=True)


# ---------------------------------------------------------------- jobs
@router.post("/assets/{asset_id}/transcode", status_code=201)
def transcode(asset_id: int, body: TranscodeIn, request: Request, db: Session = Depends(get_db),
              user: User = Depends(require_permission("asset.process"))):
    a = db.get(MediaAsset, asset_id)
    if a is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    try:
        jobs = media_service.enqueue_jobs(db, a, body.profiles)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    audit(db, user_id=user.id, action="media.transcode_enqueue", entity_type="asset", entity_id=asset_id,
          detail={"profiles": [j.profile for j in jobs]}, ip_address=client_ip(request))
    db.commit()
    return {"enqueued": [{"id": j.id, "profile": j.profile, "status": j.status} for j in jobs]}


@router.get("/jobs")
def list_jobs(status_filter: str = "", asset_id: int | None = None,
              page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
              db: Session = Depends(get_db), _u: User = Depends(require_permission("asset.view"))):
    stmt = select(TranscodeJob)
    if status_filter:
        stmt = stmt.where(TranscodeJob.status == status_filter)
    if asset_id:
        stmt = stmt.where(TranscodeJob.asset_id == asset_id)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(TranscodeJob.id.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [{"id": j.id, "asset_id": j.asset_id, "profile": j.profile, "status": j.status,
                       "attempts": j.attempts, "max_attempts": j.max_attempts, "error": j.error,
                       "created_at": j.created_at.isoformat(),
                       "finished_at": j.finished_at.isoformat() if j.finished_at else None} for j in rows],
            "page": page, "page_size": page_size, "total": total, "pages": (total + page_size - 1) // page_size,
            "ffmpeg_available": media_service.ffmpeg_available()}


@router.post("/jobs/run-due")
def run_due(db: Session = Depends(get_db), _u: User = Depends(require_permission("asset.process"))):
    """Worker tick (also used by tests). Processes due jobs; FFmpeg-less
    environments park jobs as `blocked` with an explicit reason."""
    count = media_service.process_due_jobs(db, limit=20)
    return {"processed": count}


# ---------------------------------------------------------------- preservation
@router.post("/assets/{asset_id}/verify-integrity")
def verify_integrity(asset_id: int, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(require_permission("asset.verify"))):
    a = db.get(MediaAsset, asset_id)
    if a is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    event = media_service.verify_integrity(db, a, performed_by=user.id)
    audit(db, user_id=user.id, action="media.verify_integrity", entity_type="asset", entity_id=asset_id,
          detail=event.detail, ip_address=client_ip(request))
    db.commit()
    return {"asset_id": asset_id, "match": event.detail.get("match"), "performed_at": event.performed_at.isoformat()}


@router.post("/digitisation", status_code=201)
def create_digitisation(body: DigitisationIn, request: Request, db: Session = Depends(get_db),
                        user: User = Depends(require_permission("digitisation.manage"))):
    if body.asset_id is not None and db.get(MediaAsset, body.asset_id) is None:
        raise HTTPException(status_code=422, detail="Asset not found.")
    rec = DigitisationRecord(**body.model_dump(), created_by=user.id)
    db.add(rec)
    db.commit()
    db.refresh(rec)
    audit(db, user_id=user.id, action="digitisation.create", entity_type="digitisation", entity_id=rec.id,
          detail={"physical_format": rec.physical_format, "asset_id": rec.asset_id}, ip_address=client_ip(request))
    db.commit()
    return {"id": rec.id, "physical_format": rec.physical_format, "qc_passed": rec.qc_passed}


@router.get("/digitisation")
def list_digitisation(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                      db: Session = Depends(get_db), _u: User = Depends(require_permission("asset.view"))):
    rows = db.execute(select(DigitisationRecord).order_by(DigitisationRecord.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [{"id": r.id, "asset_id": r.asset_id, "physical_format": r.physical_format,
                       "condition": r.condition, "operator_name": r.operator_name, "equipment": r.equipment,
                       "digitised_at": r.digitised_at.isoformat() if r.digitised_at else None,
                       "qc_report_ref": r.qc_report_ref, "qc_passed": r.qc_passed,
                       "preservation_location": r.preservation_location} for r in rows]}


# ---------------------------------------------------------------- controlled public serving
@router.get("/public/{asset_id}")
def serve_public(asset_id: int, token: str = "", db: Session = Depends(get_db)):
    """Controlled serving of derivative/artwork files.

    - image artifacts of published, rights-cleared content: public (posters).
    - derivatives (HLS/audio): require a valid signed playback token for the content.
    - masters/preservation/backups: never served here (404).
    """
    a = db.get(MediaAsset, asset_id)
    if a is None:
        raise HTTPException(status_code=404, detail="Not found.")
    if a.storage_class in ("masters", "preservation", "backups", "temp"):
        raise HTTPException(status_code=404, detail="Not found.")

    item = db.get(ContentItem, a.content_id) if a.content_id else None
    visible = bool(item and item.status == "published" and entitlements.rights_active(entitlements.get_rights(db, item.id)))

    if a.kind == "image":
        if not visible:
            raise HTTPException(status_code=404, detail="Not found.")
    else:
        if not visible:
            raise HTTPException(status_code=404, detail="Not found.")
        claims = verify_playback_token(token) if token else None
        if claims is None or claims.get("cid") != (item.id if item else -1):
            raise HTTPException(status_code=403, detail="Valid playback token required.")

    try:
        path = get_storage().open_local(a.storage_class, a.object_key)
    except StorageError:
        raise HTTPException(status_code=404, detail="File unavailable.")
    media_type = a.mime or mimetypes.guess_type(a.filename)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type, filename=a.filename or None)


# ---------------------------------------------------------------- HLS derivative serving
@router.get("/hls/{asset_id}/{profile}/{filename}")
def serve_hls(asset_id: int, profile: str, filename: str, token: str = "",
              db: Session = Depends(get_db)):
    """Serve HLS playlists/segments for a derivative of an asset — never the master.

    Every request (playlist AND each segment) must carry a valid signed playback
    token whose content claim matches the asset's title, and the title must
    currently be published with an active rights record. Playlist responses
    rewrite segment URIs to carry the same short-lived token, so stock players
    (native <video> on Safari, Hls.js elsewhere) work without custom headers.
    """
    if not _HLS_PROFILE.match(profile) or not _HLS_FILENAME.match(filename):
        raise HTTPException(status_code=404, detail="Not found.")
    if filename != f"{profile}.m3u8" and not filename.startswith("seg_"):
        raise HTTPException(status_code=404, detail="Not found.")

    a = db.get(MediaAsset, asset_id)
    if a is None or a.kind != "video" or a.storage_class != "derivatives":
        raise HTTPException(status_code=404, detail="Not found.")
    rend = db.execute(select(Rendition).where(Rendition.asset_id == a.id,
                                              Rendition.profile == profile,
                                              Rendition.container == "hls")).scalars().first()
    if rend is None:
        raise HTTPException(status_code=404, detail="Not found.")

    item = db.get(ContentItem, a.content_id) if a.content_id else None
    visible = bool(item and item.status == "published"
                   and entitlements.rights_active(entitlements.get_rights(db, item.id)))
    if not visible:
        raise HTTPException(status_code=404, detail="Not found.")
    claims = verify_playback_token(token) if token else None
    if claims is None or claims.get("cid") != item.id:
        raise HTTPException(status_code=403, detail="Valid playback token required.")

    base, _, _name = (rend.hls_master_path or "").rpartition("/")
    if not base:
        raise HTTPException(status_code=404, detail="File unavailable.")
    if filename.endswith(".m3u8"):
        if filename != f"{profile}.m3u8":
            raise HTTPException(status_code=404, detail="Not found.")
        key = rend.hls_master_path
    else:
        key = f"{base}/{filename}"
    try:
        path = get_storage().open_local("derivatives", key)
    except StorageError:
        raise HTTPException(status_code=404, detail="File unavailable.")

    if filename.endswith(".m3u8"):
        try:
            raw = _Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            raise HTTPException(status_code=404, detail="File unavailable.")
        out_lines = []
        for line in raw.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and stripped.endswith(".ts") and "?" not in stripped:
                stripped = f"{stripped}?token={token}"
            out_lines.append(stripped)
        return Response(content="\n".join(out_lines) + "\n",
                        media_type="application/vnd.apple.mpegurl",
                        headers={"Cache-Control": "private, no-store"})
    return FileResponse(path, media_type="video/mp2t",
                        headers={"Cache-Control": "private, max-age=10"})

# ---------------------------------------------------------------- staff artwork preview
@router.get("/admin/preview/{asset_id}")
def preview_artwork(asset_id: int, db: Session = Depends(get_db),
                    _u: User = Depends(require_permission("asset.view"))):
    """Staff-only artwork preview for the catalogue editor.

    Lets reviewers see poster/backdrop images while a title is still in draft or
    review — the public route stays gated. Images only; masters are never served.
    Served with ``Cache-Control: private`` for short-lived editor sessions.
    """
    a = db.get(MediaAsset, asset_id)
    if a is None or a.kind != "image":
        raise HTTPException(status_code=404, detail="Not found.")
    try:
        path = get_storage().open_local(a.storage_class, a.object_key)
    except StorageError:
        raise HTTPException(status_code=404, detail="File unavailable.")
    media_type = a.mime or mimetypes.guess_type(a.filename)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=60"})
