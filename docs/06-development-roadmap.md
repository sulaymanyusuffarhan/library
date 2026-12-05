# TBC MAX — Development Roadmap

Phase completion rule: **a phase is not complete until its acceptance tests pass** (see `docs/09` feature-status matrix for live status).

## PHASE 1 — Foundation ◀ current
- [x] Repository structure (monorepo: backend, web, admin, docs)
- [x] Development environment (venv, .env templates, seed script, Compose-ready config)
- [x] Database schema + migrations (SQLAlchemy models, Alembic)
- [x] Identity & access control (JWT + sessions, 15 roles, ~40 permissions, RBAC enforcement)
- [x] Design system (tokens, dark-cinematic theme, reusable components — Sw/En)
- [x] Public homepage (shelves, hero, search, detail pages, watch page skeleton)
- [x] Admin portal (dashboard KPIs from real data, content + workflow, users, audit)
- [x] Initial content catalogue (synthetic dev fixtures only; publish workflow enforced)
- **Gate:** pytest suite green; restricted content unreachable via direct API; audit trail written.

## PHASE 2 — Digital Archive
- [ ] Audio/video ingestion hardening (magic-byte validation, malware-scan hook)
- [ ] Full metadata capture (all Part E fields) + Sw/En metadata editor UI
- [ ] Collections provenance UI
- [ ] Rights management UI (territory, periods, permitted uses, takedowns)
- [ ] Digitisation workflow UI (operator, equipment, condition, QC reports)
- [ ] Preservation masters: object-lock bucket, multiple copies, scheduled integrity jobs
- [x] (partial, Phase 1) Workflow engine + rights gate in API

## PHASE 3 — Streaming
- [ ] FFmpeg worker: probe, thumbnails, HLS packaging, ABR ladders, retries (adapter present; needs ffmpeg image)
- [ ] Video player (HLS.js) + audio player with quality selection
- [ ] Subtitle ingestion & rendering
- [ ] Waveforms for audio
- [x] (partial) Playback token service, watch history, continue watching, favourites, search API

## PHASE 4 — Commercialisation
- [ ] Subscription lifecycle UI (activate/renew/cancel/expire/refund/reconcile)
- [ ] Payment adapters: M-Pesa, Airtel Money, Mixx by Yas, HaloPesa, bank gateway — **blocked on provider credentials + sandbox certification**
- [x] (partial) Payment abstraction layer + sandbox adapter + checkout/callback/idempotency/refund API + tests
- [ ] Advertising: campaign scheduler UI, SSAI adapter, real ad-server integration (approval-gated)
- [x] (partial) Ad campaign/creative/event-tracking API + reports
- [ ] TVOD event windows UI, institutional accounts, licensing contracts UI
- [ ] Revenue reports (finance views)

## PHASE 5 — Live Broadcasting
- [x] Channel source management UI (staff portal; feeds remain offline until authorised + probed)
- [x] EPG editor + overlap rejection + now playing
- [x] Public TV Guide page (time-axis grid; dev fixture listings)
- [x] Viewer account area (profile details, devices, own transactions, app settings, profile PIN)
- [x] Persistent feed health checks (`channel_health_checks`) + 90-second heartbeat live concurrency
- [x] Live HLS.js player (error recovery, native fallback) and radio `<audio>` mode — pending live verification with authorised feeds
- [ ] Live HLS ingest/origins with approved feeds — **blocked on TBC Broadcast Ops authorised feed inventory**
- [x] Live status monitoring: `/metrics` (token-gated), staff health panel, probes never flip offline/error feeds online
- **Phase 5 acceptance status: NOT COMPLETE** — implementation and automated tests pass; live acceptance requires authorised feeds and Broadcast Ops sign-off.

## PHASE 6 — Production Readiness
- [x] Security hardening engineering pass (bandit 0 med/high; pip-audit clean; npm audit clean; staff TOTP MFA enforced; metrics endpoint token-gated; SSRF guard for feed probes)
- [ ] Independent security assessment (external pen test, OWASP ASVS sign-off, remediation closure) — **pending TBC InfoSec/assessor**
- [x] Performance smoke testing (`load_test.py`; health 58 rps p95 288 ms; channels 56 rps p95 149 ms) and behavioural concurrency tests — **not a production capacity certification**
- [ ] Production-like capacity ramp (500→10,000 concurrent viewers) on staging infrastructure
- [ ] MinIO production cluster + lifecycle + object-lock; PostgreSQL replica + PITR — **pending TBC Infra**
- [x] Backup restoration rehearsal (SQLite dev DB; SHA-256/integrity verified; production-URL refusal tested) — **pending witnessed production drill**
- [x] Operational monitoring artefacts (`/metrics`, monitoring guide, DR report, admin runbook, deployment approval pack, docs 25–29)
- [x] Documentation set updated for Phases 5–6
- [ ] Deployment approval (signed by TBC executive, Infra, e-GA, Rights Office, Finance, InfoSec) — **not granted; pack ready in docs/28**
- [ ] Keycloak federation decision; Next.js/SSR SEO decision; OpenSearch decision
- **Phase 6 acceptance status: NOT COMPLETE** — deployment approval and production evidence are absent by design.

## Dependency & risk notes
- Payment/live-feed/ad integrations are **blocked on credentials/feeds/approvals**, not on engineering — adapters, sandbox tests and docs ship regardless.
- MinIO/Postgres HA sizing needs infrastructure assessment before Phase 6 gate.
- All environments keep production data out of dev/test; only synthetic fixtures exist in dev.
