# TBC MAX — Feature Status Matrix

Living document. **Implemented** = code exists · **Tested** = automated test covers it · **Pending** = scheduled, not started/blocked on internal work · **Blocked** = waiting on external input (credentials, feeds, approvals). Nothing is marked complete without passing tests.

> Last updated: Phase 5/6 engineering pass — backend green **102 tests**, live broadcast monitoring implemented and tested, backup drill passed, security/dependency scans clean, vite upgraded, frontends build. **Acceptance still pending**: real authorised feeds, production-like load/DR, independent security sign-off, deployment approval. Nothing is production-ready from this sandbox.

## Backend API (`backend/`)

| Feature | Implemented | Tested | Status |
|---|---|---|---|
| FastAPI app, OpenAPI, health endpoint | ✅ | ✅ (smoke) | Done |
| Config via environment (12-factor, no secrets in repo) | ✅ | ✅ | Done |
| SQLAlchemy models (full Phase 1–6 schema) | ✅ | via API tests | Done |
| Alembic migrations | ✅ | `e2cd8372cfa6` initial + `9626619dbf6a` Phase 5 | Done |
| bcrypt auth, JWT access + revocable refresh sessions | ✅ | ✅ `test_auth.py` | Done |
| Registration (Public Viewer) + staff MFA (TOTP) | ✅ | ✅ `test_auth.py`, `test_mfa.py` | Done |
| RBAC: 15 roles, granular permissions, `require_permission` | ✅ | ✅ `test_rbac.py` | Done |
| Account suspension / reactivation | ✅ | ✅ | Done |
| Audit logging on all admin mutations | ✅ | ✅ `test_audit.py` | Done |
| Catalogue CRUD (Sw+En metadata, seasons/episodes, contributors) | ✅ | ✅ | Done |
| Publication workflow (draft→…→approved→published) | ✅ | ✅ `test_rights_publication.py` | Done |
| Rights records + public visibility gate (7 statuses, expiry, takedowns) | ✅ | ✅ | Done |
| Collections (period, department, provenance) | ✅ | ✅ | Done |
| Public shelves (featured/trending/recent/originals/premium/historical/radio) | ✅ | ✅ | Done |
| Search + filters (title, category, year, language, contributor, type) | ✅ | ✅ | Done |
| Favourites, viewing history, continue watching, recommendations | ✅ | ✅ | Done |
| Server-side entitlement checks (free/premium/ppv + device limit) | ✅ | ✅ `test_entitlements.py` | Done |
| Signed time-limited playback tokens | ✅ | ✅ | Done |
| Media ingest: validation, streaming SHA-256, storage classes, immutable masters | ✅ | ✅ `test_media.py` | Done |
| Media probe/transcode/HLS jobs (durable DB queue, retries, failed isolation) | ✅ (ffmpeg adapter) | ✅ (queue logic; ffmpeg-dependent paths skipped when binary absent) | Done* |
| Integrity verification + preservation events | ✅ | ✅ | Done |
| Digitisation records (physical media, QC) | ✅ | ✅ | Done |
| Packages, subscriptions lifecycle | ✅ | ✅ `test_billing.py` | Done |
| Checkout + payment callbacks + idempotency + refunds + reconciliation view | ✅ | ✅ (duplicate-callback & replay tests) | Done |
| Sandbox payment adapter (full lifecycle double) | ✅ | ✅ | Done |
| M-Pesa / Airtel / Mixx / HaloPesa / bank / card adapters | ❌ (interfaces + config slots only) | — | **Blocked: provider credentials + sandbox certification + approval** |
| Advertising: advertisers, campaigns, creatives, event tracking, reports | ✅ | ✅ `test_ads.py` | Done |
| SSAI / ad-server integration adapter | ❌ (interface defined) | — | **Blocked: ad provider selection + approval** |
| TVOD purchases with access windows | ✅ | ✅ | Done |
| Licensing contracts (historical/commercial footage) | ✅ (API + persistence) | partial | Pending UI |
| Institutional accounts (orgs, members) | ✅ (API + persistence) | partial | Pending UI |
| Channels & feed management + persistent health checks | ✅ | ✅ `test_live_broadcast.py` | Done |
| Public TV Guide (EPG grid, 4h window, now-line, fixtures) | ✅ | ✅ `test_account_area.py` | Done (dev fixtures; production EPG pending TBC listings) |
| EPG / schedule entries / overlap protection / now playing | ✅ | ✅ `test_live_broadcast.py` | Done |
| Live TV/Radio HLS.js players with fatal-error recovery | ✅ | static/contract tests | Pending live verification with authorised feed |
| Live session heartbeats + fresh concurrency monitoring (90 s) | ✅ | ✅ | Done |
| `/metrics` (Prometheus text format; token-gated) | ✅ | ✅ | Done |
| Staff MFA enforcement for privileged roles | ✅ | ✅ `test_mfa.py` | Done |
| Account area (profile DOB/mobile, devices, own transactions, profile PIN) | ✅ | ✅ `test_account_area.py` | Done |
| Backup/restore rehearsal tool | ✅ | ✅ `test_backup_restore.py` | Done (dev rehearsal; production witnessed restore pending) |
| Redis cache layer | ❌ (in-process + DB) | — | Pending (Phase 6 scale gate) |

## Frontend — `web/` (public platform)

| Feature | Status |
|---|---|
| Design system (original TBC MAX identity: deep navy/charcoal/gold, tokens, components) | Done |
| Home: hero banner + all spec shelves wired to API | Done |
| Category browse + search with filters | Done |
| Detail page (bilingual, cast, rating, rights/access reason, related, subtitles) | Done |
| Watch page (signed playback token, server-side entitlement gate, session analytics) | Done |
| Live TV & Radio pages (status chips, feed-gated HLS.js player, schedules, audio bitrates) | Done (live verification pending authorised feeds) |
| Premium page (package cards, sandbox checkout flow) | Done |
| Account (favourites, history, subscriptions with cancel) | Done |
| Login / registration with staff MFA enrolment/challenge | Done |
| Swahili / English toggle (Swahili default) | Done |
| HLS.js video player + responsive layout tests | Done (`test:layout`; LAYOUT_E2E=1 browser runner optional) |

## Frontend — `admin/` (staff portal)

| Feature | Status |
|---|---|
| Staff-only login + TOTP enrolment/challenge | Done |
| Dashboard KPIs (real recorded data only) | Done |
| Content catalogue + full publication workflow UI | Done |
| Collections, rights editor | Done (basic) / Pending (full Part-E field set) |
| Users, roles, suspension, one-time-password staff creation | Done |
| Packages, transactions, refunds | Done (list/actions) / Pending (checkout reconciliation UI depth) |
| Reconciliation view | Done |
| Advertising campaigns | Pending UI (API done) |
| Live channels monitoring panel (feed checks, health history, viewers, uptime) | Done |
| EPG create/delete with now-playing preview | Done |
| Public TV Guide page (time-axis grid, now-line, TV/radio pills) | Done |
| Account area (Account Details, Manage Subscription, Transaction History, Manage Devices, App Settings, Help) | Done |
| Linked accounts (Google/Facebook/Apple OAuth) — adapter required | Pending (needs TBC OAuth credentials) |
| Gift subscriptions | Pending (provider + approval) |
| Staff TOTP enrolment/challenge | Done |
| Audit log viewer | Done |
| Digitisation & media upload UI | Pending (API done) |

## Documentation (`docs/`)

| # | Deliverable (Part O) | Status |
|---|---|---|
| 1 | Source code | Done (this repo) |
| 2 | System architecture document | Done — `03` |
| 3 | Architecture diagrams | Done (Mermaid in `03`) |
| 4 | Database ERD | Updated for Phase 5 — `04`, `10` |
| 5 | API documentation | Updated for Phase 5/6 — `05` |
| 6 | Security architecture | Done — `11`; addendum — `25` |
| 7 | Data governance documentation | Done — `12` |
| 8 | Deployment instructions | Done — `13`; approval pack — `28` |
| 9 | Government hosting requirements | Done — `14` |
| 10 | Environment configuration template | Done — `15` |
| 11 | Backup & DR manual | Done — `16`; drill report — `27` |
| 12 | Administrator manual | Done — `18` |
| 13 | Archive staff manual | Done — `19` |
| 14 | Content publishing manual | Done — `20` |
| 15 | Viewer user guide | Done — `21` |
| 16 | Payment integration documentation | Done — `22` |
| 17 | Infrastructure capacity plan | Done — `17`; measured smoke data — `26` |
| 18 | Automated test reports | Updated — `23` |
| 19 | Operational monitoring guide | Done — `24`; live runbook — `29` |
| 20 | e-GA compliance mapping | Done — `08` |

## Blocked register (external inputs required — never fabricate these)

| Blocker | Needed from | Affects |
|---|---|---|
| M-Pesa / Airtel / Mixx / HaloPesa / bank credentials + sandbox accounts | TBC Finance + providers | Live payments (R-02) |
| e-GA hosting approval + approved repo/deployment environment | TBC Infra / e-GA | Production deploy |
| Authorised live TV/radio feed URLs + encoder specs | TBC Broadcast Ops | Live TV/Radio (Phase 5 live verification) |
| Ad server / SSAI provider selection & approval | TBC Commercial | Advertising live ops |
| MinIO cluster sizing & storage approval | TBC Infra | Production media storage |
| Historical rights determinations | TBC Rights Office | Archive publication |
| Independent penetration test + ASVS sign-off | TBC InfoSec / external assessor | Phase 6 security gate |
| Production Redis/CDN/observability credentials | TBC Infra | Phase 6 scale gate |
