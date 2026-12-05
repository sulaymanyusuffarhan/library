"""Operations: business dashboard (real recorded data only), audit logs,
live channel source management (Phase 5 groundwork)."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import client_ip, require_permission
from ..models import (Channel, ContentItem, Package, PlaybackSession, Purchase, ScheduleEntry,
                      Subscription, Transaction, User, utcnow)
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
    never assumed (spec Part E)."""
    import urllib.request
    ch = db.get(Channel, channel_id)
    if ch is None:
        raise HTTPException(status_code=404, detail="Channel not found.")
    ch.last_checked_at = utcnow()
    if not ch.hls_url or not ch.is_active:
        ch.stream_status = "offline"
        result = {"stream_status": "offline", "reason": "No authorised feed configured or channel inactive."}
    else:
        try:
            req = urllib.request.Request(ch.hls_url, method="HEAD")
            with urllib.request.urlopen(req, timeout=8) as resp:
                ok = resp.status < 400
            ch.stream_status = "online" if ok else "error"
            result = {"stream_status": ch.stream_status, "reason": f"HTTP {resp.status}"}
        except Exception as exc:  # noqa: BLE001
            ch.stream_status = "error"
            result = {"stream_status": "error", "reason": str(exc)[:200]}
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
    entry = ScheduleEntry(channel_id=channel_id, title=body.title, description=body.description,
                          start_at=body.start_at, end_at=body.end_at)
    db.add(entry)
    db.commit()
    audit(db, user_id=user.id, action="channel.schedule_add", entity_type="channel", entity_id=channel_id,
          detail={"title": entry.title}, ip_address=client_ip(request))
    db.commit()
    return {"id": entry.id, "title": entry.title}
