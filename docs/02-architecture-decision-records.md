# TBC MAX — Architecture Decision Records (ADR)

Format: each ADR records context, decision, status and consequences. Statuses: Accepted / Proposed / Superseded.

---

## ADR-001 — Backend stack: Python + FastAPI + SQLAlchemy + PostgreSQL
**Status:** Accepted
**Context:** The specification proposes FastAPI or an equivalent maintainable framework with REST + OpenAPI. The team needs a maintainable, hireable stack that runs entirely in Tanzanian infrastructure.
**Decision:** FastAPI (Python 3.11) with SQLAlchemy 2.x ORM and PostgreSQL 16 in production. Pydantic v2 schemas; automatic OpenAPI docs.
**Consequences:** Mature ecosystem, first-class OpenAPI, async-ready. Windows/dev parity via SQLite (see ADR-008). PostgreSQL extensions (FTS, PostGIS if needed later) available for search/GIS.

## ADR-002 — Frontend: React + TypeScript SPA (Vite) for MVP; Next.js assessed for public SEO surface
**Status:** Accepted (deviation flagged)
**Context:** The specification *proposes* Next.js/React/TypeScript "subject to infrastructure compatibility and security assessment". Next.js requires a Node SSR runtime in every zone, adds a foreign-runtime supply chain and doubles operational surface for the MVP. Public catalogue SEO matters for the audience product.
**Decision:** Build the three applications as React 18 + TypeScript SPAs served as static bundles (nginx/Caddy inside the approved environment, or FastAPI StaticFiles for dev). This keeps deployment simple and fully within Tanzanian infrastructure. **Recorded deviation:** a Next.js (or equivalent SSR) front for the public catalogue's marketing/SEO pages is to be assessed in Phase 6 with e-GA infrastructure sign-off. Static bundles can be prerendered at build time as an interim SEO measure.
**Consequences:** Faster, smaller deployments; SPA SEO handled via prerendering + sitemap until the SSR decision lands. Admin apps gain nothing from SSR, so SPA is strictly appropriate there.

## ADR-003 — Identity: in-application auth (JWT + sessions) for MVP; Keycloak federation later
**Status:** Accepted
**Context:** Spec proposes Keycloak "or another approved identity platform". Deploying Keycloak is a significant operation (separate DB, HA, theme work) that is not justified before go-live capacity is known.
**Decision:** Phase 1 ships a built-in identity module: bcrypt password hashing, JWT access tokens (30 min), revocable refresh sessions (7 d), RBAC in the database. The auth layer is isolated behind an interface (`app/security.py`, `app/deps.py`) so Keycloak/OIDC can be federated in later without touching resource code. MFA (TOTP) adapter interface reserved.
**Consequences:** Single deployable identity for dev/test; production must complete MFA + secret-management hardening before go-live (Phase 6 gate).

## ADR-004 — Object storage: local disk abstraction now; MinIO in approved DC for production
**Status:** Accepted
**Context:** Spec requires MinIO or Ceph subject to approved deployment design; foreign object storage is prohibited without e-GA approval.
**Decision:** A `StorageBackend` interface (`app/services/storage.py`) with two implementations: `LocalStorageBackend` (development/test, versioned directories under `data/storage/`) and `S3Backend` (MinIO via S3 API, production). Buckets map to storage classes: `masters`, `preservation`, `derivatives`, `artifacts`, `temp`, `backups`. MinIO deployment size/design is an infrastructure task (see capacity plan).
**Consequences:** No code change when MinIO arrives; bucket-per-class enables lifecycle policies and immutable-master bucket object-lock.

## ADR-005 — No foreign SaaS; all data resident in Tanzania
**Status:** Accepted (policy)
**Decision:** No mandatory dependency on AWS/Azure/GCP/foreign CDN/foreign object storage. Payment providers, ad networks and CDNs are integrated **only as adapters** with configuration surfaces; each requires e-GA data-location assessment before production activation. International delivery uses approved Tanzanian ISP/telecom partnerships and, if needed, an approval-gated CDN — master files and databases never leave Tanzanian jurisdiction.

## ADR-006 — Background jobs: DB-backed job queue for MVP; Redis + worker for production scale
**Status:** Accepted
**Context:** Spec requires a durable job queue; also warns against introducing complex distributed components before capacity justifies them.
**Decision:** MVP uses a PostgreSQL/SQLite-backed `jobs` table with an in-process worker loop (atomic `UPDATE ... WHERE status='queued'` claiming, retry with backoff, dead-letter state). Production raises the worker to a separate container sharing the same table — the queue contract is stable, so no rewrite is needed when Redis-based throughput is justified.
**Consequences:** Durable, inspectable, zero extra middleware in dev; scaling path documented.

## ADR-007 — Search: database search for MVP; OpenSearch later if approved
**Status:** Accepted
**Decision:** Catalogue search uses indexed SQL (trigram/`ILIKE` on title/alt-title/synopsis; joins for contributor/category/language filters). PostgreSQL FTS (`tsvector`) is the documented upgrade path; OpenSearch only if multi-language fuzzy search and archive-scale facets justify it (approval-gated per spec).

## ADR-008 — Development database: SQLite (dev/test) → PostgreSQL 16 (prod)
**Status:** Accepted
**Decision:** SQLAlchemy models are database-agnostic. Dev/test run on SQLite (`data/dev.db`, WAL off) for zero-friction onboarding; production uses PostgreSQL. All migrations via Alembic so the dev→prod schema path is identical. CI runs the test suite against SQLite; a Postgres integration job is added in Phase 6.

## ADR-009 — Media processing: FFmpeg pipeline with storage-class separation and immutability
**Status:** Accepted
**Decision:** Ingest → checksum (SHA-256, streaming) → probe (ffprobe JSON) → transcode/HLS packaging as async jobs. Masters are written once to the `masters` class and never overwritten; derivatives are new objects. Jobs are idempotent by `(asset, profile)` and retryable. If FFmpeg is absent in an environment, jobs park in `blocked` with an explicit reason instead of silently succeeding. **No upscaling of archival sources; rendition ladders derived from probed resolution/bitrate.**

## ADR-010 — Payments: adapter layer with sandbox implementation; provider activation gated on credentials
**Status:** Accepted
**Decision:** `PaymentAdapter` interface (initiate, verify callback, refund, parse webhook). Shipped adapters: `sandbox` (deterministic test double for the full lifecycle incl. idempotency and reconciliation) and `stub` templates for M-Pesa / Airtel Money / Mixx by Yas / HaloPesa / bank gateway / card processor that raise `AdapterNotConfigured` until provider credentials and sandbox certification exist. No credentials are invented; no adapter is described as operational without a successful sandbox test log (tracked in `docs/09`).

## ADR-011 — Monorepo layout: three applications + shared docs
**Status:** Accepted
**Decision:** `backend/` (API), `web/` (public platform), `admin/` (business & archive staff portal — archive modules and business modules are separated by RBAC and route guards, deployed as one staff application to control operational cost; split into a second staff app only if network-boundary requirements demand it), `docs/`, `infra/` (deployment manifests, later phases).
**Consequences:** Spec requires public platform and internal archive administration as distinct applications — satisfied (`web/` vs `admin/`). Business-admin and archive-admin share the staff portal but enforce distinct role/permission boundaries per module; this trade-off is recorded for e-GA network-boundary review.

## ADR-012 — Containerisation & orchestration: Docker Compose first; Kubernetes only when justified
**Status:** Accepted
**Decision:** Dockerfiles + Compose for dev/staging/prod-single-node; Kubernetes deferred until measured concurrency/storage requirements justify it (per spec instruction to avoid premature distributed complexity). DR site uses the same Compose topology with replica/backup restore runbooks.

## ADR-013 — Phase 5 live plane: feeds stay offline until probed healthy; public hides HLS URLs
**Status:** Accepted
**Context:** The specification requires live TV/radio but also that unavailable feeds must never be guessed or fabricated, and that public pages must not leak internal stream details before Broadcast Ops approval.
**Decision:** `channels` rows are seeded with the six known TBC stations and remain `offline` with empty `hls_url`. Staff set a candidate URL (status resets to offline), then run a staff-only HTTP(S) probe (`/admin/channels/{id}/check-feed`). Only a healthy probe persists status=`online` and a `channel_health_checks` row; failures persist status=`error`/offline evidence and never auto-recovers without another probe. The public catalogue returns HLS only for active+configured+healthy channels. Live sessions heartbeat every 30 s; 90-second fresh-heartbeat count exposed to staff/`/metrics`.
**Consequences:** No fake "red dot", no broken players in front of viewers, full auditability of feed changes; live acceptance remains blocked until TBC supplies authorised URLs.

## ADR-014 — Phase 6 operability: token-gated /metrics, staff TOTP MFA at login, smoke load tests not capacity certification
**Status:** Accepted
**Context:** Production readiness requires monitoring and security signals, but no Prometheus/Grafana, CDN or observability stack exists in this sandbox, and invented concurrency numbers are prohibited.
**Decision:** Export minimal operational metrics only when `METRICS_TOKEN` is configured; token comparison is constant-time. Staff authentication never issues sessions to privileged roles until TOTP enrolment/challenge succeeds. `scripts/load_test.py` provides bounded latency/error smoke evidence only; capacity sign-off remains gated on a staging ramp.
**Consequences:** Phase 6 "monitoring" and "performance" are demonstrable engineering artifacts, not evidence of national-scale readiness; deployment approval pack requires human signatures and production witnesses.
