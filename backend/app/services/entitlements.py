"""Server-side entitlement & access evaluation (spec Part D.6).

Rules — enforced in the API layer, never by hiding buttons:
1. Public visibility requires status='published' AND an active permitted rights record.
2. access_type 'free'    -> anyone (anonymous included) may play published items.
3. access_type 'premium' -> active subscription whose package entitlements include 'premium'.
4. access_type 'ppv'     -> non-expired, non-revoked purchase.
5. Device limits: registered devices per user may not exceed the minimum
   device_limit across the user's active packages (default DEVICE_LIMIT_DEFAULT).
6. Playback authorisation uses signed, time-limited tokens (security.py).
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (PUBLIC_VISIBLE_RIGHTS, ContentItem, Device, Package, Purchase,
                      RightRecord, Subscription, utcnow)


def rights_active(right: RightRecord | None, now: dt.datetime | None = None) -> bool:
    """A rights record permits public streaming when status is permitted and the
    licence window (if any) covers now. Unknown/under_review/restricted/third-party
    never permit publication — historical material is NOT assumed copyright-free."""
    if right is None:
        return False
    if right.status not in PUBLIC_VISIBLE_RIGHTS:
        return False
    now = now or utcnow()
    if right.licence_end is not None and right.licence_end < now:
        return False
    if right.licence_start is not None and right.licence_start > now:
        return False
    return True


def get_rights(db: Session, content_id: int) -> RightRecord | None:
    return db.execute(select(RightRecord).where(RightRecord.content_id == content_id)).scalars().first()


def active_subscription(db: Session, user_id: int, now: dt.datetime | None = None) -> Subscription | None:
    now = now or utcnow()
    return db.execute(
        select(Subscription)
        .where(Subscription.user_id == user_id, Subscription.status == "active", Subscription.expires_at > now)
        .order_by(Subscription.expires_at.desc())
    ).scalars().first()


def active_purchase(db: Session, user_id: int, content_id: int, now: dt.datetime | None = None) -> Purchase | None:
    now = now or utcnow()
    return db.execute(
        select(Purchase).where(
            Purchase.user_id == user_id, Purchase.content_id == content_id,
            Purchase.revoked_at.is_(None),
            (Purchase.access_expires_at.is_(None)) | (Purchase.access_expires_at > now),
        )
    ).scalars().first()


def device_limit_for(db: Session, user_id: int) -> int:
    """Minimum device_limit across active subscriptions; default otherwise."""
    settings = get_settings()
    subs = db.execute(
        select(Subscription).where(Subscription.user_id == user_id, Subscription.status == "active", Subscription.expires_at > utcnow())
    ).scalars().all()
    limits = [s.package.device_limit for s in subs if s.package is not None]
    return min(limits) if limits else settings.DEVICE_LIMIT_DEFAULT


def device_count(db: Session, user_id: int) -> int:
    return db.execute(select(func.count(Device.id)).where(Device.user_id == user_id)).scalar_one()


def evaluate_access(db: Session, item: ContentItem, user_id: int | None) -> dict:
    """Return {can_play, reason, detail}. reason codes are stable for the UI."""
    if item.status != "published":
        return {"can_play": False, "reason": "not_published", "detail": "Item is not published."}
    if not rights_active(get_rights(db, item.id)):
        return {"can_play": False, "reason": "rights_restricted", "detail": "Rights are not cleared for public access."}
    if item.access_type == "free":
        return {"can_play": True, "reason": "free", "detail": "Free with advertising."}
    if user_id is None:
        if item.access_type == "premium":
            return {"can_play": False, "reason": "requires_premium", "detail": "Sign in with an active premium subscription."}
        return {"can_play": False, "reason": "requires_purchase", "detail": "Purchase required to watch."}

    if item.access_type == "premium":
        sub = active_subscription(db, user_id)
        if sub is None:
            return {"can_play": False, "reason": "requires_premium", "detail": "An active subscription is required."}
        entitlements = (sub.package.entitlements or {}) if sub.package else {}
        allowed = entitlements.get("access_types", ["free", "premium"])
        if "premium" not in allowed:
            return {"can_play": False, "reason": "requires_premium", "detail": "Your package does not include premium content."}
        if device_count(db, user_id) > device_limit_for(db, user_id):
            return {"can_play": False, "reason": "device_limit", "detail": "Device limit reached for your package."}
        return {"can_play": True, "reason": "subscription_active", "detail": f"Included in {sub.package.name}." if sub.package else "Subscription active."}

    # ppv
    purchase = active_purchase(db, user_id, item.id)
    if purchase is None:
        return {"can_play": False, "reason": "requires_purchase", "detail": "This item is pay-per-view."}
    return {"can_play": True, "reason": "purchase_valid", "detail": "Purchase active."}
