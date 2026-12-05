"""DTO helpers — stable JSON shapes shared by routers and consumed by the SPAs."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (Channel, Collection, ContentContributor, ContentItem, Contributor,
                     Episode, Favourite, MediaAsset, Package, RightRecord, Season,
                     Subtitle, Subscription, User, UserRole, Role, utcnow)
from .services import entitlements


def _iso(value: dt.datetime | None) -> str | None:
    return value.isoformat() if value else None


def asset_url(asset_id: int | None) -> str | None:
    return f"/api/v1/media/public/{asset_id}" if asset_id else None


def content_brief(db: Session, item: ContentItem, *, user_id: int | None = None,
                  with_access: bool = False, favourited_ids: set[int] | None = None) -> dict:
    out = {
        "id": item.id,
        "slug": item.slug,
        "title": item.title,
        "title_sw": item.title_sw or None,
        "alternative_title": item.alternative_title or None,
        "category": item.category,
        "year": item.year,
        "duration_seconds": item.duration_seconds,
        "language_code": item.language_code,
        "genres": item.genres or [],
        "content_rating": item.content_rating,
        "access_type": item.access_type,
        "is_tbc_original": item.is_tbc_original,
        "is_featured": item.is_featured,
        "poster_url": asset_url(item.poster_asset_id),
        "backdrop_url": asset_url(item.backdrop_asset_id),
        "poster_asset_id": item.poster_asset_id,
        "backdrop_asset_id": item.backdrop_asset_id,
        "published_at": _iso(item.published_at),
    }
    if with_access:
        out["access"] = entitlements.evaluate_access(db, item, user_id)
    if favourited_ids is not None:
        out["is_favourited"] = item.id in favourited_ids
    return out


def content_detail(db: Session, item: ContentItem, *, user_id: int | None, lang: str = "sw") -> dict:
    rights = entitlements.get_rights(db, item.id)
    collection = db.get(Collection, item.collection_id) if item.collection_id else None
    contributors = db.execute(
        select(Contributor.name, ContentContributor.role_type, ContentContributor.credit)
        .join(ContentContributor, Contributor.id == ContentContributor.contributor_id)
        .where(ContentContributor.content_id == item.id)
    ).all()
    subtitles = db.execute(select(Subtitle).where(Subtitle.content_id == item.id)).scalars().all()
    seasons = db.execute(select(Season).where(Season.content_id == item.id).order_by(Season.season_number)).scalars().all()
    episodes = db.execute(select(Episode).where(Episode.content_id == item.id).order_by(Episode.season_number, Episode.episode_number)).scalars().all()

    title = item.title_sw if (lang == "sw" and item.title_sw) else item.title
    synopsis = item.synopsis_sw if (lang == "sw" and item.synopsis_sw) else item.synopsis

    # public-safe availability only; internal rights notes never leave the API
    availability = "available" if entitlements.rights_active(rights) and item.status == "published" else "unavailable"

    related = db.execute(
        select(ContentItem)
        .where(ContentItem.id != item.id,
               ContentItem.status == "published",
               ContentItem.category == item.category)
        .order_by(ContentItem.published_at.desc())
        .limit(8)
    ).scalars().all()

    return {
        **content_brief(db, item, user_id=user_id, with_access=True),
        "title_display": title,
        "synopsis": synopsis,
        "status": item.status if _is_staff_viewer(db, user_id) else "published",
        "collection": {"code": collection.code, "name": collection.name,
                       "historical_period": collection.historical_period} if collection else None,
        "contributors": [{"name": c.name, "role_type": c.role_type, "credit": c.credit}
                         for c in contributors],
        "subtitles": [{"language_code": s.language_code, "label": s.label, "kind": s.kind} for s in subtitles],
        "seasons": [{"season_number": s.season_number, "title": s.title,
                     "episodes": [{"episode_number": e.episode_number, "title": e.title,
                                   "synopsis": e.synopsis, "duration_seconds": e.duration_seconds}
                                  for e in episodes if e.season_number == s.season_number]}
                    for s in seasons],
        "rights": {"status_public": rights.status if rights else "unknown",
                   "territory": rights.territory if rights else None,
                   "licence_end": _iso(rights.licence_end) if rights else None,
                   "commercial_use": rights.commercial_use if rights else False},
        "availability": availability,
        "ppv_price_minor": item.ppv_price_minor if item.access_type == "ppv" else None,
        "related": [content_brief(db, r) for r in related],
    }


def _is_staff_viewer(db: Session, user_id: int | None) -> bool:
    if user_id is None:
        return False
    user = db.get(User, user_id)
    return bool(user and user.is_staff)


def user_dto(db: Session, user: User) -> dict:
    roles = db.execute(select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user.id)).scalars().all()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "is_staff": user.is_staff,
        "mfa_enabled": user.mfa_enabled,
        "roles": list(roles),
        "last_login_at": _iso(user.last_login_at),
        "created_at": _iso(user.created_at),
        "date_of_birth": user.date_of_birth.isoformat() if user.date_of_birth else None,
        "mobile": user.mobile or None,
        "pin_set": bool(user.profile_pin_hash),
    }


def package_dto(pkg: Package) -> dict:
    return {
        "id": pkg.id, "code": pkg.code, "name": pkg.name, "description": pkg.description,
        "price_minor": pkg.price_minor, "currency": pkg.currency,
        "billing_cycle": pkg.billing_cycle, "device_limit": pkg.device_limit,
        "entitlements": pkg.entitlements, "is_active": pkg.is_active,
    }


def channel_dto(db: Session, ch: Channel) -> dict:
    return {
        "id": ch.id, "name": ch.name, "slug": ch.slug, "kind": ch.kind,
        "logo_url": ch.logo_url or None, "description": ch.description,
        "is_active": ch.is_active,
        "stream_status": ch.stream_status if ch.is_active and ch.hls_url else "offline",
        "hls_url": ch.hls_url if (ch.is_active and ch.hls_url and ch.stream_status == "online") else None,
        "audio_bitrates": ch.audio_bitrates or [],
    }


def now_playing(db: Session, channel_id: int) -> dict | None:
    from .models import ScheduleEntry
    now = utcnow()
    entry = db.execute(
        select(ScheduleEntry)
        .where(ScheduleEntry.channel_id == channel_id, ScheduleEntry.start_at <= now, ScheduleEntry.end_at >= now)
        .order_by(ScheduleEntry.start_at.desc()).limit(1)
    ).scalars().first()
    if not entry:
        return None
    return {"title": entry.title, "description": entry.description,
            "start_at": _iso(entry.start_at), "end_at": _iso(entry.end_at)}


def subscription_dto(db: Session, sub: Subscription) -> dict:
    pkg = db.get(Package, sub.package_id)
    return {
        "id": sub.id, "package": package_dto(pkg) if pkg else None,
        "status": sub.status, "started_at": _iso(sub.started_at), "expires_at": _iso(sub.expires_at),
        "auto_renew": sub.auto_renew, "cancelled_at": _iso(sub.cancelled_at),
        "last_transaction_ref": sub.last_transaction_ref,
    }
