"""Billing: packages, subscriptions, checkout, transactions, refunds, reconciliation.

Payment lifecycle guarantees (spec Part D.5):
- Idempotency keys make checkout replays safe.
- Transactions are only fulfilled through adapter-verified callbacks (see payments router).
- Refunds reverse entitlements and are fully audited.
- All figures reported elsewhere come from these rows — never sample numbers.
"""
from __future__ import annotations

import datetime as dt
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import get_settings
from ..db import get_db
from ..deps import client_ip, get_current_user, require_permission, user_permission_codenames
from ..models import (BILLING_CYCLES, CONTENT_CATEGORIES, ContentItem, Org, OrgMember, Package,
                      PaymentProvider, Purchase, Subscription, Transaction, User, utcnow)
from ..payments import get_adapter
from ..payments.base import AdapterNotConfigured, PaymentIntent
from ..serializers import package_dto, subscription_dto
from ..services import entitlements

router = APIRouter(prefix="/billing", tags=["billing"])


class PackageIn(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9\-_]*$")
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    price_minor: int = Field(ge=0)
    currency: str = Field(default="TZS", min_length=3, max_length=3)
    billing_cycle: str = "monthly"
    device_limit: int = Field(default=3, ge=1, le=25)
    entitlements: dict = Field(default_factory=lambda: {"access_types": ["free", "premium"]})
    is_active: bool = True


class CheckoutIn(BaseModel):
    kind: str = Field(pattern=r"^(subscription|ppv|institutional)$")
    package_id: int | None = None
    content_id: int | None = None
    org_id: int | None = None
    provider_key: str = Field(default="sandbox", max_length=40)
    idempotency_key: str = Field(min_length=8, max_length=80)
    payer: str = Field(default="", max_length=40)  # phone number for mobile money, etc.


class InstitutionalIn(BaseModel):
    org_id: int
    package_id: int
    months: int = Field(ge=1, le=36)
    amount_minor: int = Field(ge=0)
    payment_reference: str = Field(min_length=4, max_length=120)  # bank/mobile-money reference recorded by finance
    notes: str = ""


class RefundIn(BaseModel):
    reason: str = Field(default="", max_length=500)


def _get_provider(db: Session, key: str) -> PaymentProvider:
    provider = db.execute(select(PaymentProvider).where(PaymentProvider.key == key)).scalars().first()
    if provider is None:
        try:
            adapter_cls = get_adapter(key)  # validates the key exists in the registry
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Unknown payment provider: {key}")
        provider = PaymentProvider(key=key, name=key, adapter_key=key,
                                   is_sandbox=adapter_cls.is_sandbox, is_active=True, config={})
        db.add(provider)
        db.commit()
        db.refresh(provider)
    if not provider.is_active:
        raise HTTPException(status_code=409, detail=f"Provider '{key}' is disabled.")
    if provider.is_sandbox and get_settings().is_production:
        raise HTTPException(status_code=403, detail="Sandbox payments are disabled in production.")
    return provider


def _adapter_for(db: Session, provider: PaymentProvider):
    try:
        return get_adapter(provider.adapter_key, provider.config)
    except AdapterNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown adapter: {provider.adapter_key}")


def _cycle_days(pkg: Package) -> int:
    return 365 if pkg.billing_cycle == "annual" else 30


# ---------------------------------------------------------------- packages
@router.get("/packages")
def list_packages(db: Session = Depends(get_db)):
    rows = db.execute(select(Package).where(Package.is_active.is_(True)).order_by(Package.price_minor)).scalars().all()
    return {"items": [package_dto(p) for p in rows]}


@router.post("/packages", status_code=201)
def create_package(body: PackageIn, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(require_permission("package.manage"))):
    if body.billing_cycle not in BILLING_CYCLES:
        raise HTTPException(status_code=422, detail=f"billing_cycle must be one of {BILLING_CYCLES}")
    if db.execute(select(Package).where(Package.code == body.code)).scalars().first():
        raise HTTPException(status_code=409, detail="Package code already exists.")
    pkg = Package(**body.model_dump())
    db.add(pkg)
    db.commit()
    db.refresh(pkg)
    audit(db, user_id=user.id, action="package.create", entity_type="package", entity_id=pkg.id,
          detail={"code": pkg.code, "price_minor": pkg.price_minor}, ip_address=client_ip(request))
    db.commit()
    return package_dto(pkg)


@router.patch("/packages/{package_id}")
def update_package(package_id: int, body: PackageIn, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(require_permission("package.manage"))):
    pkg = db.get(Package, package_id)
    if pkg is None:
        raise HTTPException(status_code=404, detail="Package not found.")
    data = body.model_dump(exclude={"code"})
    for k, v in data.items():
        setattr(pkg, k, v)
    db.commit()
    audit(db, user_id=user.id, action="package.update", entity_type="package", entity_id=pkg.id,
          detail=data, ip_address=client_ip(request))
    db.commit()
    return package_dto(pkg)


# ---------------------------------------------------------------- subscriptions
@router.get("/subscriptions/me")
def my_subscriptions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.execute(select(Subscription).where(Subscription.user_id == user.id)
                      .order_by(Subscription.id.desc()).limit(20)).scalars().all()
    return {"items": [subscription_dto(db, s) for s in rows]}


@router.post("/subscriptions/{sub_id}/cancel")
def cancel_subscription(sub_id: int, request: Request, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    sub = db.get(Subscription, sub_id)
    if sub is None:
        raise HTTPException(status_code=404, detail="Subscription not found.")
    is_owner = sub.user_id == user.id
    has_perm = "subscription.manage" in user_permission_codenames(db, user)
    if not (is_owner or has_perm):
        raise HTTPException(status_code=403, detail="Not your subscription.")
    if sub.status != "active":
        raise HTTPException(status_code=409, detail=f"Subscription is {sub.status}.")
    sub.status = "cancelled"
    sub.auto_renew = False
    sub.cancelled_at = utcnow()
    db.commit()
    audit(db, user_id=user.id, action="subscription.cancel", entity_type="subscription", entity_id=sub.id,
          detail={"by_owner": is_owner}, ip_address=client_ip(request))
    db.commit()
    return subscription_dto(db, sub)


# ---------------------------------------------------------------- checkout
@router.post("/checkout", status_code=201)
def checkout(body: CheckoutIn, request: Request, db: Session = Depends(get_db),
             user: User = Depends(get_current_user)):
    # ---- idempotency: replay returns the original transaction ----
    existing = db.execute(select(Transaction).where(Transaction.idempotency_key == body.idempotency_key)).scalars().first()
    if existing is not None:
        if existing.user_id not in (user.id, None):
            raise HTTPException(status_code=409, detail="Idempotency key already used by another account.")
        return {"replay": True, "reference": existing.reference, "status": existing.status,
                "amount_minor": existing.amount_minor, "currency": existing.currency}

    provider = _get_provider(db, body.provider_key)
    adapter = _adapter_for(db, provider)

    amount = 0
    package_id = None
    content_id = None
    if body.kind == "subscription":
        if body.package_id is None:
            raise HTTPException(status_code=422, detail="package_id required for subscription checkout.")
        pkg = db.get(Package, body.package_id)
        if pkg is None or not pkg.is_active:
            raise HTTPException(status_code=404, detail="Package not found or inactive.")
        amount, package_id = pkg.price_minor, pkg.id
    elif body.kind == "ppv":
        if body.content_id is None:
            raise HTTPException(status_code=422, detail="content_id required for pay-per-view checkout.")
        item = db.get(ContentItem, body.content_id)
        if item is None or item.status != "published":
            raise HTTPException(status_code=404, detail="Item not found.")
        if item.access_type != "ppv":
            raise HTTPException(status_code=409, detail="Item is not pay-per-view.")
        if not entitlements.rights_active(entitlements.get_rights(db, item.id)):
            raise HTTPException(status_code=409, detail="Item is not rights-cleared for sale.")
        if item.ppv_price_minor is None:
            raise HTTPException(status_code=409, detail="PPV price not configured for this item.")
        amount, content_id = item.ppv_price_minor, item.id
    else:  # institutional
        if body.org_id is None:
            raise HTTPException(status_code=422, detail="org_id required for institutional checkout.")
        raise HTTPException(status_code=422,
                            detail="Institutional checkout is settled by finance via POST /billing/institutional with a recorded payment reference.")

    if amount <= 0 and body.kind != "subscription":
        raise HTTPException(status_code=422, detail="Invalid amount.")

    reference = f"TXN{utcnow():%y%m%d}{uuid.uuid4().hex[:10].upper()}"
    tx = Transaction(reference=reference, user_id=user.id, kind=body.kind, package_id=package_id,
                     content_id=content_id, amount_minor=amount, currency="TZS", status="initiated",
                     provider_key=provider.key, idempotency_key=body.idempotency_key,
                     meta={"payer": body.payer})
    db.add(tx)
    db.flush()

    try:
        instruction = adapter.initiate(PaymentIntent(
            reference=reference, amount_minor=amount, currency=tx.currency, kind=body.kind,
            payer=body.payer, meta={"user_id": user.id}))
    except AdapterNotConfigured as exc:
        tx.status = "failed"
        tx.failure_reason = str(exc)[:500]
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc))

    tx.provider_ref = instruction.provider_ref
    tx.meta = {**(tx.meta or {}), "instructions": instruction.instructions}
    db.commit()
    audit(db, user_id=user.id, action="billing.checkout", entity_type="transaction", entity_id=tx.id,
          detail={"reference": reference, "kind": body.kind, "amount_minor": amount, "provider": provider.key},
          ip_address=client_ip(request))
    db.commit()
    return {"replay": False, "reference": reference, "status": tx.status, "amount_minor": amount,
            "currency": tx.currency, "provider": provider.key, "instructions": instruction.instructions}


# ---------------------------------------------------------------- transactions & refunds
@router.get("/transactions")
def list_transactions(kind: str = "", status_filter: str = "", user_id: int | None = None,
                      page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                      db: Session = Depends(get_db), user: User = Depends(require_permission("transaction.view"))):
    stmt = select(Transaction)
    if kind:
        stmt = stmt.where(Transaction.kind == kind)
    if status_filter:
        stmt = stmt.where(Transaction.status == status_filter)
    if user_id:
        stmt = stmt.where(Transaction.user_id == user_id)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(Transaction.id.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    summary_rows = db.execute(select(Transaction.status, func.count(Transaction.id), func.coalesce(func.sum(Transaction.amount_minor), 0))
                              .group_by(Transaction.status)).all()
    return {"items": [_tx_dto(t) for t in rows], "page": page, "page_size": page_size, "total": total,
            "pages": (total + page_size - 1) // page_size,
            "status_summary": {s: {"count": c, "amount_minor": a} for s, c, a in summary_rows}}


def _tx_dto(t: Transaction) -> dict:
    return {"reference": t.reference, "kind": t.kind, "status": t.status, "amount_minor": t.amount_minor,
            "currency": t.currency, "provider": t.provider_key, "provider_ref": t.provider_ref,
            "user_id": t.user_id, "package_id": t.package_id, "content_id": t.content_id,
            "failure_reason": t.failure_reason, "created_at": t.created_at.isoformat(),
            "succeeded_at": t.succeeded_at.isoformat() if t.succeeded_at else None}


@router.get("/transactions/me")
def my_transactions(kind: str = "", status_filter: str = "",
                    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                    db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Own transaction history (viewer-scoped; staff use /transactions)."""
    stmt = select(Transaction).where(Transaction.user_id == user.id)
    if kind:
        stmt = stmt.where(Transaction.kind == kind)
    if status_filter:
        stmt = stmt.where(Transaction.status == status_filter)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(Transaction.id.desc()).offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {"items": [_tx_dto(t) for t in rows], "page": page, "page_size": page_size, "total": total,
            "pages": (total + page_size - 1) // page_size}


@router.get("/transactions/{reference}")
def transaction_detail(reference: str, db: Session = Depends(get_db), user: User = Depends(require_permission("transaction.view"))):
    tx = db.execute(select(Transaction).where(Transaction.reference == reference)).scalars().first()
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return _tx_dto(tx) | {"meta": tx.meta, "idempotency_key": tx.idempotency_key}


@router.post("/transactions/{reference}/refund")
def refund(reference: str, body: RefundIn, request: Request, db: Session = Depends(get_db),
           user: User = Depends(require_permission("refund.process"))):
    tx = db.execute(select(Transaction).where(Transaction.reference == reference)).scalars().first()
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    if tx.status != "succeeded":
        raise HTTPException(status_code=409, detail=f"Only succeeded transactions can be refunded (status: {tx.status}).")
    provider = _get_provider(db, tx.provider_key)
    adapter = _adapter_for(db, provider)
    try:
        result = adapter.refund(tx.provider_ref, tx.amount_minor, body.reason)
    except AdapterNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    tx.status = "refunded"
    tx.meta = {**(tx.meta or {}), "refund": result}
    # reverse entitlements
    if tx.kind == "subscription" and tx.user_id:
        for sub in db.execute(select(Subscription).where(Subscription.user_id == tx.user_id,
                                                         Subscription.status == "active",
                                                         Subscription.last_transaction_ref == tx.reference)).scalars():
            sub.status = "cancelled"
            sub.cancelled_at = utcnow()
    if tx.kind == "ppv" and tx.user_id and tx.content_id:
        purchase = db.execute(select(Purchase).where(Purchase.user_id == tx.user_id,
                                                     Purchase.content_id == tx.content_id)).scalars().first()
        if purchase:
            purchase.revoked_at = utcnow()
    db.commit()
    audit(db, user_id=user.id, action="billing.refund", entity_type="transaction", entity_id=tx.id,
          detail={"reference": reference, "amount_minor": tx.amount_minor, "refund": result},
          ip_address=client_ip(request))
    db.commit()
    return _tx_dto(tx)


@router.get("/reconciliation")
def reconciliation(db: Session = Depends(get_db), _u: User = Depends(require_permission("transaction.view"))):
    """Operational reconciliation view: stuck payments and fulfilled-but-unentitled rows."""
    cutoff = utcnow() - dt.timedelta(hours=24)
    stuck = db.execute(select(Transaction).where(Transaction.status.in_(("initiated", "pending")),
                                                 Transaction.created_at < cutoff).limit(100)).scalars().all()
    orphans = []
    for tx in db.execute(select(Transaction).where(Transaction.status == "succeeded", Transaction.kind == "ppv")).scalars():
        if tx.user_id and tx.content_id:
            p = db.execute(select(Purchase).where(Purchase.user_id == tx.user_id, Purchase.content_id == tx.content_id)).scalars().first()
            if p is None or p.revoked_at is not None:
                orphans.append(tx.reference)
    return {"stuck_transactions": [_tx_dto(t) for t in stuck], "ppv_without_entitlement": orphans}


# ---------------------------------------------------------------- institutional (finance-settled)
@router.post("/institutional", status_code=201)
def institutional_activate(body: InstitutionalIn, request: Request, db: Session = Depends(get_db),
                           user: User = Depends(require_permission("subscription.manage"))):
    org = db.get(Org, body.org_id)
    pkg = db.get(Package, body.package_id)
    if org is None or pkg is None:
        raise HTTPException(status_code=404, detail="Org or package not found.")
    reference = f"TXN{utcnow():%y%m%d}{uuid.uuid4().hex[:10].upper()}"
    tx = Transaction(reference=reference, org_id=org.id, kind="institutional", package_id=pkg.id,
                     amount_minor=body.amount_minor, currency="TZS", status="succeeded",
                     provider_key="manual_reconciliation", provider_ref=body.payment_reference,
                     idempotency_key=f"inst-{body.org_id}-{body.payment_reference}"[:80],
                     succeeded_at=utcnow(), meta={"notes": body.notes, "months": body.months,
                                                  "settled_by": user.id})
    db.add(tx)
    db.flush()
    sub = Subscription(user_id=None, org_id=org.id, package_id=pkg.id, status="active",
                       started_at=utcnow(), expires_at=utcnow() + dt.timedelta(days=30 * body.months),
                       auto_renew=False, last_transaction_ref=reference)
    db.add(sub)
    db.commit()
    audit(db, user_id=user.id, action="billing.institutional_activate", entity_type="org", entity_id=org.id,
          detail={"reference": reference, "months": body.months, "payment_reference": body.payment_reference},
          ip_address=client_ip(request))
    db.commit()
    return {"reference": reference, "subscription_id": sub.id, "expires_at": sub.expires_at.isoformat()}
