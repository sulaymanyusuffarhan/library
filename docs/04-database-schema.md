# TBC MAX — Database Schema & ERD

**Source of truth:** SQLAlchemy models in `backend/app/models.py`; migrations via Alembic in `backend/alembic/`.
**RDBMS:** PostgreSQL 16 (production) · SQLite (dev/test). All money stored as integer TZS minor units where applicable + ISO currency code; all timestamps UTC.

## 1. Core ERD (Phase 1–6 scope)

```mermaid
erDiagram
    USER ||--o{ USER_ROLE : has
    ROLE ||--o{ USER_ROLE : grants
    ROLE ||--o{ ROLE_PERMISSION : has
    PERMISSION ||--o{ ROLE_PERMISSION : defines
    USER ||--o{ AUTH_SESSION : "refresh tokens"
    USER ||--o| MFA_CREDENTIAL : "TOTP staff MFA"
    USER ||--o{ DEVICE : owns
    USER ||--o{ FAVOURITE : marks
    USER ||--o{ VIEWING_HISTORY : watches
    USER ||--o{ PLAYBACK_SESSION : plays
    USER ||--o{ SUBSCRIPTION : holds
    USER ||--o{ TRANSACTION : pays
    USER ||--o{ PURCHASE : buys
    PACKAGE ||--o{ SUBSCRIPTION : priced_as
    CONTENT_ITEM ||--o{ SEASON : "has (series)"
    SEASON ||--o{ EPISODE : contains
    CONTENT_ITEM ||--o{ EPISODE : "series root"
    CONTENT_ITEM ||--o{ CONTENT_CONTRIBUTOR : credits
    CONTRIBUTOR ||--o{ CONTENT_CONTRIBUTOR : appears_in
    CONTENT_ITEM ||--o{ RIGHT_RECORD : "rights of"
    CONTENT_ITEM ||--o{ PUBLICATION_APPROVAL : "workflow of"
    CONTENT_ITEM ||--o{ MEDIA_ASSET : "has files"
    CONTENT_ITEM ||--o{ SUBTITLES : subtitled
    CONTENT_ITEM ||--o{ PURCHASE : sold_as
    MEDIA_ASSET ||--o{ RENDITION : generates
    MEDIA_ASSET ||--o{ PRESERVATION_EVENT : "integrity/migration"
    MEDIA_ASSET ||--o{ TRANSCODE_JOB : processed_by
    COLLECTION ||--o{ CONTENT_ITEM : groups
    CHANNEL ||--o{ SCHEDULE_ENTRY : "EPG of"
    CHANNEL ||--o{ CHANNEL_HEALTH_CHECK : monitored_by
    ADVERTISER ||--o{ CAMPAIGN : funds
    CAMPAIGN ||--o{ AD_CREATIVE : serves
    TRANSACTION ||--o| PURCHASE : fulfils
    ORG ||--o{ ORG_MEMBER : employs
    ORG ||--o{ SUBSCRIPTION : "institutional"
```

## 2. Table catalogue

### Identity & access
| Table | Purpose | Key columns / notes |
|---|---|---|
| `users` | Accounts | email (unique), full_name, password_hash (bcrypt), is_active (suspension), is_staff, mfa_enabled, last_login_at, date_of_birth, mobile, profile_pin_hash |
| `roles` | System/configurable roles | name unique (15 system roles seeded) |
| `permissions` | Permission codenames | codename unique, e.g. `content.publish`, `rights.manage`, `refund.process` |
| `role_permissions`, `user_roles` | Joins | composite PKs, cascade deletes |
| `auth_sessions` | Refresh-token sessions | jti unique, user_id, expires_at, revoked_at, ip, user_agent — enables revocation & session monitoring |
| `devices` | Device registry for limits | user_id, fingerprint, platform, last_seen_at |
| `mfa_credentials` | TOTP enrolment for staff | user_id unique, secret (opaque), enabled, enrolled_at, last_used_at |
| `audit_logs` | Append-only admin trail | user_id, action, entity_type, entity_id, detail (JSON), ip_address, created_at |

### Catalogue & archive
| Table | Purpose | Key columns / notes |
|---|---|---|
| `collections` | Archive collections | code unique, name, historical_period, department, provenance |
| `content_items` | Everything playable/listenable | slug unique, title, title_sw, alternative_title, synopsis(_sw), category, year, duration_seconds, language, genres, content_rating, access_type (`free`/`premium`/`ppv`), status (workflow), published_at, collection_id, flags: is_tbc_original, is_featured |
| `seasons` / `episodes` | Series structure | season_number, episode_number, per-episode status |
| `contributors` / `content_contributors` | People | name, role_type (cast/director/presenter/...), credit |
| `categories`, `languages` | Taxonomies | seeded, extensible |
| `subtitles` | Subtitle tracks | language, kind, asset_id |
| `media_assets` | Files (master/derivative/artifact) | kind, storage_class, object_key, bucket, size_bytes, sha256, mime, duration/width/height, codec_json, is_master, uploaded_by |
| `renditions` | HLS/ABR outputs | asset_id, profile, hls_master_path, bitrate, resolution |
| `transcode_jobs` | Durable job queue | asset_id, profile, status (queued/running/succeeded/failed/blocked), attempts, max_attempts, run_after, error |
| `preservation_events` | Integrity/migration/restoration | asset_id, event_type, detail, performed_by, performed_at |
| `digitisation_records` | Physical media ingest | asset_id, physical_format, condition, operator, equipment, digitised_at, qc_report_ref, preservation_location |
| `right_records` | Rights status per content | owner, status (`tbc_owned`/`licensed`/`third_party`/`public_domain_verified`/`restricted`/`under_review`/`unknown`), territory, licence_start/end, permitted_use, commercial_use, notes |
| `takedown_requests` | Takedown workflow | content_id, requester, reason, status, handled_by |
| `publication_approvals` | Workflow decisions | content_id, stage, decision, reviewer_id, comment |

### Live
| Table | Purpose |
|---|---|
| `channels` | TBC 1, TBC 2, TBC Safari, TBC Taifa, Bongo FM, TBC International; slug, kind, logo_url, hls_url (nullable), stream_status (`offline`/`online`/`error`), audio_bitrates — **activated only when an authorised feed exists and passes a check** |
| `schedule_entries` | EPG / now playing | channel_id, title, description, start_at, end_at; mutations audited; overlapping blocks rejected |
| `channel_health_checks` | Append-only feed monitoring | channel_id, status, reason, latency_ms, http_status, checked_by, checked_at |

### Commercial
| Table | Purpose |
|---|---|
| `packages` | code, name, price (integer minor units), currency, billing_cycle, device_limit, entitlements (JSON: max access_type), is_active |
| `subscriptions` | user/org_id, package_id, status, started/expires/cancelled, auto_renew |
| `transactions` | reference unique, idempotency_key unique, provider, provider_ref, kind, amount_minor, currency, status (`initiated`/`pending`/`succeeded`/`failed`/`refunded`), meta JSON — **no card data** |
| `payment_providers` | adapter_key, is_sandbox, config JSON (non-secret), is_active |
| `purchases` | TVOD entitlement: user, content, transaction, access_expires_at |
| `advertisers`, `campaigns`, `ad_creatives` | Campaigns: placement, budget, schedule, targeting; counters impressions/clicks/completions |
| `license_contracts` | Historical/footage licensing: licensee, scope, territory, duration, amount, status, payment tracking |
| `orgs`, `org_members` | Institutional accounts |

### Engagement & analytics
| Table | Purpose |
|---|---|
| `favourites`, `viewing_history` | Per-user; history stores position_seconds (continue watching) |
| `playback_sessions` | content/channel, device, quality, started/last_heartbeat/ended, errors, rebuffer_seconds — feeds analytics, billing reconciliation and 90-second live concurrency |

## 3. Data governance

| Class | Examples | Retention | Deletion policy |
|---|---|---|---|
| Personal (minimal) | user email, name, history, devices | Account lifetime + 12 months post-deletion request | Hard delete on request; anonymise analytics aggregates |
| Financial | transactions, refunds | 7 years (statutory) | Immutable; reversal via refund records only |
| Archive/preservation | masters, metadata, rights | Permanent (national heritage) | Never deleted; access-controlled |
| Audit | audit_logs | 7 years | Append-only; no updates |
| Operational | jobs, sessions, temp | 90 days / ephemeral | Automated lifecycle cleanup |

**Ownership:** TBC owns all data. **Classification:** public / internal / confidential / restricted (archive masters). **Principle:** collect the minimum personal data necessary; viewing history is confidential and never exposed to staff without `analytics.view_person` permission (not granted to any role by default).

## 4. Indexing & integrity notes

- Indexes: `content_items(status, category)`, `content_items(published_at desc)`, `right_records(content_id, status)`, `transactions(user_id, status)`, `transactions(provider_ref)`, `viewing_history(user_id, updated_at desc)`, `audit_logs(user_id, created_at)`, unique constraints on slugs, references, idempotency keys.
- Referential integrity: FKs with `ON DELETE RESTRICT` on financial/archive chains, `CASCADE` only on pure joins.
- Money: integer minor units (TZS has no subunit in practice; stored ×100 headroom for cent-capable currencies).
