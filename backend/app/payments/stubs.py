"""Real-provider adapter templates.

Each class below is an **integration-ready skeleton**: the interface, the
required environment variables and the activation checklist are defined, but
the classes deliberately raise AdapterNotConfigured until ALL of the following
are true (spec: never claim an integration is operational without valid
provider credentials and successful sandbox testing):

  1. Provider business agreement + sandbox credentials issued to TBC.
  2. Required environment variables present (never hardcoded, never committed).
  3. e-GA / data-location assessment approved for the provider.
  4. Sandbox certification tests executed and evidence recorded in docs/09.

Card data: raw card details are NEVER stored or transited by this platform.
Card adapters must use provider-hosted fields/redirects (tokenised references only).
"""
from __future__ import annotations

import os

from .base import AdapterNotConfigured, CallbackVerification, PaymentAdapter, PaymentInstruction, PaymentIntent

MPESA_ENV = ["MPESA_CONSUMER_KEY", "MPESA_CONSUMER_SECRET", "MPESA_SHORTCODE", "MPESA_PASSKEY", "MPESA_ENVIRONMENT"]
AIRTEL_MONEY_ENV = ["AIRTEL_MONEY_CLIENT_ID", "AIRTEL_MONEY_CLIENT_SECRET", "AIRTEL_MONEY_ENVIRONMENT"]
MIXX_YAS_ENV = ["MIXX_BY_YAS_API_KEY", "MIXX_BY_YAS_MERCHANT_CODE"]
HALOPESA_ENV = ["HALOPESA_MERCHANT_ID", "HALOPESA_API_KEY"]
BANK_GATEWAY_ENV = ["BANK_GATEWAY_MERCHANT_ID", "BANK_GATEWAY_API_KEY", "BANK_GATEWAY_BASE_URL"]
CARD_PROCESSOR_ENV = ["CARD_PROCESSOR_PUBLISHABLE_KEY", "CARD_PROCESSOR_SECRET_KEY"]


def _require(env_vars: list[str], provider: str) -> None:
    missing = [v for v in env_vars if not os.environ.get(v)]
    if missing:
        raise AdapterNotConfigured(
            f"{provider} adapter is not operational. Missing environment configuration: {', '.join(missing)}. "
            "Activation requires provider credentials, sandbox certification and approval (see app/payments/README.md)."
        )


class MpesaAdapter(PaymentAdapter):
    key = "mpesa"

    def initiate(self, intent: PaymentIntent) -> PaymentInstruction:
        _require(MPESA_ENV, "M-Pesa (Daraja STK Push)")
        raise AdapterNotConfigured("M-Pesa STK Push implementation pending certification. "
                                   "Required: STK push initiation, callback URL registration, C2B reconciliation.")

    def verify_callback(self, payload: dict, headers: dict | None = None) -> CallbackVerification:
        _require(MPESA_ENV, "M-Pesa")
        raise AdapterNotConfigured("M-Pesa callback verification (BodySuma security) pending certification.")

    def refund(self, provider_ref: str, amount_minor: int, reason: str = "") -> dict:
        _require(MPESA_ENV, "M-Pesa")
        raise AdapterNotConfigured("M-Pesa reversals pending certification.")


class AirtelMoneyAdapter(PaymentAdapter):
    key = "airtel_money"

    def initiate(self, intent: PaymentIntent) -> PaymentInstruction:
        _require(AIRTEL_MONEY_ENV, "Airtel Money")
        raise AdapterNotConfigured("Airtel Money implementation pending certification.")

    def verify_callback(self, payload: dict, headers: dict | None = None) -> CallbackVerification:
        _require(AIRTEL_MONEY_ENV, "Airtel Money")
        raise AdapterNotConfigured("Airtel Money callback verification pending certification.")

    def refund(self, provider_ref: str, amount_minor: int, reason: str = "") -> dict:
        _require(AIRTEL_MONEY_ENV, "Airtel Money")
        raise AdapterNotConfigured("Airtel Money reversals pending certification.")


class MixxByYasAdapter(PaymentAdapter):
    key = "mixx_by_yas"

    def initiate(self, intent: PaymentIntent) -> PaymentInstruction:
        _require(MIXX_YAS_ENV, "Mixx by Yas")
        raise AdapterNotConfigured("Mixx by Yas implementation pending certification.")

    def verify_callback(self, payload: dict, headers: dict | None = None) -> CallbackVerification:
        _require(MIXX_YAS_ENV, "Mixx by Yas")
        raise AdapterNotConfigured("Mixx by Yas callback verification pending certification.")

    def refund(self, provider_ref: str, amount_minor: int, reason: str = "") -> dict:
        _require(MIXX_YAS_ENV, "Mixx by Yas")
        raise AdapterNotConfigured("Mixx by Yas reversals pending certification.")


class HaloPesaAdapter(PaymentAdapter):
    key = "halopesa"

    def initiate(self, intent: PaymentIntent) -> PaymentInstruction:
        _require(HALOPESA_ENV, "HaloPesa")
        raise AdapterNotConfigured("HaloPesa implementation pending certification.")

    def verify_callback(self, payload: dict, headers: dict | None = None) -> CallbackVerification:
        _require(HALOPESA_ENV, "HaloPesa")
        raise AdapterNotConfigured("HaloPesa callback verification pending certification.")

    def refund(self, provider_ref: str, amount_minor: int, reason: str = "") -> dict:
        _require(HALOPESA_ENV, "HaloPesa")
        raise AdapterNotConfigured("HaloPesa reversals pending certification.")


class BankGatewayAdapter(PaymentAdapter):
    key = "bank_gateway"

    def initiate(self, intent: PaymentIntent) -> PaymentInstruction:
        _require(BANK_GATEWAY_ENV, "Approved bank payment gateway")
        raise AdapterNotConfigured("Bank gateway implementation pending certification and approval.")

    def verify_callback(self, payload: dict, headers: dict | None = None) -> CallbackVerification:
        _require(BANK_GATEWAY_ENV, "Approved bank payment gateway")
        raise AdapterNotConfigured("Bank gateway callback verification pending certification.")

    def refund(self, provider_ref: str, amount_minor: int, reason: str = "") -> dict:
        _require(BANK_GATEWAY_ENV, "Approved bank payment gateway")
        raise AdapterNotConfigured("Bank gateway reversals pending certification.")


class CardProcessorAdapter(PaymentAdapter):
    """International card processing — only where approved (spec Part D.5).

    Must use provider-hosted checkout/fields; this platform never sees,
    transits or stores raw card numbers (PCI-DSS scope avoidance).
    """
    key = "card_processor"

    def initiate(self, intent: PaymentIntent) -> PaymentInstruction:
        _require(CARD_PROCESSOR_ENV, "International card processor")
        raise AdapterNotConfigured("Card processing requires approval (data-location assessment) and certification. "
                                   "Raw card data is never stored by TBC MAX.")

    def verify_callback(self, payload: dict, headers: dict | None = None) -> CallbackVerification:
        _require(CARD_PROCESSOR_ENV, "International card processor")
        raise AdapterNotConfigured("Card webhook verification pending certification.")

    def refund(self, provider_ref: str, amount_minor: int, reason: str = "") -> dict:
        _require(CARD_PROCESSOR_ENV, "International card processor")
        raise AdapterNotConfigured("Card refunds pending certification.")
