# 22 — Payment Integration Guide

> Rule: **no integration is declared operational without provider credentials and successful sandbox
> testing.** Raw card details are never stored. Financial figures in all systems come only from recorded
> transactions.

## Architecture

A provider-agnostic adapter layer (`backend/app/payments/`) sits between billing and providers:

```
billing/checkout ──▶ Transaction(initiated) ──▶ PaymentAdapter.begin() ──▶ provider redirect/STK push
        ▲                                                              │
        │                                                              ▼
   idempotency keys ◀── webhook/callback ──▶ _settle() ◀── signature verify + amount match
```

- **`PaymentAdapter`** (`base.py`) — interface: `begin`, `verify_callback`, provider metadata.
- **`sandbox`** — fully implemented provider for development/staging: simulates provider flows so the
  entire checkout → callback → settlement → entitlement path is testable without credentials.
  **Refused when `APP_ENV=production`.**
- **Stubs** (`stubs.py`) — `M-Pesa`, `Airtel Money`, `Mixx by Yas`, `HaloPesa`, `bank_gateway`,
  `card_processor`: configuration surfaces that raise `AdapterNotConfigured` until real credentials and
  sandbox certification exist. Each stub documents the environment variables it requires.

## Sandbox flow (works today, no credentials)

1. `POST /api/v1/billing/checkout` with `{kind, package_id|item_id, idempotency_key}` → transaction +
   `reference` (format `TXN{yymmdd}{10 hex}`).
2. `POST /api/v1/payments/simulate/{reference}` `{outcome: "succeeded"|"failed"}` (dev/staging) or an
   external caller posts the sandbox callback:
   `POST /api/v1/payments/sandbox/callback`
   `{"provider_ref": "SBX-…", "status": "succeeded", "amount_minor": 100000}`
   Optional `X-Sandbox-Signature`: HMAC-SHA256(SHA256(SECRET_KEY), provider_ref + status).
3. `_settle()` verifies state + amount, marks `succeeded`, grants entitlement (extend subscription or
   unlock PPV window). Duplicate callbacks return `{"duplicate": true}`; amount mismatch fails the
   transaction and writes an audit entry `payment.amount_mismatch`.

## Activating a real provider (checklist per provider)

| # | Step | Evidence |
|---|---|---|
| 1 | Commercial + regulatory agreement with the provider (Bank of Tanzania context for payment services) | Contract reference in procurement records |
| 2 | Issue provider credentials; store in the approved secret store (env vars listed in `stubs.py`) | Secret store record — never in the repo |
| 3 | Implement the adapter methods against the provider sandbox | Code + sandbox test run |
| 4 | Sandbox certification: full lifecycle (begin → pay → callback → settle; refund; timeout) | Dated sandbox test report |
| 5 | Callback security review (signature algorithm, IP allow-list, replay protection) | Review note |
| 6 | Staging end-to-end with a small real-amount test | Transaction records |
| 7 | Production enablement (remove `sandbox` refusal only via config, never code paths) | Change record |

## Settlement rules (platform invariants)

- **Settlement is the only path from money to entitlement.** No client-side endpoint can mark a
  transaction succeeded.
- Subscription settlement extends `expires_at` (+30 d monthly / +365 d annual) or creates the
  subscription; PPV settlement clears revocation and sets `access_expires_at = now + ppv_window_hours`.
- Idempotency: the same `idempotency_key` per user returns the original response (`{"replay": true}`).
- Refunds: only `succeeded` transactions, `refund.process` permission, reason required; the matching
  entitlement is revoked and the action audited.
- Reconciliation: `GET /billing/reconciliation` surfaces stuck (initiated/pending > 24 h) transactions
  and succeeded TVOD transactions without entitlement — finance resolves these with the provider.

## Provider-specific notes (to be completed at activation)

For each of M-Pesa (Halopesa/Mixx as applicable), Airtel Money, bank gateway and card processing:
API base URLs, authentication scheme, STK-push vs redirect flow, signature algorithm, callback format,
test numbers, fee schedule, settlement/cutoff times, and refund API. **These must be filled from official
provider documentation at activation time — never from memory or guesswork.**

## What is explicitly not built

- No PAN storage, no card-form tokenisation on our servers (providers handle card data).
- No invented provider credentials or endpoints; no claim of live operation without certification.
