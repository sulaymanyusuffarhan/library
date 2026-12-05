"""Advertising: advertisers, campaigns, creatives, server-side event tracking,
serving and performance reports (spec Part D.1).

Ad-server/SSAI providers integrate through the adapter slot documented in
docs/09 — this module owns first-party campaign tracking so reporting works
independently of any external provider.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import api_limiter, client_ip, get_optional_user, require_permission
from ..models import (AD_PLACEMENTS, CAMPAIGN_STATUSES, AdCreative, Advertiser, Campaign,
                      ContentItem, User, utcnow)

router = APIRouter(prefix="/ads", tags=["advertising"])


class AdvertiserIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    contact_email: EmailStr | None = None
    contact_phone: str = Field(default="", max_length=40)


class CampaignIn(BaseModel):
    advertiser_id: int
    name: str = Field(min_length=1, max_length=200)
    placement: str
    budget_minor: int = Field(ge=0)
    currency: str = Field(default="TZS", min_length=3, max_length=3)
    status: str = "draft"
    start_at: dt.datetime | None = None
    end_at: dt.datetime | None = None
    targeting: dict = Field(default_factory=dict)  # {"categories": [...], "languages": [...], "content_ids": [...], "cpm_minor": int}


class CampaignPatch(BaseModel):
    status: str | None = None
    budget_minor: int | None = Field(default=None, ge=0)
    start_at: dt.datetime | None = None
    end_at: dt.datetime | None = None
    targeting: dict | None = None
    name: str | None = None


class CreativeIn(BaseModel):
    campaign_id: int
    title: str = Field(min_length=1, max_length=200)
    asset_url: str = Field(default="", max_length=500)
    duration_seconds: int | None = Field(default=None, ge=0)


class AdEventIn(BaseModel):
    campaign_id: int
    event: str = Field(pattern=r"^(impression|click|completion)$")
    session_id: int | None = None
    content_slug: str = ""


def _campaign_dto(c: Campaign) -> dict:
    ctr = round(c.clicks / c.impressions * 100, 2) if c.impressions else 0.0
    return {"id": c.id, "advertiser_id": c.advertiser_id, "name": c.name, "placement": c.placement,
            "budget_minor": c.budget_minor, "spent_minor": c.spent_minor, "currency": c.currency,
            "status": c.status, "start_at": c.start_at.isoformat() if c.start_at else None,
            "end_at": c.end_at.isoformat() if c.end_at else None, "targeting": c.targeting,
            "impressions": c.impressions, "clicks": c.clicks, "completions": c.completions, "ctr_pct": ctr}


def _schedule_ok(c: Campaign, now=None) -> bool:
    now = now or utcnow()
    if c.start_at and c.start_at > now:
        return False
    if c.end_at and c.end_at < now:
        return False
    return True


# ---------------------------------------------------------------- management
@router.post("/advertisers", status_code=201)
def create_advertiser(body: AdvertiserIn, request: Request, db: Session = Depends(get_db),
                      user: User = Depends(require_permission("ad.manage"))):
    adv = Advertiser(name=body.name, contact_email=body.contact_email or "", contact_phone=body.contact_phone)
    db.add(adv)
    db.commit()
    db.refresh(adv)
    audit(db, user_id=user.id, action="ad.advertiser_create", entity_type="advertiser", entity_id=adv.id,
          detail={"name": adv.name}, ip_address=client_ip(request))
    db.commit()
    return {"id": adv.id, "name": adv.name}


@router.get("/advertisers")
def list_advertisers(db: Session = Depends(get_db), _u: User = Depends(require_permission("ad.manage"))):
    rows = db.execute(select(Advertiser).order_by(Advertiser.name)).scalars().all()
    return {"items": [{"id": a.id, "name": a.name, "contact_email": a.contact_email,
                       "contact_phone": a.contact_phone, "is_active": a.is_active} for a in rows]}


@router.post("/campaigns", status_code=201)
def create_campaign(body: CampaignIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(require_permission("ad.manage"))):
    if body.placement not in AD_PLACEMENTS:
        raise HTTPException(status_code=422, detail=f"placement must be one of {AD_PLACEMENTS}")
    if body.status not in CAMPAIGN_STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {CAMPAIGN_STATUSES}")
    if db.get(Advertiser, body.advertiser_id) is None:
        raise HTTPException(status_code=422, detail="Advertiser not found.")
    c = Campaign(**body.model_dump())
    db.add(c)
    db.commit()
    db.refresh(c)
    audit(db, user_id=user.id, action="ad.campaign_create", entity_type="campaign", entity_id=c.id,
          detail={"name": c.name, "placement": c.placement, "budget_minor": c.budget_minor}, ip_address=client_ip(request))
    db.commit()
    return _campaign_dto(c)


@router.get("/campaigns")
def list_campaigns(status_filter: str = "", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                   db: Session = Depends(get_db), _u: User = Depends(require_permission("ad.manage"))):
    stmt = select(Campaign)
    if status_filter:
        stmt = stmt.where(Campaign.status == status_filter)
    rows = db.execute(stmt.order_by(Campaign.id.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [_campaign_dto(c) for c in rows], "page": page, "page_size": page_size, "total": len(rows)}


@router.patch("/campaigns/{campaign_id}")
def update_campaign(campaign_id: int, body: CampaignPatch, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(require_permission("ad.manage"))):
    c = db.get(Campaign, campaign_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    data = body.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in CAMPAIGN_STATUSES:
        raise HTTPException(status_code=422, detail="Invalid status.")
    for k, v in data.items():
        setattr(c, k, v)
    db.commit()
    audit(db, user_id=user.id, action="ad.campaign_update", entity_type="campaign", entity_id=c.id,
          detail=data, ip_address=client_ip(request))
    db.commit()
    return _campaign_dto(c)


@router.post("/creatives", status_code=201)
def create_creative(body: CreativeIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(require_permission("ad.manage"))):
    if db.get(Campaign, body.campaign_id) is None:
        raise HTTPException(status_code=422, detail="Campaign not found.")
    cr = AdCreative(**body.model_dump())
    db.add(cr)
    db.commit()
    db.refresh(cr)
    audit(db, user_id=user.id, action="ad.creative_create", entity_type="creative", entity_id=cr.id,
          detail={"campaign_id": cr.campaign_id}, ip_address=client_ip(request))
    db.commit()
    return {"id": cr.id, "campaign_id": cr.campaign_id, "title": cr.title, "is_active": cr.is_active}


# ---------------------------------------------------------------- serving & tracking
@router.get("/serve")
def serve_ad(content_slug: str = "", placement: str = "preroll", category: str = "", language: str = "",
             request: Request = None, db: Session = Depends(get_db)):
    """Choose an active campaign for a placement, honouring targeting + budget.
    Public endpoint (free/AVOD inventory); rate limited."""
    api_limiter.check(f"ads:{client_ip(request) if request else 'x'}", 300, 60)
    now = utcnow()
    campaigns = db.execute(select(Campaign).where(
        Campaign.status == "active", Campaign.placement == placement,
        Campaign.spent_minor < func.coalesce(Campaign.budget_minor, 0) + 1)).scalars().all()
    candidates = []
    for c in campaigns:
        if not _schedule_ok(c, now):
            continue
        t = c.targeting or {}
        # targeted campaigns only serve matching inventory (or context-free slots they explicitly allow)
        if t.get("categories") and (not category or category not in t["categories"]):
            continue
        if t.get("languages") and (not language or language not in t["languages"]):
            continue
        creatives = db.execute(select(AdCreative).where(AdCreative.campaign_id == c.id, AdCreative.is_active.is_(True))).scalars().all()
        if creatives:
            candidates.append((c, creatives[0]))
    if not candidates:
        return {"campaign_id": None, "creative": None}
    c, cr = candidates[0]
    return {"campaign_id": c.id,
            "creative": {"id": cr.id, "title": cr.title, "asset_url": cr.asset_url, "duration_seconds": cr.duration_seconds},
            "placement": placement}


@router.post("/events")
def track_event(body: AdEventIn, request: Request, db: Session = Depends(get_db),
                user: User | None = Depends(get_optional_user)):
    """Server-side ad event tracking (impressions, clicks, completions)."""
    api_limiter.check(f"adevent:{client_ip(request)}", 600, 60)
    c = db.get(Campaign, body.campaign_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    if c.status != "active" or not _schedule_ok(c):
        raise HTTPException(status_code=409, detail="Campaign is not currently serving.")
    if body.event == "impression":
        c.impressions += 1
        cpm = int((c.targeting or {}).get("cpm_minor", 0))
        if cpm > 0:
            c.spent_minor = min(c.budget_minor, c.spent_minor + max(1, cpm // 1000))
    elif body.event == "click":
        c.clicks += 1
    else:
        c.completions += 1
    if c.spent_minor >= c.budget_minor and c.budget_minor > 0:
        c.status = "paused"  # budget exhausted — stop serving
    db.commit()
    return {"ok": True, "campaign": _campaign_dto(c)}


@router.get("/report")
def ad_report(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
              db: Session = Depends(get_db), _u: User = Depends(require_permission("ad.manage"))):
    rows = db.execute(select(Campaign).order_by(Campaign.id.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    totals = db.execute(select(func.coalesce(func.sum(Campaign.impressions), 0),
                               func.coalesce(func.sum(Campaign.clicks), 0),
                               func.coalesce(func.sum(Campaign.completions), 0),
                               func.coalesce(func.sum(Campaign.spent_minor), 0))).one()
    items = [_campaign_dto(c) for c in rows]
    total_impr = totals[0]
    return {"items": items, "page": page, "page_size": page_size,
            "totals": {"impressions": total_impr, "clicks": totals[1], "completions": totals[2],
                       "spend_minor": totals[3],
                       "ctr_pct": round(totals[1] / total_impr * 100, 2) if total_impr else 0.0}}
