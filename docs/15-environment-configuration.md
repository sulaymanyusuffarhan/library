# 15 — Environment Configuration Reference

Template: [`backend/.env.example`](../backend/.env.example). Copy to `.env` — never commit real values.
Every secret comes from the environment or an approved secret store; the seed script and production guards
refuse unsafe configurations.

## Core

| Variable | Example | Notes |
|---|---|---|
| `APP_ENV` | `development` / `staging` / `production` | `production` disables Swagger, refuses sandbox payments, blocks seeding |
| `SECRET_KEY` | `python -c "import secrets;print(secrets.token_urlsafe(48))"` | ≥32 chars, unique per environment; JWT signing |
| `DATABASE_URL` | `postgresql+psycopg://tbcmax:…@db:5432/tbcmax` | SQLite only for dev/test |
| `CORS_ORIGINS` | `https://max.tbc.co.tz` | Explicit allow-list of SPA origins |

## Storage

| Variable | Notes |
|---|---|
| `STORAGE_BACKEND` | `local` (dev) or `s3` (MinIO/in-country object storage in production) |
| `STORAGE_DIR` | Local storage root |
| `S3_ENDPOINT_URL` | In-country endpoint; never a foreign SaaS URL |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` | Object storage credentials |
| `S3_REGION` | As configured by the provider |
| `S3_BUCKET_MASTERS` | Immutable masters (object-lock where available) |
| `S3_BUCKET_PRESERVATION` | Preservation copies — separate from access copies |
| `S3_BUCKET_DERIVATIVES` | HLS/DASH renditions, thumbnails |
| `S3_BUCKET_ARTIFACTS` | Probe reports, checksum manifests |
| `S3_BUCKET_TEMP` | Staging area during ingest |
| `S3_BUCKET_BACKUPS` | Encrypted backups (see [docs/16](16-backup-dr-manual.md)) |

## Auth & playback

| Variable | Default | Notes |
|---|---|---|
| `ACCESS_TOKEN_TTL_MINUTES` | 30 | Short-lived JWTs |
| `REFRESH_TOKEN_TTL_DAYS` | 7 | Hashed at rest, rotated |
| `PLAYBACK_SECRET` | — | **Required in production**; HMAC key for signed playback tokens |
| `MFA_ENFORCE_FOR_PRIVILEGED` | `true` | Staff TOTP enrolment/challenge before sessions; never disable in production |
| `METRICS_TOKEN` | — | Optional; when set, enables `/metrics` behind Bearer/X-Metrics-Token auth; leave blank to disable |

## Media & jobs

| Variable | Notes |
|---|---|
| `MAX_UPLOAD_MB` | Upload cap (default 2048) |
| `FFMPEG_PATH` / `FFPROBE_PATH` | Binaries; when absent, media jobs park `blocked` (no fake success) |
| `WORKER_ENABLED` | Durable DB-backed job queue on this node |
| `WORKER_INTERVAL_SECONDS` | Poll interval |

## Business rules

| Variable | Default | Notes |
|---|---|---|
| `DEFAULT_PPV_WINDOW_HOURS` | 72 | TVOD access window after settlement |
| `DEVICE_LIMIT_DEFAULT` | 3 | Used when a user has no explicit package limit |

## Payment providers (only when formally approved)

Provider adapters activate **only** when their required env vars exist; otherwise the API returns 503 for
that provider and the stub adapter raises `AdapterNotConfigured`. Required variable names per provider are
documented in [`backend/app/payments/stubs.py`](../backend/app/payments/stubs.py) and
[`backend/app/payments/README.md`](../backend/app/payments/README.md). **Never invent or hardcode
credentials; never claim an integration is operational without sandbox certification.**

## Sandbox callback

Development/staging only: `POST /api/v1/payments/sandbox/callback` with
`{"provider_ref": "SBX-…", "status": "succeeded"|"failed", "amount_minor": int}` and optional
`X-Sandbox-Signature` = HMAC-SHA256(SHA256(SECRET_KEY), provider_ref + status).
