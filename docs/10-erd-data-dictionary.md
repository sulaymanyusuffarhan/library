# 10 — ERD & Data Dictionary (extended)

> Canonical schema source: [`backend/app/models.py`](../backend/app/models.py) and the initial Alembic
> migration `e2cd8372cfa6_initial_schema.py`. The Mermaid ERD lives in
> [docs/04-database-schema.md](04-database-schema.md); this document adds the field-level dictionary for
> the highest-value tables and the invariants that code enforces.

## Global conventions

| Convention | Value |
|---|---|
| Timestamps | Naive **UTC** everywhere (`app/models.py::utcnow()`); render with `+00:00` in API JSON |
| Money | Integer **minor units** + ISO currency code (never floats) |
| IDs | Integer PKs; slugs unique per content item |
| Soft-delete | Restricted items are status-flagged, not deleted; `audit_logs` are append-only |
| Retention classes | personal (user-scoped), financial (7y), archive (permanent), audit (7y), operational (90d) |

## `users`

| Column | Type | Notes |
|---|---|---|
| email | String unique | Login identifier; normalised lowercase |
| password_hash | String | bcrypt cost 12; never plaintext, never logged |
| full_name | String | |
| is_active | Bool | Suspension flag; suspended users' refresh sessions are revoked |
| is_staff | Bool | Staff portal admission gate (separate from permissions) |
| last_login_at | DateTime? | |

`user_roles` M2M → `roles` → `role_permissions` → `permissions` (35 permissions × 15 roles).
`refresh_sessions`: hashed tokens, device label, `revoked_at`; rotation on refresh.

## `content_items` (catalogue spine)

| Column | Type | Notes |
|---|---|---|
| slug | String unique | Public URL key |
| title / title_sw / synopsis / synopsis_sw | String/Text | Bilingual metadata (Part: Swahili+English) |
| category | String enum | movie, tv_series, documentary, news, radio_show, archive_clip, music_video… |
| year | Int? | |
| content_rating | String | G, PG, P12, P16, P18 |
| access_type | String | free (AVOD) / premium (SVOD) / ppv (TVOD) |
| ppv_price_minor | Int? | TVOD price in minor units |
| status | String | Publication workflow state machine — see below |
| is_tbc_original | Bool | Powers the TBC Originals shelf |
| availability | String | available / unavailable |
| duration_seconds | Int? | Set by media probe |

**Publication state machine** (enforced in `routers/admin_content.py`, audited per transition):

```
draft → metadata_review → rights_review → technical_review → approved → published
  ↑                          |                 |                |
  └────────── reject/return ←┴─────────────────┴────────────────┘
published → unpublished → (re-submit); published → restricted (takedown)
```

Action permissions: `content.edit` (submit), `content.review` (advance/reject), `content.approve`
(approve), `content.publish` (publish/unpublish), `rights.manage` (restrict). Every transition writes a
`publication_approvals` row + audit entry.

## `rights_records` (rights gate)

| Column | Type | Notes |
|---|---|---|
| content_id | FK unique | One current record per item |
| status | String | tbc_owned, licensed, third_party, public_domain_verified, restricted, under_review, unknown |
| territory | String | e.g. TZ, EAST_AFRICA, WORLDWIDE |
| licence_start / licence_end | Date? | Publication requires window to cover *now* |
| commercially_permitted | Bool | |
| permitted_uses | JSON | e.g. ["streaming","clip"] |
| notes / provenance | Text | Evidence trail for rights reviews |

**Public visibility rule** (entitlements service): `rights.status ∈ PUBLIC_VISIBLE_RIGHTS` ∧ licence window
covers now ∧ item `status='published'`. Failure at any point ⇒ the item is invisible to public queries
(404 on detail, absent from shelves/search).

## `media_assets` & `renditions`

| Column | Type | Notes |
|---|---|---|
| asset.storage_key | String | Root-relative full object key; **always used verbatim, never re-derived** |
| asset.checksum_sha256 | String | Verified at ingest; masters immutable |
| asset.storage_class | String | masters / preservation / derivatives / artifacts / temp / backups |
| rendition (asset, profile) | unique | Idempotent: one rendition per profile per asset |
| rendition.profile | String | hls_1080p, hls_720p, hls_480p, hls_360p, audio_128k, audio_64k |
| rendition.max_height | Int | Guard: source height must be ≥ profile height — **no upscaling** |

Media jobs (`media_jobs`) park as `blocked` when FFmpeg is unavailable (ADR-009) rather than faking success.

## `subscriptions`, `packages`, `purchases`

- `packages`: code, price_minor, billing_cycle (monthly/annual/one_time), device_limit, entitlements JSON.
- `subscriptions`: user ↔ package, `expires_at`, `auto_renew`, `last_transaction_ref`; settlement extends
  expiry (+30d / +365d) idempotently.
- `purchases` (TVOD): `access_expires_at = settlement time + item.ppv_window_hours` (default 72h); refunds set `revoked_at`.
- **Device limits**: entitlement uses the *minimum* `device_limit` across a user's active subscriptions,
  falling back to `DEVICE_LIMIT_DEFAULT`.

## `transactions` (financial spine — append-only semantics)

reference (`TXN{yymmdd}{10hex}`), kind (subscription/ppv/institutional/advertising/licensing), status
(initiated/pending/succeeded/failed/refunded), amount_minor, provider, idempotency_key (unique per user),
`idempotency_replay` detection. Settlement (`routers/payments.py::_settle`) is the **only** path from
money to entitlement; duplicate callbacks return `{"duplicate": true}`; amount mismatch fails the
transaction and audits `payment.amount_mismatch`. Institutional/licensing manual reconciliation uses
`provider_key="manual_reconciliation"`.

## `playback_sessions`, `watch_progress` (personal class)

Session: user, device label, content, started/stopped, position_seconds, completed, error flags.
`watch_progress` backs Continue Watching. **Access rule:** viewers see only their own history; staff can
see *aggregate* analytics but individual histories are restricted (NFR: privacy of viewing habits).

## `channels`

`stream_status` ∈ offline/online/error; **setting `hls_url` resets status to offline**; `POST
/admin/channels/{id}/check-feed` performs a real HEAD probe before any `online` state. No feed is ever assumed.

## `audit_logs` (audit class, append-only, 7y retention)

actor user_id, action (dotted, e.g. `content.publish`, `payment.amount_mismatch`), entity type/id, JSON
detail, IP, timestamp. Covered by tests asserting publish/advance/rights-change/refund/suspend all emit entries.

## Indexing & integrity notes

Unique: `users.email`, `content_items.slug`, `rights_records.content_id`, `renditions.(asset_id, profile)`,
`transactions.(idempotency_key, user_id)`. FK indexes on all FK columns. SQLite (dev/test) runs with
`render_as_batch=True` for migrations; PostgreSQL 16 in production.
