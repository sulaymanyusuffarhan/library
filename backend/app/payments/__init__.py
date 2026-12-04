"""Payment abstraction layer (spec Part D.5, ADR-010).

`get_adapter(key)` resolves an adapter by its registry key. Adapters for real
providers ship as *stubs that refuse to operate* until provider credentials and
sandbox certification exist — we never claim an integration is operational
without evidence, and we never invent credentials.

See README.md in this package for the integration/activation guide.
"""
from .base import (AdapterNotConfigured, CallbackVerification, PaymentAdapter,
                   PaymentInstruction, PaymentIntent)
from .sandbox import SandboxAdapter
from .stubs import (AIRTEL_MONEY_ENV, BANK_GATEWAY_ENV, CARD_PROCESSOR_ENV,
                    HALOPESA_ENV, MIXX_YAS_ENV, MPESA_ENV,
                    AirtelMoneyAdapter, BankGatewayAdapter, CardProcessorAdapter,
                    HaloPesaAdapter, MixxByYasAdapter, MpesaAdapter)

_REGISTRY: dict[str, type[PaymentAdapter]] = {
    "sandbox": SandboxAdapter,
    "mpesa": MpesaAdapter,
    "airtel_money": AirtelMoneyAdapter,
    "mixx_by_yas": MixxByYasAdapter,
    "halopesa": HaloPesaAdapter,
    "bank_gateway": BankGatewayAdapter,
    "card_processor": CardProcessorAdapter,
}

# Environment variables each real adapter requires before it will operate.
PROVIDER_ENV_REQUIREMENTS = {
    "mpesa": MPESA_ENV,
    "airtel_money": AIRTEL_MONEY_ENV,
    "mixx_by_yas": MIXX_YAS_ENV,
    "halopesa": HALOPESA_ENV,
    "bank_gateway": BANK_GATEWAY_ENV,
    "card_processor": CARD_PROCESSOR_ENV,
}


def get_adapter(adapter_key: str, config: dict | None = None) -> PaymentAdapter:
    cls = _REGISTRY.get(adapter_key)
    if cls is None:
        raise KeyError(f"Unknown payment adapter: {adapter_key}")
    return cls(config or {})


def available_adapters() -> list[dict]:
    """Which adapters can operate right now (for the admin configuration UI)."""
    import os
    out = []
    for key in _REGISTRY:
        if key == "sandbox":
            out.append({"key": key, "operational": True, "sandbox": True,
                        "missing_env": [], "note": "Deterministic test double for the full payment lifecycle."})
        else:
            missing = [v for v in PROVIDER_ENV_REQUIREMENTS.get(key, []) if not os.environ.get(v)]
            out.append({"key": key, "operational": not missing, "sandbox": False, "missing_env": missing,
                        "note": "Adapter interface ready; activation requires provider credentials, sandbox certification and e-GA/approved-provider sign-off."})
    return out
