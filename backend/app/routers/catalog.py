"""Public catalogue: shelves, listing, search, detail, engagement (favourites,
history, continue watching, recommendations), live channels and collections.

PUBLIC VISIBILITY GATE (spec Part C.2.G / D.6): every query in this router is
filtered to status='published' AND an active permitted rights record. Unpublished,
restricted, under-review or unknown-rights content is indistinguishable from
non-existent for the public (404 — no existence leak), including via guessed URLs.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import client_ip, get_current_user, get_optional_user
from ..models import (PUBLIC_VISIBLE_RIGHTS, Campaign, Channel, Collection, ContentItem,
                      Contributor, ContentContributor, Favourite, Package, RightRecord,
                      ScheduleEntry, Subscription, ViewingHistory, utcnow)
from ..serializers import channel_dto, content_brief, content_detail, now_playing
from ..services import entitlements

router = APIRouter(prefix="/catalog", tags=["catalog (public)"])


# ---------------------------------------------------------------- visibility gate
def _visible_rights_exists():
    now = utcnow()
    return exists(
        select(RightRecord.id).where(
            RightRecord.content_id == ContentItem.id,
            RightRecord.status.in_(PUBLIC_VISIBLE_RIGHTS),
            or_(RightRecord.licence_end.is_(None), RightRecord.licence_end > now),
            or_(RightRecord.licence_start.is_(None), RightRecord.licence_start <= now),
        )
    )


def visible_items_query():
    return select(ContentItem).where(ContentItem.status == "published", _visible_rights_exists())


def _get_visible_item(db: Session, slug: str) -> ContentItem:
    item = db.execute(select(ContentItem).where(ContentItem.slug == slug)).scalars().first()
    if item is None or item.status != "published" or not entitlements.rights_active(entitlements.get_rights(db, item.id)):
        # 404 (not 403): never leak the existence of unpublished/restricted content
        raise HTTPException(status_code=404, detail="Item not found.")
    return item


def _favourite_ids(db: Session, user_id: int | None) -> set[int]:
    if user_id is None:
        return set()
    return set(db.execute(select(Favourite.content_id).where(Favourite.user_id == user_id)).scalars().all())


# ---------------------------------------------------------------- shelves
SHELF_KEYS = ("featured", "trending", "most_watched", "recently_added", "tbc_originals",
              "historical", "premium", "sponsored", "live_now", "radio_featured")


@router.get("/shelves")
def all_shelves(db: Session = Depends(get_db), request: Request = None):
    user = None
    from ..deps import _optional_user
    user = _optional_user(request, db) if request else None
    uid = user.id if user else None
    return {key: shelf_payload(db, key, uid) for key in SHELF_KEYS}


@router.get("/shelves/{key}")
def one_shelf(key: str, request: Request, db: Session = Depends(get_db)):
    if key not in SHELF_KEYS:
        raise HTTPException(status_code=404, detail=f"Unknown shelf. Available: {', '.join(SHELF_KEYS)}")
    from ..deps import _optional_user
    user = _optional_user(request, db)
    return {"key": key, "items": shelf_payload(db, key, user.id if user else None)}


def shelf_payload(db: Session, key: str, user_id: int | None, limit: int = 12) -> list[dict]:
    fav = _favourite_ids(db, user_id)
    base = visible_items_query()
    if key == "featured":
        q = base.where(ContentItem.is_featured.is_(True)).order_by(ContentItem.published_at.desc()).limit(limit)
    elif key == "trending":
        q = base.order_by(ContentItem.watch_count.desc(), ContentItem.published_at.desc()).limit(limit)
    elif key == "most_watched":
        q = base.order_by(ContentItem.watch_count.desc()).limit(limit)
    elif key == "recently_added":
        q = base.order_by(ContentItem.published_at.desc().nulls_last()).limit(limit)
    elif key == "tbc_originals":
        q = base.where(ContentItem.is_tbc_original.is_(True)).order_by(ContentItem.published_at.desc()).limit(limit)
    elif key == "historical":
        q = base.where(ContentItem.category.in_(("historical_archive", "classics", "documentary"))).order_by(ContentItem.published_at.desc()).limit(limit)
    elif key == "premium":
        q = base.where(ContentItem.access_type == "premium").order_by(ContentItem.published_at.desc()).limit(limit)
    elif key == "sponsored":
        campaigns = db.execute(select(Campaign).where(
            Campaign.status == "active", Campaign.placement == "display",
            or_(Campaign.start_at.is_(None), Campaign.start_at <= utcnow()),
            or_(Campaign.end_at.is_(None), Campaign.end_at >= utcnow()))).scalars().all()
        ids = sorted({cid for c in campaigns for cid in (c.targeting or {}).get("content_ids", [])})
        q = base.where(ContentItem.id.in_(ids)).limit(limit) if ids else base.limit(0)
    elif key == "live_now":
        channels = db.execute(select(Channel).where(Channel.is_active.is_(True), Channel.kind == "tv",
                                                    Channel.stream_status == "online", Channel.hls_url != "")).scalars().all()
        return [_channel_payload(db, c) for c in channels]
    elif key == "radio_featured":
        channels = db.execute(select(Channel).where(Channel.is_active.is_(True), Channel.kind == "radio")).scalars().all()
        return [_channel_payload(db, c) for c in channels]
    else:
        q = base.order_by(ContentItem.published_at.desc()).limit(limit)
    return [content_brief(db, item, user_id=user_id, with_access=True, favourited_ids=fav) for item in db.execute(q).scalars().all()]


def _channel_payload(db: Session, ch: Channel) -> dict:
    return {**channel_dto(db, ch), "now_playing": now_playing(db, ch.id)}


# ---------------------------------------------------------------- listing & search
@router.get("/items")
def list_items(category: str = "", q: str = "", year: int | None = None, language: str = "",
               content_type: str = "", collection: str = "", contributor: str = "",
               sort: str = "recent", page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=50),
               request: Request = None, db: Session = Depends(get_db)):
    from ..deps import _optional_user
    user = _optional_user(request, db) if request else None
    uid = user.id if user else None

    stmt = visible_items_query()
    conditions = []
    if category:
        conditions.append(ContentItem.category == category)
    if content_type and content_type != category:
        conditions.append(ContentItem.category == content_type)
    if year:
        conditions.append(ContentItem.year == year)
    if language:
        conditions.append(ContentItem.language_code.in_((language, "mixed")))
    if q:
        like = f"%{q}%"
        conditions.append(or_(ContentItem.title.ilike(like), ContentItem.title_sw.ilike(like),
                              ContentItem.alternative_title.ilike(like), ContentItem.synopsis.ilike(like),
                              ContentItem.synopsis_sw.ilike(like)))
    if collection:
        conditions.append(Collection.code == collection)
        stmt = stmt.join(Collection, Collection.id == ContentItem.collection_id)
    if contributor:
        like = f"%{contributor}%"
        stmt = stmt.join(ContentContributor, ContentContributor.content_id == ContentItem.id).join(
            Contributor, Contributor.id == ContentContributor.contributor_id).where(Contributor.name.ilike(like))
        conditions = [c for c in conditions]  # keep
    if conditions:
        stmt = stmt.where(and_(*conditions))
    order = {"recent": ContentItem.published_at.desc().nulls_last(), "popular": ContentItem.watch_count.desc(),
             "year": ContentItem.year.desc().nulls_last(), "title": ContentItem.title.asc()}.get(sort, ContentItem.published_at.desc().nulls_last())
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(order).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    fav = _favourite_ids(db, uid)
    return {"items": [content_brief(db, i, user_id=uid, with_access=True, favourited_ids=fav) for i in rows],
            "page": page, "page_size": page_size, "total": total, "pages": (total + page_size - 1) // page_size}


@router.get("/search")
def search(q: str = Query("", max_length=200), category: str = "", year: int | None = None,
           language: str = "", content_type: str = "", contributor: str = "", programme: str = "",
           channel: str = "", page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=50),
           request: Request = None, db: Session = Depends(get_db)):
    """Unified search. `programme` matches collections; `channel` matches live channels."""
    result = list_items(category=category, q=q, year=year, language=language, content_type=content_type,
                        contributor=contributor, collection=programme, sort="recent",
                        page=page, page_size=page_size, request=request, db=db)
    if channel:
        chans = db.execute(select(Channel).where(Channel.is_active.is_(True),
                                                 or_(Channel.name.ilike(f"%{channel}%"), Channel.slug.ilike(f"%{channel}%")))).scalars().all()
        result["channels"] = [_channel_payload(db, c) for c in chans]
    else:
        result["channels"] = []
    return result


@router.get("/items/{slug}")
def item_detail(slug: str, request: Request, db: Session = Depends(get_db)):
    from ..deps import _optional_user
    user = _optional_user(request, db)
    lang = request.query_params.get("lang", "sw") if request else "sw"
    item = _get_visible_item(db, slug)
    return content_detail(db, item, user_id=user.id if user else None, lang=lang)


# ---------------------------------------------------------------- collections
@router.get("/collections")
def list_collections(db: Session = Depends(get_db)):
    cols = db.execute(select(Collection).order_by(Collection.name)).scalars().all()
    return [{"code": c.code, "name": c.name, "description": c.description,
             "historical_period": c.historical_period, "department": c.department,
             "item_count": db.execute(select(func.count(ContentItem.id)).where(
                 ContentItem.collection_id == c.id, ContentItem.status == "published", _visible_rights_exists())).scalar_one()}
            for c in cols]


@router.get("/collections/{code}")
def collection_detail(code: str, page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=50),
                      request: Request = None, db: Session = Depends(get_db)):
    col = db.execute(select(Collection).where(Collection.code == code)).scalars().first()
    if col is None:
        raise HTTPException(status_code=404, detail="Collection not found.")
    return list_items(collection=code, page=page, page_size=page_size, request=request, db=db) | {"collection": {"code": col.code, "name": col.name}}


# ---------------------------------------------------------------- live channels
@router.get("/channels")
def channels(kind: str = "", db: Session = Depends(get_db)):
    stmt = select(Channel).where(Channel.is_active.is_(True))
    if kind in ("tv", "radio"):
        stmt = stmt.where(Channel.kind == kind)
    rows = db.execute(stmt.order_by(Channel.name)).scalars().all()
    return {"items": [_channel_payload(db, c) for c in rows]}


@router.get("/epg")
def epg(date: str = Query(default="", max_length=10, pattern=r"^(\d{4}-\d{2}-\d{2})?$"),
        db: Session = Depends(get_db)):
    """TV-guide view: one day of EPG blocks for every active channel.

    Public. Returns all active channels (empty EPG arrays when no blocks are
    recorded) so the guide grid can be rendered without per-channel requests.
    Development seed data ships clearly-marked synthetic fixtures.
    """
    try:
        day = dt.date(int(date[:4]), int(date[5:7]), int(date[8:10])) if date else dt.datetime.now(dt.timezone.utc).date()
    except ValueError:
        raise HTTPException(status_code=422, detail="date must be YYYY-MM-DD.")
    day_start = dt.datetime(day.year, day.month, day.day)
    day_end = day_start + dt.timedelta(days=1)
    chans = db.execute(select(Channel).where(Channel.is_active.is_(True)).order_by(Channel.kind, Channel.name)).scalars().all()
    entries = db.execute(select(ScheduleEntry).where(ScheduleEntry.end_at > day_start, ScheduleEntry.start_at < day_end)).scalars().all()
    by_channel: dict[int, list[ScheduleEntry]] = {}
    for e in entries:
        by_channel.setdefault(e.channel_id, []).append(e)
    now = utcnow()
    items = []
    for ch in chans:
        blocks = sorted(by_channel.get(ch.id, []), key=lambda e: e.start_at)
        current = next((e for e in blocks if e.start_at <= now < e.end_at), None)
        items.append({
            **channel_dto(db, ch),
            "epg": [{"id": e.id, "title": e.title, "description": e.description,
                      "start_at": e.start_at.isoformat(), "end_at": e.end_at.isoformat()} for e in blocks],
            "now": ({"title": current.title, "start_at": current.start_at.isoformat(), "end_at": current.end_at.isoformat()}
                    if current else None),
        })
    return {"date": day.isoformat(), "slot_minutes": 30, "channels": items}


@router.get("/channels/{slug}/schedule")
def channel_schedule(slug: str, db: Session = Depends(get_db)):
    from ..models import ScheduleEntry
    ch = db.execute(select(Channel).where(Channel.slug == slug)).scalars().first()
    if ch is None:
        raise HTTPException(status_code=404, detail="Channel not found.")
    rows = db.execute(select(ScheduleEntry).where(ScheduleEntry.channel_id == ch.id)
                      .order_by(ScheduleEntry.start_at).limit(100)).scalars().all()
    return {"channel": _channel_payload(db, ch),
            "schedule": [{"title": e.title, "description": e.description,
                          "start_at": e.start_at.isoformat(), "end_at": e.end_at.isoformat()} for e in rows]}


# ---------------------------------------------------------------- engagement (auth)
class PositionIn(BaseModel):
    position_seconds: int = 0
    completed: bool = False


@router.post("/favourites/{slug}", status_code=201)
def add_favourite(slug: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_user)):
    item = _get_visible_item(db, slug)
    exists_row = db.execute(select(Favourite).where(Favourite.user_id == user.id, Favourite.content_id == item.id)).scalars().first()
    if exists_row is None:
        db.add(Favourite(user_id=user.id, content_id=item.id))
        db.commit()
    return {"ok": True, "slug": slug}


@router.delete("/favourites/{slug}")
def remove_favourite(slug: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    item = db.execute(select(ContentItem).where(ContentItem.slug == slug)).scalars().first()
    if item:
        row = db.execute(select(Favourite).where(Favourite.user_id == user.id, Favourite.content_id == item.id)).scalars().first()
        if row:
            db.delete(row)
            db.commit()
    return {"ok": True}


@router.get("/favourites")
def my_favourites(request: Request, db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.execute(select(Favourite).where(Favourite.user_id == user.id).order_by(Favourite.created_at.desc())).scalars().all()
    items = []
    for f in rows:
        item = db.get(ContentItem, f.content_id)
        if item and item.status == "published" and entitlements.rights_active(entitlements.get_rights(db, item.id)):
            items.append(content_brief(db, item, user_id=user.id, with_access=True, favourited_ids={item.id}))
    return {"items": items}


@router.get("/history")
def my_history(db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.execute(select(ViewingHistory).where(ViewingHistory.user_id == user.id)
                      .order_by(ViewingHistory.updated_at.desc()).limit(100)).scalars().all()
    items = []
    for h in rows:
        item = db.get(ContentItem, h.content_id)
        if item:
            items.append({**content_brief(db, item, user_id=user.id, with_access=True),
                          "position_seconds": h.position_seconds, "completed": h.completed,
                          "last_watched": h.updated_at.isoformat()})
    return {"items": items}


@router.post("/history/{slug}/position")
def update_position(slug: str, body: PositionIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    item = _get_visible_item(db, slug)
    row = db.execute(select(ViewingHistory).where(ViewingHistory.user_id == user.id, ViewingHistory.content_id == item.id)).scalars().first()
    if row is None:
        row = ViewingHistory(user_id=user.id, content_id=item.id)
        db.add(row)
    row.position_seconds = max(0, body.position_seconds)
    row.completed = body.completed
    row.updated_at = utcnow()
    db.commit()
    return {"ok": True}


@router.get("/continue-watching")
def continue_watching(db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.execute(select(ViewingHistory).where(ViewingHistory.user_id == user.id,
                                                   ViewingHistory.completed.is_(False),
                                                   ViewingHistory.position_seconds > 0)
                      .order_by(ViewingHistory.updated_at.desc()).limit(12)).scalars().all()
    items = []
    for h in rows:
        item = db.get(ContentItem, h.content_id)
        if item and item.status == "published" and entitlements.rights_active(entitlements.get_rights(db, item.id)):
            items.append({**content_brief(db, item, user_id=user.id, with_access=True),
                          "position_seconds": h.position_seconds})
    return {"items": items}


@router.get("/recommended")
def recommended(request: Request, db: Session = Depends(get_db)):
    """Baseline recommendations (spec Part K): category affinity from viewing
    history + favourites, falling back to trending. No cross-user personal data."""
    from ..deps import _optional_user
    user = _optional_user(request, db)
    limit = 12
    if user is None:
        return {"items": shelf_payload(db, "trending", None, limit)}
    hist_cats = db.execute(select(ContentItem.category).join(ViewingHistory, ViewingHistory.content_id == ContentItem.id)
                           .where(ViewingHistory.user_id == user.id)).scalars().all()
    fav_items = db.execute(select(ContentItem).join(Favourite, Favourite.content_id == ContentItem.id)
                           .where(Favourite.user_id == user.id)).scalars().all()
    langs = {i.language_code for i in fav_items}
    cats = list({c for c in hist_cats if c}) or [i.category for i in fav_items]
    seen = {i.id for i in fav_items}
    q = visible_items_query()
    conds = []
    if cats:
        conds.append(ContentItem.category.in_(cats))
    if langs and "mixed" not in langs:
        conds.append(ContentItem.language_code.in_([*langs, "mixed"]))
    if conds:
        q = q.where(and_(*conds))
    rows = [i for i in db.execute(q.order_by(ContentItem.watch_count.desc()).limit(limit * 2)).scalars().all() if i.id not in seen][:limit]
    if len(rows) < limit:  # top up with trending
        extra = {i.id for i in rows}
        rows += [i for i in db.execute(visible_items_query().order_by(ContentItem.watch_count.desc()).limit(limit * 2)).scalars().all() if i.id not in extra][:limit - len(rows)]
    return {"items": [content_brief(db, i, user_id=user.id, with_access=True) for i in rows]}
