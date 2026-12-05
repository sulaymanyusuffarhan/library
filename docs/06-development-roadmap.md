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
- [ ] Channel source management UI (activate only with authorised feed) — API present
- [ ] EPG editor + now-playing
- [ ] Live HLS ingest/origins with approved feeds — **blocked on TBC feed availability**
- [ ] Live status monitoring + auto-failover messaging

## PHASE 6 — Production Readiness
- [ ] Security assessment (pen test, OWASP ASVS walkthrough), MFA enforcement for privileged roles
- [ ] Performance/load testing → evidence-based capacity figures
- [ ] MinIO production cluster + lifecycle + object-lock; PostgreSQL replica + PITR
- [ ] DR environment + backup restoration test (documented, exercised)
- [ ] Prometheus/Grafana/logging; alerting
- [ ] e-GA deployment approval pack; remaining manuals (admin, archive staff, publishing, viewer guide, payment integration, monitoring guide)
- [ ] Keycloak federation decision; Next.js/SSR SEO decision; OpenSearch decision

## Dependency & risk notes
- Payment/live-feed/ad integrations are **blocked on credentials/feeds/approvals**, not on engineering — adapters, sandbox tests and docs ship regardless.
- MinIO/Postgres HA sizing needs infrastructure assessment before Phase 6 gate.
- All environments keep production data out of dev/test; only synthetic fixtures exist in dev.
