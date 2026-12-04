"""Content licensing (historical/commercial footage) and institutional accounts.

Licensing revenue is only ever recorded against a contract with a documented
payment reference — finance-settled, audited, never fabricated.
"""
from __future__ import annotations

import datetime as dt
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import client_ip, require_permission
from ..models import (CONTRACT_STATUSES, ContentItem, LicenseContract, Org, OrgMember,
                      Transaction, User, utcnow)

router = APIRouter(prefix="/licensing", tags=["licensing & institutions"])


class ContractIn(BaseModel):
    licensee_name: str = Field(min_length=1, max_length=200)
    licensee_contact: str = ""
    content_scope: dict = Field(default_factory=dict)  # {"content_ids": [...], "description": "..."}
    territory: str = "TZ"
    start_date: dt.datetime | None = None
    end_date: dt.datetime | None = None
    amount_minor: int = Field(default=0, ge=0)
    currency: str = Field(default="TZS", min_length=3, max_length=3)
    status: str = "draft"
    notes: str = ""


class ContractPatch(BaseModel):
    status: str | None = None
    amount_minor: int | None = Field(default=None, ge=0)
    end_date: dt.datetime | None = None
    territory: str | None = None
    notes: str | None = None


class ContractPaymentIn(BaseModel):
    amount_minor: int = Field(ge=1)
    reference: str = Field(min_length=4, max_length=120)
    paid_at: dt.datetime | None = None
    record_transaction: bool = True  # finance may opt out when settled outside the platform


class OrgIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(default="institutional", pattern=r"^(school|university|hotel|corporate|government|other)$")
    contact_email: str = ""


class OrgMemberIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    full_name: str = Field(default="", max_length=200)
    role_in_org: str = Field(default="member", pattern=r"^(admin|member)$")


def _contract_dto(c: LicenseContract) -> dict:
    return {"id": c.id, "contract_ref": c.contract_ref, "licensee_name": c.licensee_name,
            "licensee_contact": c.licensee_contact, "content_scope": c.content_scope,
            "territory": c.territory,
            "start_date": c.start_date.isoformat() if c.start_date else None,
            "end_date": c.end_date.isoformat() if c.end_date else None,
            "amount_minor": c.amount_minor, "currency": c.currency, "status": c.status,
            "payment_tracking": c.payment_tracking, "notes": c.notes,
            "created_at": c.created_at.isoformat()}


# ---------------------------------------------------------------- contracts
@router.get("/contracts")
def list_contracts(status_filter: str = "", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                   db: Session = Depends(get_db), _u: User = Depends(require_permission("licensing.manage"))):
    stmt = select(LicenseContract)
    if status_filter:
        stmt = stmt.where(LicenseContract.status == status_filter)
    rows = db.execute(stmt.order_by(LicenseContract.id.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [_contract_dto(c) for c in rows], "page": page, "page_size": page_size, "total": len(rows)}


@router.post("/contracts", status_code=201)
def create_contract(body: ContractIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(require_permission("licensing.manage"))):
    if body.status not in CONTRACT_STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {CONTRACT_STATUSES}")
    for cid in (body.content_scope or {}).get("content_ids", []):
        if db.get(ContentItem, cid) is None:
            raise HTTPException(status_code=422, detail=f"Content item {cid} not found.")
    contract = LicenseContract(contract_ref=f"LIC{utcnow():%y%m%d}{uuid.uuid4().hex[:8].upper()}",
                               created_by=user.id, **body.model_dump())
    db.add(contract)
    db.commit()
    db.refresh(contract)
    audit(db, user_id=user.id, action="licensing.contract_create", entity_type="contract", entity_id=contract.id,
          detail={"ref": contract.contract_ref, "licensee": contract.licensee_name}, ip_address=client_ip(request))
    db.commit()
    return _contract_dto(contract)


@router.get("/contracts/{contract_id}")
def get_contract(contract_id: int, db: Session = Depends(get_db), _u: User = Depends(require_permission("licensing.manage"))):
    c = db.get(LicenseContract, contract_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Contract not found.")
    return _contract_dto(c)


@router.patch("/contracts/{contract_id}")
def update_contract(contract_id: int, body: ContractPatch, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(require_permission("licensing.manage"))):
    c = db.get(LicenseContract, contract_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Contract not found.")
    data = body.model_dump(exclude_unset=True)
    if data.get("status") and data["status"] not in CONTRACT_STATUSES:
        raise HTTPException(status_code=422, detail="Invalid status.")
    for k, v in data.items():
        setattr(c, k, v)
    db.commit()
    audit(db, user_id=user.id, action="licensing.contract_update", entity_type="contract", entity_id=c.id,
          detail=data, ip_address=client_ip(request))
    db.commit()
    return _contract_dto(c)


@router.post("/contracts/{contract_id}/payments", status_code=201)
def add_contract_payment(contract_id: int, body: ContractPaymentIn, request: Request, db: Session = Depends(get_db),
                         user: User = Depends(require_permission("licensing.manage"))):
    c = db.get(LicenseContract, contract_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Contract not found.")
    entry = {"date": (body.paid_at or utcnow()).isoformat(), "amount_minor": body.amount_minor,
             "reference": body.reference, "recorded_by": user.id}
    tracking = list(c.payment_tracking or [])
    if any(e.get("reference") == body.reference for e in tracking):
        raise HTTPException(status_code=409, detail="A payment with this reference is already recorded.")
    tracking.append(entry)
    c.payment_tracking = tracking
    if body.record_transaction:
        tx = Transaction(reference=f"TXN{utcnow():%y%m%d}{uuid.uuid4().hex[:10].upper()}", kind="licensing",
                         amount_minor=body.amount_minor, currency=c.currency, status="succeeded",
                         provider_key="manual_reconciliation", provider_ref=body.reference,
                         idempotency_key=f"lic-{c.id}-{body.reference}"[:80], succeeded_at=body.paid_at or utcnow(),
                         meta={"contract_id": c.id, "contract_ref": c.contract_ref})
        db.add(tx)
    db.commit()
    audit(db, user_id=user.id, action="licensing.payment_recorded", entity_type="contract", entity_id=c.id,
          detail={"amount_minor": body.amount_minor, "reference": body.reference}, ip_address=client_ip(request))
    db.commit()
    return {"ok": True, "payments_recorded": len(tracking), "total_minor": sum(e["amount_minor"] for e in tracking)}


# ---------------------------------------------------------------- institutions
@router.get("/orgs")
def list_orgs(db: Session = Depends(get_db), _u: User = Depends(require_permission("org.manage"))):
    rows = db.execute(select(Org).order_by(Org.name)).scalars().all()
    return {"items": [{"id": o.id, "name": o.name, "type": o.type, "contact_email": o.contact_email,
                       "is_active": o.is_active,
                       "member_count": db.execute(select(func.count(OrgMember.user_id)).where(OrgMember.org_id == o.id)).scalar_one()}
                      for o in rows]}


@router.post("/orgs", status_code=201)
def create_org(body: OrgIn, request: Request, db: Session = Depends(get_db),
               user: User = Depends(require_permission("org.manage"))):
    org = Org(**body.model_dump())
    db.add(org)
    db.commit()
    db.refresh(org)
    audit(db, user_id=user.id, action="licensing.org_create", entity_type="org", entity_id=org.id,
          detail={"name": org.name}, ip_address=client_ip(request))
    db.commit()
    return {"id": org.id, "name": org.name, "type": org.type}


@router.post("/orgs/{org_id}/members", status_code=201)
def add_org_member(org_id: int, body: OrgMemberIn, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(require_permission("org.manage"))):
    from ..models import Role, UserRole
    from ..security import hash_password
    import secrets as _secrets
    org = db.get(Org, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Org not found.")
    member = db.execute(select(User).where(User.email == body.email.lower())).scalars().first()
    created_password = None
    if member is None:
        created_password = "Tbc-" + _secrets.token_urlsafe(9) + "#7"
        member = User(email=body.email.lower(), full_name=body.full_name or body.email.split("@")[0],
                      password_hash=hash_password(created_password), is_staff=False)
        db.add(member)
        db.flush()
        viewer = db.execute(select(Role).where(Role.name == "public_viewer")).scalars().first()
        if viewer:
            db.add(UserRole(user_id=member.id, role_id=viewer.id))
    if db.execute(select(OrgMember).where(OrgMember.org_id == org_id, OrgMember.user_id == member.id)).scalars().first():
        raise HTTPException(status_code=409, detail="Already a member.")
    db.add(OrgMember(org_id=org_id, user_id=member.id, role_in_org=body.role_in_org))
    db.commit()
    audit(db, user_id=user.id, action="licensing.org_member_add", entity_type="org", entity_id=org_id,
          detail={"email": member.email, "role_in_org": body.role_in_org}, ip_address=client_ip(request))
    db.commit()
    result = {"ok": True, "member_id": member.id, "email": member.email}
    if created_password:
        result["initial_password"] = created_password
        result["notice"] = "One-time password — share securely; user must change it at first login."
    return result
