# TBC MAX — API Design

**Base path:** `/api/v1` · **Style:** REST + JSON · **Docs:** auto OpenAPI at `/api/v1/openapi.json`, Swagger UI at `/docs` (dev/staging only; disabled in prod by config).
**Auth:** `Authorization: Bearer <access_jwt>` (30-min TTL). Public endpoints marked 🌐. Errors follow RFC-7807-style envelope:

```json
{ "error": { "code": "not_found", "message": "...", "details": {} } }
```

**Pagination:** `?page=1&page_size=20` → `{ "items": [...], "page", "page_size", "total", "pages" }`.
**Versioning:** URL prefix; breaking changes bump `/api/v2`. Deprecations via `Deprecation` header.

## 1. Auth & identity (`/auth`, `/users`)

| Method & path | Access | Purpose |
|---|---|---|
| POST `/auth/register` 🌐 | public | Create Public Viewer account (rate-limited, validated) |
| POST `/auth/login` 🌐 | public | Email+password → access + refresh for viewers; staff roles receive an MFA challenge/enrolment response instead |
| POST `/auth/mfa/challenge` 🌐 | MFA token | Exchange password-verified MFA challenge + TOTP for a session |
| POST `/auth/mfa/enroll` 🌐 | MFA token | Start staff TOTP enrolment (returns otpauth URL) |
| POST `/auth/mfa/enable` 🌐 | MFA token | Confirm TOTP, enable staff MFA, issue session |
| POST `/auth/refresh` 🌐 | refresh token | Rotate refresh, issue new access |
| POST `/auth/logout` | authenticated | Revoke current session |
| GET `/auth/me` | authenticated | Profile, roles, permissions |
| PATCH `/auth/me` | authenticated | Update own profile (name, DOB, mobile, password change) |
| GET `/auth/devices` | authenticated | List own registered devices |
| DELETE `/auth/devices/{id}` | authenticated | Remove own device (audited) |
| POST `/auth/pin` · POST `/auth/pin/verify` · DELETE `/auth/pin` | authenticated | Profile PIN set/verify/remove (bcrypt-hashed) |
| GET `/users` 🛡 `user.view` | staff | Paginated user list w/ filters |
| POST `/users` 🛡 `user.create` | staff | Create staff account (random initial password, must rotate) |
| PATCH `/users/{id}` 🛡 `user.update` | staff | Update profile/flags |
| POST `/users/{id}/suspend` · `/reactivate` 🛡 `user.suspend` | staff | Account suspension (audited) |
| PUT `/users/{id}/roles` 🛡 `role.assign` | Super Admin | Replace role assignments (audited) |

## 2. Public catalogue (`/catalog`) 🌐

| Method & path | Purpose |
|---|---|
| GET `/catalog/shelves/{key}` | Shelf payloads: `featured`, `trending`, `most_watched`, `recently_added`, `tbc_originals`, `historical`, `premium`, `sponsored`, `live_now`, `radio_featured` — **published + rights-active items only** |
| GET `/catalog/items` | Filtered listing: `category, year, language, content_type, q, collection, contributor, channel, sort` |
| GET `/catalog/items/{slug}` | Detail page payload (metadata, contributors, subtitles, related, `access` block) |
| GET `/catalog/search` | Search with filters (title/alt/synopsis/contributor/category/year/language) |
| GET `/catalog/epg?date=YYYY-MM-DD` | Public TV-guide: one day of EPG blocks for every active channel (empty arrays when none recorded) |
| GET `/catalog/collections`, `/collections/{code}` | Public collection browsing |
| GET `/catalog/channels` 🌐 | Live TV/radio listings with status (no feeds ⇒ shown offline) |
| POST `/catalog/favourites` · DELETE `/catalog/favourites/{slug}` 🔒 `favourite` | Favourites |
| GET `/catalog/history` 🔒 | Viewing history (own only) |
| POST `/catalog/history/{slug}/position` 🔒 | Continue-watching position |
| GET `/catalog/continue-watching` 🔒 | Resume shelf |
| GET `/catalog/recommended` 🔒 | Baseline recommendations (category + behaviour) |

### Access model (enforced server-side, never by hiding buttons)
Every item response embeds:
```json
"access": { "can_play": true, "reason": "free" | "subscription_active" | "purchase_valid" | "requires_premium" | "requires_purchase" | "rights_restricted" }
```
`can_play` is computed from: status=published ∧ rights active ∧ (access_type=free ∨ valid subscription entitlement ∨ valid non-expired purchase) ∧ device limit not exceeded.

## 3. Playback authorisation (`/playback`)

| Method & path | Access | Purpose |
|---|---|---|
| POST `/playback/token` 🔒 | user+device | Returns signed, time-limited token `{token, expires_at, playlist_url}` (HMAC-SHA256; binds user, device, asset, exp). Validated by media origin/edge. |
| POST `/playback/session/start` · `/session/{id}/heartbeat` · `/session/{id}/stop` 🔒 | user+device | Playback/live session analytics; heartbeats drive fresh-viewer monitoring |

## 4. Archive & content administration

| Method & path | Permission | Purpose |
|---|---|---|
| GET/POST `/admin/content` | `content.view` / `content.create` | List (any status) / create items |
| PATCH/DELETE `/admin/content/{id}` | `content.edit` / `content.delete` | Update metadata (Sw+En) / soft-delete |
| PUT `/admin/content/{id}/seasons` · episodes | `content.edit` | Series structure |
| POST `/admin/content/{id}/workflow` | `content.review` / `content.approve` | Advance stage: submit, metadata_review, rights_review, technical_review, approve → `approved`; publish requires `content.publish` |
| POST `/admin/content/{id}/unpublish` · `/restrict` | `content.publish` / `rights.manage` | Takedown/restriction (audited) |
| GET/POST `/admin/collections` · PATCH | `collection.manage` | Collection CRUD + provenance |
| GET/PUT `/admin/content/{id}/rights` | `rights.view` / `rights.manage` | Rights record upsert |
| POST `/admin/content/{id}/rights/takedown` | `rights.manage` | Takedown request handling |
| GET `/admin/approvals?content_id=` | `content.view` | Workflow history |

## 5. Media & preservation (`/media`)

| Method & path | Permission | Purpose |
|---|---|---|
| POST `/media/assets` (multipart) | `asset.upload` | Ingest: allowlist validation, streaming SHA-256, storage-class routing; masters immutable |
| GET `/media/assets` · `/{id}` | `asset.view` | Asset registry (filters: kind, class, content) |
| POST `/media/assets/{id}/transcode` | `asset.process` | Enqueue rendition/HLS job (profile param) |
| GET `/media/jobs` · `/jobs/{id}` | `asset.view` | Queue status, attempts, errors |
| POST `/media/assets/{id}/verify-integrity` | `asset.verify` | Re-hash + record PreservationEvent |
| POST `/media/digitisation` | `digitisation.manage` | Register physical media + QC record |

## 6. Commercial (`/billing`, `/payments`, `/ads`, `/licensing`)

| Method & path | Permission | Purpose |
|---|---|---|
| GET `/billing/packages` 🌐 / POST `/billing/packages` 🛡 `package.manage` | | Public package list / admin CRUD (prices configured here — never hardcoded) |
| GET `/billing/subscriptions/me` 🔒 | | Own subscriptions |
| GET `/billing/transactions/me` 🔒 | | Own transaction history (viewer-scoped) |
| POST `/billing/checkout` 🔒 | | Body: `{kind: subscription\|ppv\|institutional, package_id?\|content_id?, idempotency_key}` → transaction + adapter payment instructions. **Idempotent on key.** |
| POST `/payments/callback/{provider}` 🌐* | | Provider callback → adapter verification → transaction state transition (succeeded/failed) → activate subscription or purchase. Signature-verified; idempotent on `provider_ref`. (*reachable only by provider; IP-allowlisted + signed) |
| POST `/payments/simulate/{reference}` 🔒 sandbox-only | | Sandbox adapter test hook (disabled when `APP_ENV=production`) |
| GET `/billing/transactions` 🛡 `transaction.view` · GET `/transactions/{ref}` | | Reconciliation list/detail |
| POST `/billing/transactions/{ref}/refund` 🛡 `refund.process` | | Refund via adapter; audited |
| GET/POST `/ads/advertisers`, `/ads/campaigns`, `/ads/creatives` 🛡 `ad.manage` | | Campaign management |
| POST `/ads/events` 🔒 | | `{campaign_id, event: impression\|click\|completion, session_id?}` server-side tracked |
| GET `/ads/reports` 🛡 `ad.manage` | | Impressions, CTR, completions, spend vs budget |
| GET/POST `/licensing/contracts` 🛡 `licensing.manage` | | Historical/footage licence contracts + payment tracking |

## 7. Analytics & operations

| Method & path | Permission | Purpose |
|---|---|---|
| GET `/admin/dashboard` 🛡 `analytics.view` | | KPIs **computed from real rows only**: users, subscribers, free users, MRR, total/ads/PPV revenue, conversion rate, top programmes, top radio, avg watch time, stream failures, geo distribution, payment success/failure |
| GET `/admin/analytics/viewing` 🛡 `analytics.view` | | Aggregated consumption (no personal histories) |
| GET `/admin/audit-logs` 🛡 `audit.view` | | Filterable audit trail |
| GET `/admin/channels/health` 🛡 `channel.manage` | | Live monitoring: status, 90-second heartbeat viewers, recent checks, availability |
| GET/PATCH/DELETE `/admin/channels/{id}/schedule[/{entry_id}]` 🛡 `channel.manage` | | EPG list/edit/delete; mutations are audited and overlapping blocks are rejected |
| GET `/admin/channels` · POST/PATCH 🛡 `channel.manage` | | Live source management (activate only with authorised feed; every probe persisted) |
| POST `/admin/channels/{id}/check-feed` 🛡 `channel.manage` | | HTTP(S) feed probe; online only after a healthy response |
| POST `/admin/channels/{id}/schedule` 🛡 `channel.manage` | | EPG entries; overlapping blocks rejected |
| GET `/metrics` 🌐* | | Prometheus text format; disabled unless `METRICS_TOKEN`, then Bearer/X-Metrics-Token required |
| GET `/health` 🌐 | | Liveness/readiness (DB, storage, ffmpeg availability) |

## 8. Cross-cutting rules

1. **Publishing gate:** every public query joins `status='published'` ∧ active rights; unpublished/restricted content 404s publicly (no existence leak).
2. **Idempotency:** all mutating payment endpoints require/accept `Idempotency-Key`; replays return the original result.
3. **Audit:** every 🛡 mutating endpoint writes `audit_logs` inside the same DB transaction where possible.
4. **Rate limiting:** per-IP on auth/search/callback; per-user on playback token.
5. **Validation:** Pydantic strict schemas; unknown fields rejected; file uploads: size caps, extension+MIME allowlist, magic-byte sniff, filename sanitisation.
6. **No secrets in responses:** provider configs return non-secret fields only.
