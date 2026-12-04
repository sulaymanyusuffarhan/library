# TBC MAX — Payment Integration Guide (adapter layer)

## Architecture

```
billing router ──► app.payments.get_adapter(key) ──► PaymentAdapter
                                                        ├── sandbox      (ships, operational in dev/staging)
                                                        ├── mpesa         (stub — pending certification)
                                                        ├── airtel_money  (stub — pending certification)
                                                        ├── mixx_by_yas   (stub — pending certification)
                                                        ├── halopesa      (stub — pending certification)
                                                        ├── bank_gateway  (stub — pending certification)
                                                        └── card_processor(stub — approval + certification)
```

All adapters implement `initiate / verify_callback / refund` (`base.py`).
The billing service is provider-agnostic: transactions, idempotency,
reconciliation, refunds and entitlement activation do not change per provider.

## Guarantees

- **No raw card data** is stored or transited. Card adapters must use
  provider-hosted fields/redirects; only tokenised references are persisted.
- **Idempotency**: every checkout requires an `Idempotency-Key`; replays return
  the original transaction. Provider callbacks are idempotent on `provider_ref`
  (unique index + status guard) — duplicate callbacks never double-activate.
- **Callback verification**: each adapter signature-verifies provider callbacks;
  unverified callbacks are rejected and logged.
- **No invented credentials**: real adapters raise `AdapterNotConfigured` with
  the exact missing environment variables until certified.

## Activating a real provider (checklist)

1. Sign the provider agreement; obtain sandbox credentials.
2. Set the adapter's env vars (see `stubs.py` `*_ENV` lists) via the approved
   secret store — never in the repository.
3. Complete the e-GA data-location assessment for the provider (spec Part B.3).
4. Implement the provider's REST details inside the stub class:
   - `initiate`: STK push / wallet debit request / hosted checkout redirect.
   - `verify_callback`: signature validation per provider docs (e.g. M-Pesa
     BodySuma), amount reconciliation against the transaction.
   - `refund`: reversal API + reconciliation record.
5. Run the sandbox certification suite (checkout, success, failure, timeout,
   duplicate callback, refund) and record evidence in `docs/09-feature-status.md`.
6. Flip `PaymentProvider.is_sandbox=False` in the admin configuration UI only
   after production sign-off.

## Sandbox protocol (for frontend development today)

- `POST /api/v1/billing/checkout` → transaction + `instructions.simulate_endpoint`.
- `POST /api/v1/payments/simulate/{reference}` with `{"outcome": "succeeded"|"failed"}`
  (dev/staging only; disabled when `APP_ENV=production`).
- Or call `POST /api/v1/payments/callback/sandbox` directly with
  `{"provider_ref": "SBX-...", "status": "succeeded", "amount_minor": ...}`
  (optionally signed with `X-Sandbox-Signature`).
