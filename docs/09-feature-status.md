# TBC MAX — Feature Status Matrix

Living document. **Implemented** = code exists · **Tested** = automated test covers it · **Pending** = scheduled, not started/blocked on internal work · **Blocked** = waiting on external input (credentials, feeds, approvals). Nothing is marked complete without passing tests.

> Last updated: Phase 1–4 delivery — backend green (79 tests), public platform + staff portal live, Part O documentation set complete.

## Backend API (`backend/`)

| Feature | Implemented | Tested | Status |
|---|---|---|---|
| FastAPI app, OpenAPI, health endpoint | ✅ | ✅ (smoke) | Done |
| Config via environment (12-factor, no secrets in repo) | ✅ | ✅ | Done |
| SQLAlchemy models (full Phase 1–2 schema) | ✅ | via API tests | Done |
| Alembic migrations | ✅ | (initial revision) | Done |
| bcrypt auth, JWT access + revocable refresh sessions | ✅ | ✅ `test_auth.py` | Done |
| Registration (Public Viewer) + rate-limited login | ✅ | ✅ | Done |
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
| Media probe/transcode/HLS jobs (durable DB queue, retries, blocked state) | ✅ (ffmpeg adapter) | ✅ (queue logic; ffmpeg-dependent paths skipped when binary absent) | Done* |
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
| Channels & radio source management (offline until authorised feed) | ✅ | ✅ | Done |
| EPG / schedule entries / now playing | ✅ | ✅ | Done |
| Dashboard KPIs from real recorded data only | ✅ | ✅ `test_dashboard.py` | Done |
| Live TV/Radio HLS origination | ❌ | — | **Blocked: TBC feed availability (Phase 5)** |
| MFA (TOTP) enforcement for privileged roles | ❌ (flag reserved) | — | Pending (Phase 6 gate) |
| Redis cache layer | ❌ (in-process + DB) | — | Pending (Phase 6 scale gate) |

## Frontend — `web/` (public platform) — Vite + React 18 + TS, strict mode, builds clean

| Feature | Status |
|---|---|
| Design system (original TBC MAX identity: deep navy/charcoal/gold, tokens, components) | Done |
| Home: hero banner + all spec shelves (featured, continue watching, trending, most watched, recently added, originals, historical, recommended, live now, radio featured, premium exclusives, sponsored) | Done (shelves wired to API; continue-watching/recommended personalise when signed in) |
| Category browse + search with filters | Done |
| Detail page (metadata, cast, rating, access reason, seasons/episodes, related, share, favourite, subtitles, rights summary) | Done |
| Watch page (signed playback token request, server-side entitlement gate, session start/stop analytics, graceful lock notices) | Done |
| Live TV & Radio pages (status chips, feed-gated player, schedules, audio bitrates) | Done |
| Premium page (package cards, sandbox checkout flow) | Done |
| Account (favourites, history, subscriptions with cancel) | Done |
| Login / registration with validation + token refresh store | Done |
| Swahili / English toggle (Swahili default) | Done |
| HLS.js video player + audio quality selector | Pending (Phase 3 — native `<video>` placeholder wired) |
| Smart TV applications | Pending (future; platform is device-ready per spec) |

## Frontend — `admin/` (staff portal: archive + business modules) — RBAC-gated navigation, builds clean

| Feature | Status |
|---|---|
| Staff-only login (is_staff gate; viewers redirected to public app) | Done |
| Dashboard KPIs (real recorded data only) | Done |
| Content catalogue + full publication workflow UI (stage buttons per permission, rights modal) | Done |
| Collections, rights editor | Done (basic) / Pending (full Part-E field set) |
| Users, roles, suspension, one-time-password staff creation | Done |
| Packages, transactions, refunds | Done (list/actions) / Pending (checkout reconciliation UI depth) |
| Reconciliation view (stuck payments, TVOD without entitlement) | Done |
| Advertising campaigns | Pending UI (API done) |
| Channels & feed activation (check-feed, activate/deactivate, source-management guidance) | Done |
| Audit log viewer (append-only, detail expansion) | Done |
| Digitisation & media upload UI | Pending (API done) — Phase 2 |
| Licensing / institutional UI | Pending (API done) |

## Documentation (`docs/`)

| Deliverable (spec Part O) | Status |
|---|---|
| 1. Source code | Done (this repo) |
| 2. System architecture document | Done — `03` |
| 3. Architecture diagrams | Done (Mermaid in `03`) |
| 4. Database ERD | Done — `04` (+ live schema from models) |
| 5. API documentation | Done — `05` + auto OpenAPI `/docs` |
| 6. Security architecture | Done — `11-security-architecture.md` |
| 7. Data governance documentation | Done — `12-data-governance-privacy.md` (+ `04` §3) |
| 8. Deployment instructions | Done — `13-deployment-guide.md` + root `README.md` |
| 9. Government hosting requirements | Done — `14-government-hosting-requirements.md` (+ `08`) |
| 10. Environment configuration template | Done — `15-environment-configuration.md` + `.env.example` files |
| 11. Backup & DR manual | Done — `16-backup-dr-manual.md` |
| 12. Administrator manual | Done — `18-admin-manual.md` |
| 13. Archive staff manual | Done — `19-archive-manual.md` |
| 14. Content publishing manual | Done — `20-publishing-manual.md` |
| 15. Viewer user guide | Done — `21-viewer-manual.md` |
| 16. Payment integration documentation | Done — `22-payment-integration-guide.md` + `backend/app/payments/README.md` |
| 17. Infrastructure capacity plan | Done — `17-infrastructure-capacity-plan.md` |
| 18. Automated test reports | Done — `23-test-reports.md`; CI wiring Phase 6 |
| 19. Operational monitoring guide | Done — `24-monitoring-guide.md` |
| 20. e-GA compliance mapping | Done — `08-ega-compliance-checklist.md` |

## Blocked register (external inputs required — never fabricate these)

| Blocker | Needed from | Affects |
|---|---|---|
| M-Pesa / Airtel Money / Mixx by Yas / HaloPesa / bank gateway credentials + sandbox accounts | TBC Finance + providers | Live payments (R-02) |
| e-GA hosting approval + approved repo/deployment environment | TBC Infra / e-GA | Production deploy |
| Authorised live TV/radio feed endpoints & encoder details | TBC Broadcast Ops | Live TV/Radio (Phase 5) |
| Ad server / SSAI provider selection & approval | TBC Commercial | Advertising live ops |
| MinIO cluster sizing & storage design approval | TBC Infra | Production media storage |
| Historical rights determinations for archive items | TBC Rights Office | Archive publication |
