"""Provider payment callbacks and the sandbox simulation hook.

Callback processing is the single funnel through which money becomes
entitlement:
- adapter signature verification (never trust raw payloads),
- idempotent on provider_ref + transaction status (duplicate callbacks are
  accepted and no-op'd, never double-activating),
- amount reconciliation against the recorded transaction,
- full audit trail.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import get_settings
from ..db import get_db
from ..deps import client_ip, get_current_user
from ..models import ContentItem, Package, PaymentProvider, Purchase, Subscription, Transaction, User, utcnow
from ..payments import get_adapter
from ..payments.base import AdapterNotConfigured, CallbackVerification

router = APIRouter(prefix="/payments", tags=["payments"])


class SimulateIn(BaseModel):
    outcome: str = Field(pattern=r"^(succeeded|failed)$")
    amount_minor: int | None = None


def _settle(db: Session, tx: Transaction, verification: CallbackVerification, actor: str = "callback") -> dict:
    """Apply a verified callback result to a transaction. Idempotent."""
    if tx.status in ("succeeded", "refunded"):
        return {"reference": tx.reference, "status": tx.status, "duplicate": True}
    if tx.status == "failed":
        tx.status = "succeeded" if verification.status == "succeeded" else tx.status
        # a failed tx can still be rescued by a verified success callback
    if verification.status == "failed":
        tx.status = "failed"
        tx.failure_reason = verification.reason or "provider reported failure"
        db.commit()
        audit(db, user_id=tx.user_id, action="payment.failed", entity_type="transaction", entity_id=tx.id,
              detail={"reference": tx.reference, "reason": tx.failure_reason}, ip_address="")
        return {"reference": tx.reference, "status": tx.status, "duplicate": False}

    # succeeded — reconcile amount when the provider reports one
    if verification.amount_minor is not None and verification.amount_minor != tx.amount_minor:
        tx.status = "failed"
        tx.failure_reason = f"amount mismatch: expected {tx.amount_minor}, provider reported {verification.amount_minor}"
        db.commit()
        audit(db, user_id=tx.user_id, action="payment.amount_mismatch", entity_type="transaction", entity_id=tx.id,
              detail={"expected": tx.amount_minor, "reported": verification.amount_minor}, ip_address="")
        return {"reference": tx.reference, "status": tx.status, "duplicate": False}

    tx.status = "succeeded"
    tx.succeeded_at = utcnow()
    activation = {}

    if tx.kind == "subscription" and tx.package_id:
        pkg = db.get(Package, tx.package_id)
        days = 365 if (pkg and pkg.billing_cycle == "annual") else 30
        now = utcnow()
        sub = db.execute(select(Subscription).where(
            Subscription.user_id == tx.user_id, Subscription.package_id == tx.package_id,
            Subscription.status == "active", Subscription.expires_at > now)).scalars().first()
        if sub is not None:
            sub.expires_at = sub.expires_at + dt.timedelta(days=days)  # renewal extends
            activation = {"subscription_id": sub.id, "renewed": True, "expires_at": sub.expires_at.isoformat()}
        else:
            sub = Subscription(user_id=tx.user_id, package_id=tx.package_id, status="active",
                               started_at=now, expires_at=now + dt.timedelta(days=days),
                               last_transaction_ref=tx.reference)
            db.add(sub)
            db.flush()
            activation = {"subscription_id": sub.id, "renewed": False, "expires_at": sub.expires_at.isoformat()}
        sub.last_transaction_ref = tx.reference

    if tx.kind == "ppv" and tx.user_id and tx.content_id:
        item = db.get(ContentItem, tx.content_id)
        window = dt.timedelta(hours=item.ppv_window_hours if item else get_settings().DEFAULT_PPV_WINDOW_HOURS)
        purchase = db.execute(select(Purchase).where(Purchase.user_id == tx.user_id,
                                                     Purchase.content_id == tx.content_id)).scalars().first()
        if purchase is None:
            purchase = Purchase(user_id=tx.user_id, content_id=tx.content_id, transaction_ref=tx.reference)
            db.add(purchase)
        purchase.transaction_ref = tx.reference
        purchase.revoked_at = None
        purchase.access_expires_at = utcnow() + window
        activation = {"purchase_id": purchase.id, "access_expires_at": purchase.access_expires_at.isoformat()}

    db.commit()
    audit(db, user_id=tx.user_id, action="payment.succeeded", entity_type="transaction", entity_id=tx.id,
          detail={"reference": tx.reference, "amount_minor": tx.amount_minor, "activation": activation, "via": actor},
          ip_address="")
    return {"reference": tx.reference, "status": "succeeded", "duplicate": False, "activation": activation}


@router.post("/callback/{provider_key}")
async def payment_callback(provider_key: str, request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    headers = {k.lower(): v for k, v in request.headers.items()}

    provider = db.execute(select(PaymentProvider).where(PaymentProvider.key == provider_key)).scalars().first()
    if provider is None or not provider.is_active:
        raise HTTPException(status_code=404, detail="Unknown or disabled provider.")
    if provider.is_sandbox and get_settings().is_production:
        raise HTTPException(status_code=403, detail="Sandbox provider disabled in production.")
    try:
        adapter = get_adapter(provider.adapter_key, provider.config)
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown adapter.")

    try:
        verification = adapter.verify_callback(payload if isinstance(payload, dict) else {}, headers)
    except AdapterNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    if not verification.valid:
        audit(db, user_id=None, action="payment.callback_rejected", entity_type="payment",
              detail={"provider": provider_key, "reason": verification.reason, "payload_keys": list(payload)[:10] if isinstance(payload, dict) else []},
              ip_address=client_ip(request))
        db.commit()
        raise HTTPException(status_code=400, detail="Callback verification failed.")

    tx = db.execute(select(Transaction).where(Transaction.provider_ref == verification.provider_ref)).scalars().first()
    if tx is None:
        audit(db, user_id=None, action="payment.callback_unknown_ref", entity_type="payment",
              detail={"provider": provider_key, "provider_ref": verification.provider_ref}, ip_address=client_ip(request))
        db.commit()
        raise HTTPException(status_code=404, detail="No transaction for this provider reference.")

    result = _settle(db, tx, verification, actor="callback")
    return result


@router.post("/simulate/{reference}")
def simulate(reference: str, body: SimulateIn, request: Request, db: Session = Depends(get_db),
             user: User = Depends(get_current_user)):
    """Sandbox-only test hook: settle a transaction as if the provider called back.

    Disabled in production. Requires authentication and ownership of the
    transaction (finance staff may simulate any transaction)."""
    if get_settings().is_production:
        raise HTTPException(status_code=403, detail="Simulation is disabled in production.")
    tx = db.execute(select(Transaction).where(Transaction.reference == reference)).scalars().first()
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    from ..deps import user_permission_codenames
    if tx.user_id != user.id and "transaction.view" not in user_permission_codenames(db, user):
        raise HTTPException(status_code=403, detail="Not your transaction.")
    if tx.provider_key != "sandbox":
        raise HTTPException(status_code=409, detail="Simulation only works for sandbox transactions.")

    verification = CallbackVerification(valid=True, provider_ref=tx.provider_ref, status=body.outcome,
                                        amount_minor=body.amount_minor if body.amount_minor is not None else tx.amount_minor)
    result = _settle(db, tx, verification, actor="simulate")
    audit(db, user_id=user.id, action="payment.simulated", entity_type="transaction", entity_id=tx.id,
          detail={"reference": reference, "outcome": body.outcome}, ip_address=client_ip(request))
    db.commit()
    return result
