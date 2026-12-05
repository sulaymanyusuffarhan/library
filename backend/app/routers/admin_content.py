"""Archive & catalogue administration (staff portal): content CRUD, publication
workflow, collections, contributors, episodes, rights, takedowns.

Workflow (spec Part C.2.G):
  draft → metadata_review → rights_review → technical_review → approved → published
Publication is blocked unless a valid rights record permits public use
(commercial rights checked BEFORE publication, spec Part B.9).
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import client_ip, get_current_user, require_permission, user_permission_codenames
from ..models import (CONTENT_CATEGORIES, CONTENT_STATUS, RIGHTS_STATUSES, Collection,
                      ContentContributor, ContentItem, Contributor, Episode, PublicationApproval,
                      RightRecord, Season, TakedownRequest, User, utcnow)
from ..serializers import content_brief
from ..services import entitlements

router = APIRouter(prefix="/admin", tags=["admin: content & archive"])

ALLOWED_RATINGS = {"G", "PG", "13+", "16+", "18+"}


# ---------------------------------------------------------------- schemas
class ContentIn(BaseModel):
    slug: str = Field(min_length=3, max_length=200, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str = Field(min_length=1, max_length=300)
    title_sw: str = Field(default="", max_length=300)
    alternative_title: str = Field(default="", max_length=300)
    synopsis: str = Field(default="", max_length=20000)
    synopsis_sw: str = Field(default="", max_length=20000)
    category: str
    year: int | None = Field(default=None, ge=1880, le=2100)
    duration_seconds: int | None = Field(default=None, ge=0)
    language_code: str = Field(default="sw", pattern=r"^(sw|en|mixed)$")
    genres: list[str] = Field(default_factory=list, max_length=20)
    content_rating: str = Field(default="PG")
    access_type: str = Field(default="free")
    collection_code: str = ""
    is_tbc_original: bool = False
    is_featured: bool = False
    ppv_price_minor: int | None = Field(default=None, ge=0)
    ppv_window_hours: int = Field(default=72, ge=1, le=8760)
    poster_asset_id: int | None = None
    backdrop_asset_id: int | None = None


class ContentPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    title_sw: str | None = None
    alternative_title: str | None = None
    synopsis: str | None = None
    synopsis_sw: str | None = None
    category: str | None = None
    year: int | None = Field(default=None, ge=1880, le=2100)
    duration_seconds: int | None = None
    language_code: str | None = Field(default=None, pattern=r"^(sw|en|mixed)$")
    genres: list[str] | None = None
    content_rating: str | None = None
    access_type: str | None = None
    is_tbc_original: bool | None = None
    is_featured: bool | None = None
    ppv_price_minor: int | None = Field(default=None, ge=0)
    ppv_window_hours: int | None = Field(default=None, ge=1, le=8760)
    poster_asset_id: int | None = None
    backdrop_asset_id: int | None = None
    collection_code: str | None = None


class WorkflowIn(BaseModel):
    action: str  # submit|advance|approve|publish|unpublish|restrict|reject|return
    comment: str = Field(default="", max_length=2000)


class CollectionIn(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Z0-9][A-Z0-9\-_]*$")
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    historical_period: str = ""
    department: str = ""
    provenance: str = ""


class RightsIn(BaseModel):
    owner: str = ""
    status: str
    territory: str = "TZ"
    licence_start: dt.datetime | None = None
    licence_end: dt.datetime | None = None
    permitted_use: list[str] = Field(default_factory=lambda: ["streaming"])
    commercial_use: bool = False
    notes: str = ""
    reviewed_by: int | None = None


class ContributorIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    role_type: str = Field(default="cast", pattern=r"^(cast|director|presenter|producer|artist|documented_person)$")
    credit: str = ""


class EpisodesIn(BaseModel):
    seasons: list[dict] = Field(default_factory=list)
    # [{"season_number":1,"title":"","episodes":[{"episode_number":1,"title":"","synopsis":"","duration_seconds":null}]}]


class TakedownIn(BaseModel):
    content_id: int
    requester: str = Field(min_length=1, max_length=200)
    reason: str = Field(default="", max_length=4000)


class TakedownHandleIn(BaseModel):
    decision: str = Field(pattern=r"^(accepted|rejected)$")


def _validate_enums(category: str, access_type: str, rating: str) -> None:
    if category not in CONTENT_CATEGORIES:
        raise HTTPException(status_code=422, detail=f"category must be one of {sorted(CONTENT_CATEGORIES)}")
    if access_type not in ("free", "premium", "ppv"):
        raise HTTPException(status_code=422, detail="access_type must be free|premium|ppv")
    if rating not in ALLOWED_RATINGS:
        raise HTTPException(status_code=422, detail=f"content_rating must be one of {sorted(ALLOWED_RATINGS)}")


def _resolve_collection(db: Session, code: str) -> int | None:
    if not code:
        return None
    col = db.execute(select(Collection).where(Collection.code == code)).scalars().first()
    if col is None:
        raise HTTPException(status_code=422, detail=f"Unknown collection code: {code}")
    return col.id


def _get_item(db: Session, item_id: int) -> ContentItem:
    item = db.get(ContentItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Content item not found.")
    return item


# ---------------------------------------------------------------- content CRUD
@router.get("/content")
def list_content(status_filter: str = "", category: str = "", q: str = "",
                 page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                 db: Session = Depends(get_db), _u: User = Depends(require_permission("content.view"))):
    stmt = select(ContentItem)
    if status_filter:
        if status_filter not in CONTENT_STATUS:
            raise HTTPException(status_code=422, detail="Invalid status filter.")
        stmt = stmt.where(ContentItem.status == status_filter)
    if category:
        stmt = stmt.where(ContentItem.category == category)
    if q:
        stmt = stmt.where(ContentItem.title.ilike(f"%{q}%"))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(ContentItem.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [content_brief(db, i) | {"status": i.status} for i in rows],
            "page": page, "page_size": page_size, "total": total, "pages": (total + page_size - 1) // page_size}


@router.post("/content", status_code=201)
def create_content(body: ContentIn, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(require_permission("content.create"))):
    _validate_enums(body.category, body.access_type, body.content_rating)
    if db.execute(select(ContentItem).where(ContentItem.slug == body.slug)).scalars().first():
        raise HTTPException(status_code=409, detail="Slug already in use.")
    item = ContentItem(slug=body.slug, title=body.title, title_sw=body.title_sw,
                       alternative_title=body.alternative_title, synopsis=body.synopsis,
                       synopsis_sw=body.synopsis_sw, category=body.category, year=body.year,
                       duration_seconds=body.duration_seconds, language_code=body.language_code,
                       genres=body.genres, content_rating=body.content_rating, access_type=body.access_type,
                       status="draft", collection_id=_resolve_collection(db, body.collection_code),
                       is_tbc_original=body.is_tbc_original, is_featured=body.is_featured,
                       ppv_price_minor=body.ppv_price_minor, ppv_window_hours=body.ppv_window_hours,
                       poster_asset_id=body.poster_asset_id, backdrop_asset_id=body.backdrop_asset_id,
                       created_by=user.id)
    db.add(item)
    db.commit()
    db.refresh(item)
    audit(db, user_id=user.id, action="content.create", entity_type="content", entity_id=item.id,
          detail={"slug": item.slug, "category": item.category}, ip_address=client_ip(request))
    db.commit()
    return content_brief(db, item) | {"status": item.status}


@router.get("/content/{item_id}")
def get_content(item_id: int, db: Session = Depends(get_db), _u: User = Depends(require_permission("content.view"))):
    item = _get_item(db, item_id)
    approvals = db.execute(select(PublicationApproval).where(PublicationApproval.content_id == item.id)
                           .order_by(PublicationApproval.id.desc()).limit(50)).scalars().all()
    rights = entitlements.get_rights(db, item.id)
    collection = db.get(Collection, item.collection_id) if item.collection_id else None
    return content_brief(db, item) | {
        "status": item.status,
        "collection_code": collection.code if collection else "",
        "synopsis": item.synopsis, "synopsis_sw": item.synopsis_sw,
        "collection_id": item.collection_id, "ppv_price_minor": item.ppv_price_minor,
        "rights": ({
            "owner": rights.owner, "status": rights.status, "territory": rights.territory,
            "licence_start": rights.licence_start.isoformat() if rights.licence_start else None,
            "licence_end": rights.licence_end.isoformat() if rights.licence_end else None,
            "permitted_use": rights.permitted_use, "commercial_use": rights.commercial_use,
            "notes": rights.notes, "reviewed_by": rights.reviewed_by,
        } if rights else None),
        "approvals": [{"stage": a.stage, "decision": a.decision, "comment": a.comment,
                       "reviewer_id": a.reviewer_id, "created_at": a.created_at.isoformat()} for a in approvals],
    }


@router.patch("/content/{item_id}")
def update_content(item_id: int, body: ContentPatch, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(require_permission("content.edit"))):
    item = _get_item(db, item_id)
    data = body.model_dump(exclude_unset=True)
    changes = {}
    if {"category", "access_type", "content_rating"} & set(data):
        _validate_enums(data.get("category", item.category), data.get("access_type", item.access_type),
                        data.get("content_rating", item.content_rating))
    if "collection_code" in data:
        data["collection_id"] = _resolve_collection(db, data.pop("collection_code"))
    for field, value in data.items():
        setattr(item, field, value)
        changes[field] = str(value)[:200]
    db.commit()
    audit(db, user_id=user.id, action="content.update", entity_type="content", entity_id=item.id,
          detail={"changes": changes}, ip_address=client_ip(request))
    db.commit()
    return content_brief(db, item) | {"status": item.status}


@router.delete("/content/{item_id}", status_code=204)
def delete_content(item_id: int, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(require_permission("content.delete"))):
    item = _get_item(db, item_id)
    if item.status not in ("draft", "unpublished"):
        raise HTTPException(status_code=409, detail="Only draft/unpublished items can be deleted. Use unpublish/restrict otherwise.")
    slug = item.slug
    db.delete(item)
    db.commit()
    audit(db, user_id=user.id, action="content.delete", entity_type="content", entity_id=item_id,
          detail={"slug": slug}, ip_address=client_ip(request), commit=True)


# ---------------------------------------------------------------- publication workflow
NEXT_STAGE = {"metadata_review": "rights_review", "rights_review": "technical_review", "technical_review": "approved"}
ACTION_PERMISSIONS = {
    "submit": "content.edit", "advance": "content.review", "approve": "content.approve",
    "publish": "content.publish", "unpublish": "content.publish", "restrict": "rights.manage",
    "reject": "content.review", "return": "content.review",
}


@router.post("/content/{item_id}/workflow")
def workflow(item_id: int, body: WorkflowIn, request: Request, db: Session = Depends(get_db),
             user: User = Depends(get_current_user)):
    item = _get_item(db, item_id)
    action = body.action
    perm = ACTION_PERMISSIONS.get(action)
    if perm is None:
        raise HTTPException(status_code=422, detail=f"Unknown action '{action}'. Allowed: {', '.join(sorted(ACTION_PERMISSIONS))}")
    if perm not in user_permission_codenames(db, user):
        raise HTTPException(status_code=403, detail=f"Permission denied: {perm}")

    current = item.status
    if action == "submit":
        if current != "draft":
            raise HTTPException(status_code=409, detail=f"Only drafts can be submitted (current: {current}).")
        item.status = "metadata_review"
        decision, stage = "submitted", "metadata_review"
    elif action == "advance":
        nxt = NEXT_STAGE.get(current)
        if nxt is None:
            raise HTTPException(status_code=409, detail=f"Cannot advance from '{current}'.")
        item.status = nxt
        decision, stage = "approved", current
    elif action == "approve":
        if current != "technical_review":
            raise HTTPException(status_code=409, detail="Approval happens at the technical_review stage.")
        item.status = "approved"
        decision, stage = "approved", "technical_review"
    elif action == "publish":
        if current != "approved":
            raise HTTPException(status_code=409, detail=f"Only approved items can be published (current: {current}).")
        # ---- Rights gate BEFORE publication (spec Part B.9 / B.3) ----
        rights = entitlements.get_rights(db, item.id)
        if not entitlements.rights_active(rights):
            raise HTTPException(status_code=409,
                                detail="Publication blocked: rights are not cleared for public use. "
                                       "A Rights Officer must record a permitted rights status first.")
        item.status = "published"
        item.published_at = utcnow()
        decision, stage = "approved", "publish"
    elif action == "unpublish":
        if current != "published":
            raise HTTPException(status_code=409, detail="Only published items can be unpublished.")
        item.status = "unpublished"
        decision, stage = "returned", "unpublish"
    elif action == "restrict":
        if current not in ("published", "approved"):
            raise HTTPException(status_code=409, detail="Only published/approved items can be restricted.")
        item.status = "restricted"
        decision, stage = "rejected", "restrict"
    else:  # reject | return
        if current in ("draft", "published", "unpublished", "restricted"):
            raise HTTPException(status_code=409, detail=f"Cannot {action} from '{current}'.")
        item.status = "draft"
        decision, stage = ("rejected" if action == "reject" else "returned"), current

    db.add(PublicationApproval(content_id=item.id, stage=stage, decision=decision,
                               reviewer_id=user.id, comment=body.comment[:2000]))
    db.commit()
    audit(db, user_id=user.id, action=f"content.workflow.{action}", entity_type="content", entity_id=item.id,
          detail={"from": current, "to": item.status, "comment": body.comment[:500]}, ip_address=client_ip(request))
    db.commit()
    return {"id": item.id, "status": item.status,
            "published_at": item.published_at.isoformat() if item.published_at else None}


# ---------------------------------------------------------------- collections
@router.get("/collections")
def admin_collections(db: Session = Depends(get_db), _u: User = Depends(require_permission("content.view"))):
    rows = db.execute(select(Collection).order_by(Collection.name)).scalars().all()
    return [{"id": c.id, "code": c.code, "name": c.name, "description": c.description,
             "historical_period": c.historical_period, "department": c.department,
             "provenance": c.provenance,
             "item_count": db.execute(select(func.count(ContentItem.id)).where(ContentItem.collection_id == c.id)).scalar_one()}
            for c in rows]


@router.post("/collections", status_code=201)
def create_collection(body: CollectionIn, request: Request, db: Session = Depends(get_db),
                      user: User = Depends(require_permission("collection.manage"))):
    if db.execute(select(Collection).where(Collection.code == body.code)).scalars().first():
        raise HTTPException(status_code=409, detail="Collection code already exists.")
    col = Collection(**body.model_dump())
    db.add(col)
    db.commit()
    db.refresh(col)
    audit(db, user_id=user.id, action="collection.create", entity_type="collection", entity_id=col.id,
          detail={"code": col.code}, ip_address=client_ip(request))
    db.commit()
    return {"id": col.id, "code": col.code, "name": col.name}


@router.patch("/collections/{col_id}")
def update_collection(col_id: int, body: CollectionIn, request: Request, db: Session = Depends(get_db),
                      user: User = Depends(require_permission("collection.manage"))):
    col = db.get(Collection, col_id)
    if col is None:
        raise HTTPException(status_code=404, detail="Collection not found.")
    data = body.model_dump(exclude={"code"})
    for k, v in data.items():
        setattr(col, k, v)
    db.commit()
    audit(db, user_id=user.id, action="collection.update", entity_type="collection", entity_id=col.id,
          detail=data, ip_address=client_ip(request))
    db.commit()
    return {"id": col.id, "code": col.code, "name": col.name}


# ---------------------------------------------------------------- contributors & episodes
@router.post("/content/{item_id}/contributors", status_code=201)
def add_contributor(item_id: int, body: ContributorIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(require_permission("content.edit"))):
    item = _get_item(db, item_id)
    contrib = db.execute(select(Contributor).where(Contributor.name == body.name)).scalars().first()
    if contrib is None:
        contrib = Contributor(name=body.name, role_type=body.role_type)
        db.add(contrib)
        db.flush()
    db.add(ContentContributor(content_id=item.id, contributor_id=contrib.id, credit=body.credit, role_type=body.role_type))
    db.commit()
    audit(db, user_id=user.id, action="content.contributor_add", entity_type="content", entity_id=item.id,
          detail={"name": body.name, "role_type": body.role_type}, ip_address=client_ip(request))
    db.commit()
    return {"ok": True}


@router.put("/content/{item_id}/episodes")
def set_episodes(item_id: int, body: EpisodesIn, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(require_permission("content.edit"))):
    item = _get_item(db, item_id)
    for s in db.execute(select(Season).where(Season.content_id == item.id)).scalars():
        db.delete(s)
    for e in db.execute(select(Episode).where(Episode.content_id == item.id)).scalars():
        db.delete(e)
    db.flush()
    episode_count = 0
    for sd in body.seasons:
        season_number = int(sd.get("season_number", 1))
        db.add(Season(content_id=item.id, season_number=season_number, title=sd.get("title", "")))
        for ep in sd.get("episodes", []):
            db.add(Episode(content_id=item.id, season_number=season_number,
                           episode_number=int(ep.get("episode_number", 0)), title=ep.get("title", ""),
                           synopsis=ep.get("synopsis", ""), duration_seconds=ep.get("duration_seconds")))
            episode_count += 1
    db.commit()
    audit(db, user_id=user.id, action="content.episodes_set", entity_type="content", entity_id=item.id,
          detail={"seasons": len(body.seasons), "episodes": episode_count}, ip_address=client_ip(request))
    db.commit()
    return {"ok": True, "seasons": len(body.seasons), "episodes": episode_count}


# ---------------------------------------------------------------- rights & takedowns
@router.get("/content/{item_id}/rights")
def get_rights(item_id: int, db: Session = Depends(get_db), _u: User = Depends(require_permission("rights.view"))):
    item = _get_item(db, item_id)
    r = entitlements.get_rights(db, item.id)
    if r is None:
        return {"content_id": item.id, "status": "unknown", "note": "No rights record — item cannot be published."}
    return {"content_id": item.id, "owner": r.owner, "status": r.status, "territory": r.territory,
            "licence_start": r.licence_start.isoformat() if r.licence_start else None,
            "licence_end": r.licence_end.isoformat() if r.licence_end else None,
            "permitted_use": r.permitted_use, "commercial_use": r.commercial_use,
            "notes": r.notes, "reviewed_by": r.reviewed_by,
            "publicly_permitted": entitlements.rights_active(r)}


@router.put("/content/{item_id}/rights")
def set_rights(item_id: int, body: RightsIn, request: Request, db: Session = Depends(get_db),
               user: User = Depends(require_permission("rights.manage"))):
    item = _get_item(db, item_id)
    if body.status not in RIGHTS_STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {sorted(RIGHTS_STATUSES)}")
    r = entitlements.get_rights(db, item.id)
    if r is None:
        r = RightRecord(content_id=item.id)
        db.add(r)
    r.owner = body.owner
    r.status = body.status
    r.territory = body.territory
    r.licence_start = body.licence_start
    r.licence_end = body.licence_end
    r.permitted_use = body.permitted_use
    r.commercial_use = body.commercial_use
    r.notes = body.notes
    r.reviewed_by = body.reviewed_by or user.id
    db.commit()
    db.refresh(r)
    audit(db, user_id=user.id, action="rights.set", entity_type="content", entity_id=item.id,
          detail={"status": r.status, "territory": r.territory, "commercial_use": r.commercial_use},
          ip_address=client_ip(request))
    db.commit()
    return {"ok": True, "content_id": item.id, "status": r.status,
            "publicly_permitted": entitlements.rights_active(r)}


@router.get("/takedowns")
def list_takedowns(status_filter: str = "", db: Session = Depends(get_db), _u: User = Depends(require_permission("rights.view"))):
    stmt = select(TakedownRequest)
    if status_filter:
        stmt = stmt.where(TakedownRequest.status == status_filter)
    rows = db.execute(stmt.order_by(TakedownRequest.id.desc()).limit(200)).scalars().all()
    out = []
    for t in rows:
        item = db.get(ContentItem, t.content_id)
        out.append({"id": t.id, "content_id": t.content_id, "content_title": item.title if item else "?",
                    "requester": t.requester, "reason": t.reason, "status": t.status,
                    "created_at": t.created_at.isoformat(),
                    "handled_at": t.handled_at.isoformat() if t.handled_at else None})
    return {"items": out}


@router.post("/takedowns", status_code=201)
def create_takedown(body: TakedownIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(require_permission("rights.manage"))):
    item = _get_item(db, body.content_id)
    t = TakedownRequest(content_id=item.id, requester=body.requester, reason=body.reason, status="open")
    db.add(t)
    db.commit()
    audit(db, user_id=user.id, action="takedown.request", entity_type="takedown", entity_id=t.id,
          detail={"content_id": item.id}, ip_address=client_ip(request))
    db.commit()
    return {"ok": True, "id": t.id}


@router.post("/takedowns/{takedown_id}/handle")
def handle_takedown(takedown_id: int, body: TakedownHandleIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(require_permission("rights.manage"))):
    t = db.get(TakedownRequest, takedown_id)
    if t is None:
        raise HTTPException(status_code=404, detail="Takedown request not found.")
    item = _get_item(db, t.content_id)
    t.status = body.decision
    t.handled_by = user.id
    t.handled_at = utcnow()
    if body.decision == "accepted":
        item.status = "restricted"
        r = entitlements.get_rights(db, item.id)
        if r is not None:
            r.status = "restricted"
    db.commit()
    audit(db, user_id=user.id, action=f"takedown.{body.decision}", entity_type="takedown", entity_id=t.id,
          detail={"content_id": item.id}, ip_address=client_ip(request))
    db.commit()
    return {"ok": True, "content_status": item.status}
