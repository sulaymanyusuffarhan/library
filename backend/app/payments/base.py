"""Payment adapter contracts."""
from __future__ import annotations

import datetime as dt
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class AdapterNotConfigured(Exception):
    """Raised when a real provider adapter lacks credentials/certification."""


@dataclass
class PaymentIntent:
    reference: str
    amount_minor: int
    currency: str
    kind: str  # subscription | ppv | institutional | advertising | licensing
    payer: str = ""  # phone/email as required by the provider
    meta: dict = field(default_factory=dict)


@dataclass
class PaymentInstruction:
    """What the client must do to complete payment (USSD push, STK push, redirect...)."""
    provider_key: str
    reference: str
    provider_ref: str
    instructions: dict = field(default_factory=dict)
    expires_at: dt.datetime | None = None


@dataclass
class CallbackVerification:
    """Normalised, signature-verified provider callback."""
    valid: bool
    provider_ref: str = ""
    status: str = ""  # succeeded | failed
    amount_minor: int | None = None
    reason: str = ""
    raw: dict = field(default_factory=dict)


class PaymentAdapter(ABC):
    key: str = "base"
    is_sandbox: bool = False

    def __init__(self, config: dict | None = None):
        self.config = config or {}

    @abstractmethod
    def initiate(self, intent: PaymentIntent) -> PaymentInstruction: ...

    @abstractmethod
    def verify_callback(self, payload: dict, headers: dict | None = None) -> CallbackVerification: ...

    @abstractmethod
    def refund(self, provider_ref: str, amount_minor: int, reason: str = "") -> dict: ...
