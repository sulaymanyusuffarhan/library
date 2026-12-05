"""Sandbox payment adapter — deterministic test double for the full lifecycle.

Purpose: exercise checkout → instruction → callback → activation → refund and
all failure/replay paths in development, staging and CI **without** touching a
real provider. Disabled automatically when APP_ENV=production (billing router
refuses the provider key in production unless a real, approved adapter is
configured).

Sandbox callback protocol (documented for integrators replacing it):
    POST body: {"provider_ref": "SBX-...", "status": "succeeded"|"failed", "amount_minor": int}
    Optional HMAC signature header `X-Sandbox-Signature` = HMAC_SHA256(secret, provider_ref + status)
    where secret = SHA-256 of the app SECRET_KEY (sandbox only).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac

from ..config import get_settings
from .base import CallbackVerification, PaymentAdapter, PaymentInstruction, PaymentIntent


class SandboxAdapter(PaymentAdapter):
    key = "sandbox"
    is_sandbox = True

    def _secret(self) -> bytes:
        return hashlib.sha256(get_settings().SECRET_KEY.encode()).digest()

    def initiate(self, intent: PaymentIntent) -> PaymentInstruction:
        provider_ref = f"SBX-{intent.reference}"
        return PaymentInstruction(
            provider_key=self.key,
            reference=intent.reference,
            provider_ref=provider_ref,
            instructions={
                "mode": "sandbox",
                "simulate_endpoint": f"/api/v1/payments/simulate/{intent.reference}",
                "amount_minor": intent.amount_minor,
                "currency": intent.currency,
                "note": "Sandbox only — no real money moves. In production this adapter must be replaced by an approved provider adapter.",
            },
            expires_at=dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=30),
        )

    def verify_callback(self, payload: dict, headers: dict | None = None) -> CallbackVerification:
        provider_ref = str(payload.get("provider_ref", ""))
        status = str(payload.get("status", ""))
        if not provider_ref.startswith("SBX-") or status not in ("succeeded", "failed"):
            return CallbackVerification(valid=False, reason="malformed sandbox callback", raw=payload)
        sig = (headers or {}).get("x-sandbox-signature")
        if sig:
            expected = hmac.new(self._secret(), (provider_ref + status).encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, sig):
                return CallbackVerification(valid=False, reason="bad signature", provider_ref=provider_ref, raw=payload)
        amount = payload.get("amount_minor")
        return CallbackVerification(valid=True, provider_ref=provider_ref, status=status,
                                    amount_minor=int(amount) if amount is not None else None, raw=payload)

    def refund(self, provider_ref: str, amount_minor: int, reason: str = "") -> dict:
        return {"refunded": True, "provider_ref": provider_ref, "amount_minor": amount_minor,
                "refund_ref": f"SBXR-{provider_ref.removeprefix('SBX-')[:24]}", "mode": "sandbox"}
