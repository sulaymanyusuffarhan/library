"""Operations: business dashboard (real recorded data only), audit logs,
live channel source management (Phase 5 groundwork)."""
from __future__ import annotations

import datetime as dt
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import client_ip, require_permission
from ..models import (Channel, ChannelHealthCheck, ContentItem, Package, PlaybackSession, Purchase,
                      ScheduleEntry, Subscription, Transaction, User, utcnow)
from ..serializers import channel_dto, user_dto

router = APIRouter(prefix="/admin", tags=["admin: operations"])


# ---------------------------------------------------------------- dashboard
@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), _u: User = Depends(require_permission("analytics.view"))):
    """KPIs computed exclusively from real recorded rows. On a fresh system these
    are zero — the platform never ships sample numbers (spec Part C.3)."""
    now = utcnow()

    total_users = db.execute(select(func.count(User.id))).scalar_one()
    active_subs = db.execute(select(Subscription).where(Subscription.status == "active", Subscription.expires_at > now)).scalars().all()
    subscriber_ids = {s.user_id for s in active_subs if s.user_id}
    org_subs = [s for s in active_subs if s.org_id]
    active_subscribers = len(subscriber_ids)
    free_users = max(0, total_users - active_subscribers)

    mrr_minor = 0
    for s in active_subs:
        pkg = db.get(Package, s.package_id)
        if pkg is None:
            continue
        mrr_minor += pkg.price_minor // 12 if pkg.billing_cycle == "annual" else pkg.price_minor

    succeeded = db.execute(select(Transaction).where(Transaction.status == "succeeded")).scalars().all()
    total_revenue = sum(t.amount_minor for t in succeeded)
    by_kind = {}
    for t in succeeded:
        by_kind[t.kind] = by_kind.get(t.kind, 0) + t.amount_minor

    failed_payments = db.execute(select(func.count(Transaction.id)).where(Transaction.status == "failed")).scalar_one()
    succeeded_payments = len(succeeded)
    payment_success_rate = round(succeeded_payments / (succeeded_payments + failed_payments) * 100, 1) if (succeeded_payments + failed_payments) else None

    conversion = round(active_subscribers / total_users * 100, 1) if total_users else None

    top_rows = db.execute(select(ContentItem.title, func.count(PlaybackSession.id).label("plays"))
                          .join(PlaybackSession, PlaybackSession.content_id == ContentItem.id)
                          .group_by(ContentItem.title).order_by(func.count(PlaybackSession.id).desc()).limit(5)).all()
    radio_rows = db.execute(select(Channel.name, func.count(PlaybackSession.id).label("plays"))
                            .join(PlaybackSession, PlaybackSession.channel_id == Channel.id)
                            .where(Channel.kind == "radio")
                            .group_by(Channel.name).order_by(func.count(PlaybackSession.id).desc()).limit(5)).all()

    sessions = db.execute(select(PlaybackSession)).scalars().all()
    durations = [(s.ended_at - s.started_at).total_seconds() for s in sessions if s.ended_at]
    avg_watch_seconds = round(sum(durations) / len(durations), 1) if durations else None
    total_sessions = len(sessions)
    total_watch_hours = round(sum(durations) / 3600, 2) if durations else 0.0
    stream_failures = sum(1 for s in sessions if s.errors > 0)

    geo_rows = db.execute(select(PlaybackSession.country, func.count(PlaybackSession.id))
                          .where(PlaybackSession.country != "")
                          .group_by(PlaybackSession.country).order_by(func.count(PlaybackSession.id).desc()).limit(10)).all()

    from ..models import Campaign
    active_campaigns = db.execute(select(func.count(Campaign.id)).where(Campaign.status == "active")).scalar_one()

    return {
        "generated_at": now.isoformat(),
        "users": {"total": total_users, "active_subscribers": active_subscribers, "free_users": free_users,
                  "institutional_subscriptions": len(org_subs)},
        "revenue_minor": {
            "total": total_revenue,
            "subscriptions": by_kind.get("subscription", 0),
            "ppv": by_kind.get("ppv", 0),
            "advertising": by_kind.get("advertising", 0),
            "licensing": by_kind.get("licensing", 0),
            "institutional": by_kind.get("institutional", 0),
            "mrr": mrr_minor,
            "currency": "TZS",
        },
        "conversion_rate_pct": conversion,
        "payments": {"succeeded": succeeded_payments, "failed": failed_payments, "success_rate_pct": payment_success_rate},
        "consumption": {"playback_sessions": total_sessions, "avg_watch_seconds": avg_watch_seconds,
                        "total_watch_hours": total_watch_hours, "stream_failures": stream_failures},
        "top_programmes": [{"title": t, "plays": p} for t, p in top_rows],
        "top_radio_stations": [{"name": n, "plays": p} for n, p in radio_rows],
        "geo_distribution": [{"country": c, "sessions": n} for c, n in geo_rows],
        "ads": {"active_campaigns": active_campaigns},
    }


# ---------------------------------------------------------------- audit logs
@router.get("/audit-logs")
def audit_logs(user_id: int | None = None, action: str = "", entity_type: str = "",
               page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
               db: Session = Depends(get_db), _u: User = Depends(require_permission("audit.view"))):
    from ..models import AuditLog
    stmt = select(AuditLog)
    if user_id:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action}%"))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [{"id": a.id, "user_id": a.user_id, "action": a.action, "entity_type": a.entity_type,
                       "entity_id": a.entity_id, "detail": a.detail, "ip_address": a.ip_address,
                       "created_at": a.created_at.isoformat()} for a in rows],
            "page": page, "page_size": page_size, "total": total, "pages": (total + page_size - 1) // page_size}


# ---------------------------------------------------------------- channels & EPG
class ChannelIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=2, max_length=60, pattern=r"^[a-z0-9][a-z0-9\-]*$")
    kind: str = Field(pattern=r"^(tv|radio)$")
    logo_url: str = ""
    description: str = ""
    is_active: bool = True
    hls_url: str = Field(default="", max_length=500)
    audio_bitrates: list[int] = Field(default_factory=list)


class ChannelPatch(BaseModel):
    name: str | None = None
    logo_url: str | None = None
    description: str | None = None
    is_active: bool | None = None
    hls_url: str | None = Field(default=None, max_length=500)
    audio_bitrates: list[int] | None = None


class ScheduleIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    start_at: dt.datetime
    end_at: dt.datetime


class SchedulePatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    start_at: dt.datetime | None = None
    end_at: dt.datetime | None = None


def _active_live_sessions(db: Session, now: dt.datetime | None = None) -> list[PlaybackSession]:
    now = now or utcnow()
    cutoff = now - dt.timedelta(seconds=90)
    return db.execute(
        select(PlaybackSession).where(
            PlaybackSession.channel_id.isnot(None),
            PlaybackSession.ended_at.is_(None),
            ((PlaybackSession.last_heartbeat_at.isnot(None) & (PlaybackSession.last_heartbeat_at >= cutoff)) |
             ((PlaybackSession.last_heartbeat_at.is_(None)) & (PlaybackSession.started_at >= cutoff))),
        )
    ).scalars().all()


def _probe_feed(url: str) -> tuple[str, str, float | None, int | None]:
    """Probe an authorised feed. Returns (status, reason, latency_ms, http_status)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return "error", "Feed URL must be absolute http(s) with a host.", None, None
    if parsed.username or parsed.password:
        return "error", "Feed URL must not embed credentials.", None, None
    started = time.perf_counter()
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "TBC-MAX-FeedMonitor/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:  # nosec B310 - scheme/host validated above; staff-only feed check
            latency = (time.perf_counter() - started) * 1000
            if resp.status < 400:
                return "online", f"HTTP {resp.status}", latency, resp.status
            return "error", f"HTTP {resp.status}", latency, resp.status
    except urllib.error.HTTPError as exc:
        latency = (time.perf_counter() - started) * 1000
        return "error", f"HTTP {exc.code}", latency, exc.code
    except Exception as exc:  # noqa: BLE001 - monitoring must record the actual failure, never crash the check
        latency = (time.perf_counter() - started) * 1000
        return "error", str(exc)[:260], latency, None


@router.get("/channels/health")
def channel_health(db: Session = Depends(get_db), _u: User = Depends(require_permission("channel.manage"))):
    now = utcnow()
    rows = db.execute(select(Channel).where(Channel.is_active.is_(True)).order_by(Channel.kind, Channel.name)).scalars().all()
    entries = []
    total_active = 0
    for ch in rows:
        recent = db.execute(select(ChannelHealthCheck).where(ChannelHealthCheck.channel_id == ch.id)
                            .order_by(ChannelHealthCheck.checked_at.desc()).limit(20)).scalars().all()
        active = [s for s in _active_live_sessions(db, now) if s.channel_id == ch.id]
        total_active += len(active)
        healthy = sum(1 for c in recent if c.status == "online")
        entries.append({
            "channel_id": ch.id, "name": ch.name, "slug": ch.slug, "kind": ch.kind,
            "stream_status": ch.stream_status, "last_checked_at": ch.last_checked_at.isoformat() if ch.last_checked_at else None,
            "active_viewers": len(active),
            "feed_url_configured": bool(ch.hls_url),
            "recent_checks": [{"status": c.status, "reason": c.reason, "latency_ms": c.latency_ms,
                                "http_status": c.http_status, "checked_at": c.checked_at.isoformat()} for c in recent],
            "availability_last_20": round((healthy / len(recent)) * 100, 1) if recent else None,
        })
    return {"generated_at": now.isoformat(), "active_live_sessions": total_active, "items": entries}


@router.get("/channels/{channel_id}/schedule")
def list_schedule(channel_id: int, db: Session = Depends(get_db), _u: User = Depends(require_permission("channel.manage"))):
    if db.get(Channel, channel_id) is None:
        raise HTTPException(status_code=404, detail="Channel not found.")
    rows = db.execute(select(ScheduleEntry).where(ScheduleEntry.channel_id == channel_id)
                      .order_by(ScheduleEntry.start_at.desc()).limit(50)).scalars().all()
    return {"items": [{"id": e.id, "title": e.title, "description": e.description,
                       "start_at": e.start_at.isoformat(), "end_at": e.end_at.isoformat()} for e in rows]}


@router.patch("/channels/{channel_id}/schedule/{entry_id}")
def update_schedule(channel_id: int, entry_id: int, body: SchedulePatch, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(require_permission("channel.manage"))):
    entry = db.get(ScheduleEntry, entry_id)
    if entry is None or entry.channel_id != channel_id:
        raise HTTPException(status_code=404, detail="Schedule entry not found.")
    values = body.model_dump(exclude_unset=True)
    new_start = values.get("start_at", entry.start_at)
    new_end = values.get("end_at", entry.end_at)
    if new_end <= new_start:
        raise HTTPException(status_code=422, detail="end_at must be after start_at.")
    overlap = db.execute(select(ScheduleEntry).where(
        ScheduleEntry.channel_id == channel_id, ScheduleEntry.id != entry.id,
        ScheduleEntry.start_at < new_end, ScheduleEntry.end_at > new_start)).scalars().first()
    if overlap:
        raise HTTPException(status_code=409, detail=f"Schedule overlaps '{overlap.title}'.")
    for key, value in values.items():
        setattr(entry, key, value)
    db.commit()
    audit(db, user_id=user.id, action="channel.schedule_update", entity_type="channel", entity_id=channel_id,
          detail={"entry_id": entry.id, "fields": sorted(values)}, ip_address=client_ip(request))
    db.commit()
    return {"id": entry.id, "title": entry.title, "start_at": entry.start_at.isoformat(), "end_at": entry.end_at.isoformat()}


@router.delete("/channels/{channel_id}/schedule/{entry_id}", status_code=204)
def delete_schedule(channel_id: int, entry_id: int, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(require_permission("channel.manage"))):
    entry = db.get(ScheduleEntry, entry_id)
    if entry is None or entry.channel_id != channel_id:
        raise HTTPException(status_code=404, detail="Schedule entry not found.")
    db.delete(entry)
    audit(db, user_id=user.id, action="channel.schedule_delete", entity_type="channel", entity_id=channel_id,
          detail={"entry_id": entry_id, "title": entry.title}, ip_address=client_ip(request))
    db.commit()


@router.get("/channels")
def list_channels(db: Session = Depends(get_db), _u: User = Depends(require_permission("channel.manage"))):
    rows = db.execute(select(Channel).order_by(Channel.kind, Channel.name)).scalars().all()
    return {"items": [channel_dto(db, c) | {"hls_url_configured": bool(c.hls_url), "last_checked_at": c.last_checked_at.isoformat() if c.last_checked_at else None} for c in rows]}


@router.post("/channels", status_code=201)
def create_channel(body: ChannelIn, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(require_permission("channel.manage"))):
    if db.execute(select(Channel).where(Channel.slug == body.slug)).scalars().first():
        raise HTTPException(status_code=409, detail="Channel slug already exists.")
    ch = Channel(**body.model_dump())
    # spec Part E: a channel is never assumed live — it goes online only after a
    # successful feed check with an authorised URL configured.
    ch.stream_status = "offline"
    db.add(ch)
    db.commit()
    db.refresh(ch)
    audit(db, user_id=user.id, action="channel.create", entity_type="channel", entity_id=ch.id,
          detail={"slug": ch.slug, "kind": ch.kind}, ip_address=client_ip(request))
    db.commit()
    return channel_dto(db, ch)


@router.patch("/channels/{channel_id}")
def update_channel(channel_id: int, body: ChannelPatch, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(require_permission("channel.manage"))):
    ch = db.get(Channel, channel_id)
    if ch is None:
        raise HTTPException(status_code=404, detail="Channel not found.")
    data = body.model_dump(exclude_unset=True)
    feed_changed = "hls_url" in data
    for k, v in data.items():
        setattr(ch, k, v)
    if feed_changed:
        ch.stream_status = "offline"  # require an explicit feed check before going live
    db.commit()
    audit(db, user_id=user.id, action="channel.update", entity_type="channel", entity_id=ch.id,
          detail={k: str(v)[:120] for k, v in data.items()}, ip_address=client_ip(request))
    db.commit()
    return channel_dto(db, ch)


@router.post("/channels/{channel_id}/check-feed")
def check_feed(channel_id: int, request: Request, db: Session = Depends(get_db),
               user: User = Depends(require_permission("channel.manage"))):
    """Health-check the configured feed. Online is only set after a real check —
    never assumed (spec Part E). Every outcome is persisted for monitoring."""
    ch = db.get(Channel, channel_id)
    if ch is None:
        raise HTTPException(status_code=404, detail="Channel not found.")
    ch.last_checked_at = utcnow()
    http_status = None
    latency_ms = None
    if not ch.hls_url or not ch.is_active:
        ch.stream_status = "offline"
        result = {"stream_status": "offline", "reason": "No authorised feed configured or channel inactive."}
    else:
        ch.stream_status, reason, latency_ms, http_status = _probe_feed(ch.hls_url)
        result = {"stream_status": ch.stream_status, "reason": reason}
    db.add(ChannelHealthCheck(channel_id=ch.id, status=ch.stream_status, reason=result["reason"][:300],
                              latency_ms=latency_ms, http_status=http_status, checked_by=user.id))
    result.update({"latency_ms": latency_ms, "http_status": http_status})
    db.commit()
    audit(db, user_id=user.id, action="channel.check_feed", entity_type="channel", entity_id=ch.id,
          detail=result, ip_address=client_ip(request))
    db.commit()
    return result


@router.post("/channels/{channel_id}/schedule", status_code=201)
def add_schedule(channel_id: int, body: ScheduleIn, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(require_permission("channel.manage"))):
    if db.get(Channel, channel_id) is None:
        raise HTTPException(status_code=404, detail="Channel not found.")
    if body.end_at <= body.start_at:
        raise HTTPException(status_code=422, detail="end_at must be after start_at.")
    overlap = db.execute(select(ScheduleEntry).where(
        ScheduleEntry.channel_id == channel_id,
        ScheduleEntry.start_at < body.end_at,
        ScheduleEntry.end_at > body.start_at)).scalars().first()
    if overlap:
        raise HTTPException(status_code=409, detail=f"Schedule overlaps '{overlap.title}'.")
    entry = ScheduleEntry(channel_id=channel_id, title=body.title, description=body.description,
                          start_at=body.start_at, end_at=body.end_at)
    db.add(entry)
    db.commit()
    audit(db, user_id=user.id, action="channel.schedule_add", entity_type="channel", entity_id=channel_id,
          detail={"title": entry.title}, ip_address=client_ip(request))
    db.commit()
    return {"id": entry.id, "title": entry.title}
