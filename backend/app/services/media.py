"""Media ingestion & processing service (ADR-009).

Responsibilities:
- Validate uploads (extension allowlist, size cap, filename sanitisation).
- Compute SHA-256 while streaming to storage (masters written once, never overwritten).
- Probe with ffprobe when available (graceful degradation otherwise).
- Durable, retryable transcode/HLS jobs with atomic claiming; jobs park in
  `blocked` with an explicit reason when FFmpeg is not installed rather than
  silently succeeding.
- Integrity verification records PreservationEvent history.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import MediaAsset, PreservationEvent, Rendition, TranscodeJob, utcnow
from .storage import StorageError, get_storage

# ---------------------------------------------------------------- validation
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".ts", ".m2ts", ".mxf", ".avi", ".webm"}
AUDIO_EXT = {".wav", ".mp3", ".aac", ".flac", ".m4a", ".ogg", ".wma", ".aiff"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".tiff"}
SUBTITLE_EXT = {".srt", ".vtt", ".ass"}

ALLOWED_EXT = VIDEO_EXT | AUDIO_EXT | IMAGE_EXT | SUBTITLE_EXT
EXT_KIND = ({e: "video" for e in VIDEO_EXT} | {e: "audio" for e in AUDIO_EXT}
            | {e: "image" for e in IMAGE_EXT} | {e: "subtitle" for e in SUBTITLE_EXT})

VALID_STORAGE_CLASSES = ("masters", "preservation", "derivatives", "artifacts", "temp", "backups")


class ValidationError(Exception):
    pass


def sanitize_filename(name: str) -> str:
    name = os.path.basename(name or "upload")
    name = re.sub(r"[^\w.\-() ]", "_", name, flags=re.UNICODE)
    return name[:200] or "upload"


def validate_upload(filename: str, size_bytes: int | None, content_type: str | None) -> tuple[str, str]:
    """Return (sanitised filename, kind). Raises ValidationError."""
    settings = get_settings()
    clean = sanitize_filename(filename)
    ext = Path(clean).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ValidationError(f"File type '{ext}' is not an accepted media format. "
                              f"Accepted: {', '.join(sorted(ALLOWED_EXT))}")
    if size_bytes is not None and size_bytes > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise ValidationError(f"File exceeds the {settings.MAX_UPLOAD_MB} MB upload limit.")
    return clean, EXT_KIND[ext]


def _tool(which: str, fallback: str) -> str:
    return which if shutil.which(which) else fallback


def ffmpeg_available() -> bool:
    return bool(shutil.which(get_settings().FFMPEG_PATH) or shutil.which("ffmpeg"))


def ffprobe_available() -> bool:
    return bool(shutil.which(get_settings().FFPROBE_PATH) or shutil.which("ffprobe"))


# ---------------------------------------------------------------- ingest
def ingest_upload(db: Session, *, filename: str, fileobj, content_type: str | None,
                  size_bytes: int | None, content_id: int | None, uploaded_by: int | None,
                  is_master: bool = True, storage_class: str | None = None) -> MediaAsset:
    """Validate, stream-store with SHA-256, register the asset, record preservation event.

    Masters are immutable: this function only ever creates new objects. There is
    deliberately no overwrite path.
    """
    clean, kind = validate_upload(filename, size_bytes, content_type)
    if storage_class is None:
        storage_class = "masters" if is_master else "derivatives"
    if storage_class not in VALID_STORAGE_CLASSES:
        raise ValidationError(f"Unknown storage class: {storage_class}")
    if kind == "image":
        storage_class = "artifacts"  # artwork never lives in the masters class

    ext = Path(clean).suffix.lower()
    key = f"{uuid.uuid4().hex}{ext}"

    storage = get_storage()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
    digest = hashlib.sha256()
    size = 0
    try:
        while True:
            chunk = fileobj.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
            tmp.write(chunk)
        tmp.close()
        if size == 0:
            raise ValidationError("Uploaded file is empty.")
        result = storage.put_file(storage_class, key, tmp.name)
    finally:
        os.unlink(tmp.name)

    asset = MediaAsset(
        content_id=content_id,
        kind=kind,
        storage_class=storage_class,
        bucket=result.get("bucket", "local"),
        object_key=result.get("object_key", key),
        filename=clean,
        size_bytes=size,
        sha256=digest.hexdigest(),
        mime=content_type or mimetypes.guess_type(clean)[0] or "application/octet-stream",
        is_master=is_master and storage_class in ("masters", "preservation"),
        uploaded_by=uploaded_by,
    )
    db.add(asset)
    db.flush()

    probe = probe_media(asset)
    if probe and "probe_error" not in probe.get("raw", {}):
        asset.probe_json = probe.get("raw", {})
        asset.duration_seconds = probe.get("duration_seconds")
        asset.width = probe.get("width")
        asset.height = probe.get("height")
        asset.codec_json = probe.get("codec", {})
    elif probe:
        asset.probe_json = probe.get("raw", {})

    db.add(PreservationEvent(
        asset_id=asset.id, event_type="ingest",
        detail={"sha256": asset.sha256, "size_bytes": size, "storage_class": storage_class,
                "immutable": asset.is_master},
        performed_by=uploaded_by,
    ))
    db.commit()
    db.refresh(asset)
    return asset


# ---------------------------------------------------------------- probing
def probe_media(asset: MediaAsset) -> dict | None:
    """ffprobe JSON extraction; returns None when ffprobe is unavailable."""
    if not ffprobe_available():
        return None
    settings = get_settings()
    storage = get_storage()
    local_path: str | None = None
    try:
        local_path = storage.open_local(asset.storage_class, asset.object_key)
        cmd = [_tool(settings.FFPROBE_PATH, "ffprobe"),
               "-v", "error", "-print_format", "json", "-show_format", "-show_streams", local_path]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)  # nosec B603 - argv list; ffprobe path from operator-controlled config
        if out.returncode != 0:
            return {"raw": {"probe_error": out.stderr[:500]}}
        data = json.loads(out.stdout)
        fmt = data.get("format", {})
        streams = data.get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
        return {
            "raw": data,
            "duration_seconds": float(fmt.get("duration") or 0) or None,
            "width": video.get("width") if video else None,
            "height": video.get("height") if video else None,
            "codec": {
                "video": video.get("codec_name") if video else None,
                "audio": audio.get("codec_name") if audio else None,
                "audio_channels": audio.get("channels") if audio else None,
                "audio_sample_rate": audio.get("sample_rate") if audio else None,
                "bit_rate": fmt.get("bit_rate"),
            },
        }
    except (StorageError, subprocess.SubprocessError, json.JSONDecodeError, OSError):
        return None
    finally:
        if local_path and local_path.startswith(tempfile.gettempdir()):
            try:
                os.unlink(local_path)
            except OSError:
                pass


# ---------------------------------------------------------------- jobs
# Rendition ladder derived from probed quality — archival SD sources are never
# upscaled and labelled HD (profiles are only used at or below source height).
LADDER = [
    ("hls_1080p", 1080, 5000),
    ("hls_720p", 720, 2500),
    ("hls_480p", 480, 1000),
    ("hls_360p", 360, 600),
]
AUDIO_LADDER = [("audio_128k", 128), ("audio_64k", 64)]


def default_profiles_for(asset: MediaAsset) -> list[tuple[str, int]]:
    """(profile, bitrate_kbps) pairs appropriate for this asset's probed quality."""
    if asset.kind == "audio":
        return list(AUDIO_LADDER)
    if asset.kind != "video":
        return []
    src_h = asset.height
    return [(p, br) for p, h, br in LADDER if src_h is None or h <= src_h]


def enqueue_jobs(db: Session, asset: MediaAsset, profiles: list[str] | None = None) -> list[TranscodeJob]:
    """Idempotent: (asset, profile) never has two live jobs."""
    jobs: list[TranscodeJob] = []
    allowed = dict(default_profiles_for(asset))
    for profile, bitrate in ((p, allowed.get(p, 0)) for p in (profiles or list(allowed))):
        if profile not in allowed:
            raise ValidationError(f"Profile '{profile}' not applicable to asset kind '{asset.kind}' "
                                  f"(source height {asset.height}m). No upscaling of archival sources.")
        exists = db.execute(select(TranscodeJob).where(
            TranscodeJob.asset_id == asset.id, TranscodeJob.profile == profile,
            TranscodeJob.status.in_(("queued", "running", "succeeded")))).scalars().first()
        if exists:
            continue
        job = TranscodeJob(asset_id=asset.id, profile=profile, status="queued", run_after=utcnow())
        db.add(job)
        jobs.append(job)
    db.commit()
    for j in jobs:
        db.refresh(j)
    return jobs


def claim_next_job(db: Session) -> TranscodeJob | None:
    """Atomically claim the next due job (safe for concurrent workers)."""
    now = utcnow()
    job = db.execute(
        select(TranscodeJob)
        .where(TranscodeJob.status == "queued", TranscodeJob.run_after <= now)
        .order_by(TranscodeJob.id)
        .limit(1)
    ).scalars().first()
    if job is None:
        return None
    res = db.execute(
        update(TranscodeJob)
        .where(TranscodeJob.id == job.id, TranscodeJob.status == "queued")
        .values(status="running", started_at=now)
    )
    db.commit()
    if res.rowcount != 1:
        return None  # another worker won the claim
    db.refresh(job)
    return job


def run_job(db: Session, job: TranscodeJob) -> TranscodeJob:
    """Execute one claimed job. FFmpeg absent => blocked (explicit, recoverable)."""
    job.attempts += 1
    asset = db.get(MediaAsset, job.asset_id)
    if asset is None:
        job.status, job.error, job.finished_at = "failed", "asset missing", utcnow()
        db.commit()
        return job

    if not ffmpeg_available():
        settings = get_settings()
        job.status = "blocked"
        job.error = (f"FFmpeg not available in this environment ({settings.FFMPEG_PATH}). "
                     "Job parked; it will process once the media worker provides FFmpeg.")
        db.commit()
        db.refresh(job)
        return job

    storage = get_storage()
    src_path: str | None = None
    out_dir = tempfile.mkdtemp(prefix="tbcmax_")
    settings = get_settings()
    try:
        src_path = storage.open_local(asset.storage_class, asset.object_key)
        if job.profile.startswith("hls_"):
            _run_hls(db, settings, src_path, out_dir, job.profile, asset, storage)
        elif job.profile.startswith("audio_"):
            _run_audio(settings, src_path, out_dir, job.profile)
            res = storage.put_file("derivatives", f"audio/{asset.asset_uid}/{job.profile}.mp3", os.path.join(out_dir, f"{job.profile}.mp3"))
            db.add(Rendition(asset_id=asset.id, profile=job.profile, container="mp3",
                             hls_master_path=res.get("object_key", f"derivatives/audio/{asset.asset_uid}/{job.profile}.mp3"),
                             bitrate_kbps=int(job.profile.rsplit('_', 1)[1].rstrip('k')),
                             width=None, height=None))
        else:
            raise ValueError(f"Unknown profile {job.profile}")
        job.status = "succeeded"
        job.error = ""
    except Exception as exc:  # noqa: BLE001 — a bad job must not crash the worker
        job.error = str(exc)[:1000]
        if job.attempts >= job.max_attempts:
            job.status = "failed"
            job.finished_at = utcnow()
        else:
            job.status = "queued"  # retry with exponential backoff
            job.run_after = utcnow() + dt.timedelta(minutes=2 ** job.attempts)
    else:
        job.finished_at = utcnow()
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)
        if src_path and src_path.startswith(tempfile.gettempdir()):
            try:
                os.unlink(src_path)
            except OSError:
                pass
    db.commit()
    db.refresh(job)
    return job


def _run_hls(db: Session, settings, src: str, out_dir: str, profile: str, asset: MediaAsset, storage) -> None:
    height = int(profile.rsplit("_", 1)[1].rstrip("p"))
    bitrate = next(br for p, _h, br in LADDER if p == profile)
    out = os.path.join(out_dir, f"{profile}.m3u8")
    cmd = [_tool(settings.FFMPEG_PATH, "ffmpeg"), "-y", "-i", src,
           "-vf", f"scale=-2:{height}",  # downscale only — never upscale
           "-c:v", "libx264", "-b:v", f"{bitrate}k", "-maxrate", f"{bitrate}k",
           "-c:a", "aac", "-b:a", "128k",
           "-hls_time", "6", "-hls_playlist_type", "vod",
           "-hls_segment_filename", os.path.join(out_dir, "seg_%04d.ts"), out]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)  # nosec B603 - argv list, no shell; inputs validated before enqueue
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-800:])
    key_base = f"hls/{asset.asset_uid}/{profile}"
    playlist_key = None
    for fname in sorted(os.listdir(out_dir)):
        res = storage.put_file("derivatives", f"{key_base}/{fname}", os.path.join(out_dir, fname))
        if fname == f"{profile}.m3u8":
            playlist_key = res.get("object_key", f"derivatives/{key_base}/{fname}")
    db.add(Rendition(asset_id=asset.id, profile=profile, container="hls",
                     hls_master_path=playlist_key or f"derivatives/{key_base}/{profile}.m3u8",
                     bitrate_kbps=bitrate, width=None, height=height))


def _run_audio(settings, src: str, out_dir: str, profile: str) -> None:
    bitrate = int(profile.rsplit("_", 1)[1].rstrip("k"))
    out = os.path.join(out_dir, f"{profile}.mp3")
    cmd = [_tool(settings.FFMPEG_PATH, "ffmpeg"), "-y", "-i", src,
           "-c:a", "libmp3lame", "-b:a", f"{bitrate}k", out]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)  # nosec B603 - argv list, no shell; inputs validated before enqueue
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-800:])


def process_due_jobs(db: Session, limit: int = 10) -> int:
    """Worker tick: claim and run up to `limit` due jobs. Returns count processed."""
    processed = 0
    for _ in range(limit):
        job = claim_next_job(db)
        if job is None:
            break
        try:
            run_job(db, job)
        except Exception as exc:  # noqa: BLE001 - a worker tick must not die on one bad job
            db.rollback()
            job = db.get(TranscodeJob, job.id)
            if job is not None:
                job.status, job.error, job.finished_at = "failed", str(exc)[:1000], utcnow()
                db.commit()
        processed += 1
    return processed


# ---------------------------------------------------------------- integrity
def verify_integrity(db: Session, asset: MediaAsset, performed_by: int | None) -> PreservationEvent:
    storage = get_storage()
    try:
        current = storage.checksum(asset.storage_class, asset.object_key)
    except (StorageError, OSError, FileNotFoundError) as exc:
        current = f"error:{exc}"
    ok = current == asset.sha256
    event = PreservationEvent(
        asset_id=asset.id,
        event_type="integrity_check",
        detail={"expected_sha256": asset.sha256, "computed": current, "match": ok},
        performed_by=performed_by,
    )
    if ok:
        asset.verified_at = utcnow()
    db.add(event)
    db.commit()
    db.refresh(event)
    return event
