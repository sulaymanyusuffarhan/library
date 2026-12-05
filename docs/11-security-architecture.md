# 11 — Security Architecture

## Trust boundaries

1. **Internet → edge** (production: e-GA-approved hosting inside Tanzania; TLS terminated at the approved
   ingress; HSTS enforced).
2. **Edge → API** — the FastAPI app is the only backend surface; SPA apps are static and hold no secrets.
3. **API → database / object storage / payment providers** — outbound allow-listed; payment callbacks arrive
   on a dedicated, signature-verified endpoint.
4. **Staff boundary** — the public platform and staff portal are distinct applications; the staff portal
   requires `is_staff` and per-action permissions, not merely "logged in".

## Authentication

| Control | Implementation |
|---|---|
| Password hashing | bcrypt, cost 12 (`app/security.py`) |
| Password policy | Minimum 10 chars, letters + numbers (register/validation layer) |
| Access tokens | JWT, ~30 min TTL, signed with `SECRET_KEY` |
| Refresh tokens | Opaque, hashed at rest (`refresh_sessions`), rotation on use, revocation on logout/suspension |
| Logout | Revokes the refresh session server-side (tested) |
| Rate limiting | Login/refresh/callback endpoints via `RateLimiter` (`app/rbac.py`) |
| MFA | Staff TOTP enforced at login (enrollment/challenge before any session is issued); identity interface designed for Keycloak/OIDC federation (ADR-005) |

## Authorisation (RBAC)

- 35 permissions × 15 roles defined in `app/rbac.py`; permissions checked **per endpoint** via
  `require_permission(...)`; staff portal routes additionally gate on `is_staff`.
- Least privilege: `public_viewer` and `premium_subscriber` hold **no staff permissions**; role assignment
  itself is restricted and audited.
- Denials return 403 with the error envelope; unpublished content returns **404** (no existence leak).

## Playback security (revenue protection)

- `POST /playback/token` evaluates, server-side: publication status + rights gate → access type →
  entitlement (active subscription covering `access_type`, or live TVOD purchase) → device limit.
- The token is **HMAC-signed** (`PLAYBACK_SECRET`), time-limited, and bound to user + device + content +
  asset (`claims["cid"]`); media serving verifies it on every request.
- Device limits: minimum `device_limit` across active subscriptions; concurrent sessions beyond the limit
  are rejected at token issue.
- The frontend cannot grant itself access — hiding a button is a UX affordance, never a control.

## Media integrity

- SHA-256 checksum computed at ingest (streamed hash, no double-read); recorded on `media_assets`.
- Masters are immutable: `DELETE /media/assets/{id}` refuses masters and `masters/preservation/backups`
  (409); `GET /media/public/{asset_id}` 404s for those storage classes.
- Transcode is idempotent by `(asset, profile)`; profile heights above source height are rejected
  (no-upscaling policy).

## Payment security

- Provider callbacks are only accepted for transactions in a payable state, verified (signature where the
  provider supports it, amount match mandatory), and idempotent — replayed callbacks return
  `{"duplicate": true}`; amount mismatch fails the transaction and writes an audit entry.
- Raw card data is never stored (adapter surface does not accept PANs); sandbox providers are refused in
  production.
- Settlement is the only path to entitlement — no client-side path can mark a transaction succeeded.

## Data protection

- Viewing history is personal-class data: visible only to its owner; staff analytics are aggregate only.
- Financial records: 7-year retention, immutable, refund-based corrections.
- Audit logs: append-only, 7-year retention; no API path exists to modify/delete them.
- Secrets: environment variables or approved secret store only; `.env` is gitignored; seeds carry a
  production guard.

## Transport & headers

Security middleware in `app/main.py` sets hardened response headers; CORS is an explicit origin allow-list;
production disables interactive API docs (`docs_url=None`).

## Threat notes

| Threat | Mitigation |
|---|---|
| Credential stuffing | Rate limiting + bcrypt cost 12 + revocable sessions |
| Token replay | Short TTL, device binding, refresh rotation |
| Payment callback forgery | Signature verification, amount match, idempotency keys, state machine |
| Existence probing of unpublished content | 404 not 403 for non-public content |
| Insider tampering with financials | Append-only transactions, refund-only corrections, 7y audit log |
| Feed spoofing of live channels | HTTP(S) probe only, no userinfo, before `online`; every probe persisted to `channel_health_checks`; URL change resets status to offline; public hides HLS URLs until healthy |


## Phase 5/6 additions

- Staff MFA: `mfa_credentials` (opaque TOTP secret, `enabled` false until confirmed), login never issues tokens to staff roles pending enrolment/challenge.
- Metrics endpoint: `/metrics` disabled without `METRICS_TOKEN`, constant-time token comparison, exports counters only (app info, DB up, channel status counts, active live sessions); never viewer data or secrets.
- Feed probe: scheme/host validation, userinfo rejected, evidence stored; monitoring must treat repeated `error` as an incident, not as automatic recovery.
- Dependency evidence: bandit 0 high/medium; pip-audit clean; npm audit 0 vulnerabilities (Vite 8.4.1); remaining low findings documented.
- This is a development-stack assessment, not an ASVS sign-off; see docs/25 and docs/28.
