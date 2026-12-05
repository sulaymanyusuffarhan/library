# 13 — Deployment Guide

> Environments are separate and hosted in Tanzania: development, staging, production, plus a secondary
> disaster-recovery environment (in-country). Government-approved repositories and deployment environments
> only (Part B/G).

## Environments

| Environment | Purpose | Data |
|---|---|---|
| development | Local builds, tests | Synthetic dev seed only (`scripts/seed.py` has a production guard) |
| staging | Pre-release verification, payment sandbox certification | Masked/anonymised copies of production data with approval |
| production | Public platform, staff portal, API | Real |
| DR (in-country) | Failover target | Replicated (see [docs/16](16-backup-dr-manual.md)) |

## Components to deploy

1. **PostgreSQL 16** (primary; streaming replica or PITR to DR).
2. **Object storage** — MinIO or e-GA-approved in-country object storage for `masters/preservation/derivatives/artifacts/temp/backups`.
3. **FFmpeg worker node(s)** — media ingestion/transcoding (separate from API nodes under load).
4. **Backend API** — `uvicorn app.main:app` behind a reverse proxy; `WORKER_ENABLED=true` on one node if
   using the built-in durable job queue, otherwise a dedicated worker process.
5. **Static SPAs** — `web/dist` and `admin/dist` served by the edge (nginx/Caddy or approved equivalent).
6. **CDN** (optional) — must be e-GA-approved and in-country; HLS segment delivery only. Never required.

## Build & release

```bash
# Backend
python -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && alembic upgrade head        # single schema path; never hand-edit

# Frontends
cd web && npm ci && npm run build          # dist/
cd admin && npm ci && npm run build        # dist/
```

Release steps:
1. Tag the release in the approved repository; CI runs the backend suite + frontend builds.
2. Apply migrations (`alembic upgrade head`) — expand/contract, backward compatible with the running version.
3. Deploy backend, then static frontends; keep the previous release one rollback-step back.
4. Smoke: `/api/v1/health`, login as a service account, one shelf fetch, one playback token (staging).
5. Record the deployment in the audit log.

## Configuration

All secrets via environment (`.env` or approved secret store) — see
[docs/15](15-environment-configuration.md). **Production requirements:**

- `APP_ENV=production` (disables docs, refuses sandbox payments, blocks seeding)
- `SECRET_KEY`, `PLAYBACK_SECRET` — ≥32 chars, unique per environment
- `DATABASE_URL` → PostgreSQL 16
- `STORAGE_BACKEND=s3` with in-country endpoint
- TLS at the edge; HSTS; CORS allow-list only for the two SPA origins

## Rollback

- Backend: redeploy previous tag; migrations must be backward-compatible (expand/contract) so the old
  binary still runs.
- Frontends: redeploy previous static build (purely additive releases).
- Database: never roll back data; forward-fix. Restores are a DR event ([docs/16](16-backup-dr-manual.md)).

## Phase gates

Per [docs/06](06-development-roadmap.md), no phase is "complete" until its acceptance tests pass in the
target environment. Phase 6 (production readiness) requires: load tests, restore drills witnessed in
production, staff MFA rollout verification, e-GA evidence collection, independent security assessment, and
the signed deployment approval pack ([docs/28](28-production-deployment-approval-pack.md)).

Do not deploy from this repository's development state. `APP_ENV=production` prerequisites (HTTPS-only
origins, PostgreSQL, object storage, secret store, observability, feeds, payments) are enumerated in docs/15 and docs/28; the `production_preflight.py` tool can check the local technical prerequisites but cannot grant approval.
