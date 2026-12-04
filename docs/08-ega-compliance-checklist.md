# TBC MAX — e-GA Compliance Mapping & Evidence Checklist

Maps every non-negotiable requirement (spec Part B) and relevant Part G/P constraints to implementation evidence. **Evidence column states what exists in this repository today; "Pending" items are gated on government approval or external provisioning — none are silently bypassed.**

| # | Requirement (Part B/G) | How TBC MAX complies | Evidence in repo | Status |
|---|---|---|---|---|
| 1 | Production infra & government data in e-GA-approved Tanzanian hosting | All services self-hostable in a single approved DC: FastAPI, PostgreSQL, MinIO, Redis, nginx; no mandatory foreign dependency anywhere in code or config | `docs/03` §8 technology register; `backend/app/config.py` (all endpoints configurable, defaults local); Dockerfiles (Phase 6) | **Compliant design · approval pending** |
| 2 | No mandatory AWS/Azure/GCP/foreign object storage/foreign CDN | Storage abstracted (`StorageBackend`): local disk (dev) and S3-API (MinIO) only; CDN is an approval-gated adapter slot, never a code dependency | `backend/app/services/storage.py`; ADR-004/005 | Compliant |
| 3 | No foreign SaaS for government content, customer data, payment records, archive metadata, auth records without approval | Payments/ads/identity integrated strictly as adapters with configuration surfaces; activation requires recorded approval + credentials; no telemetry/analytics beacons to foreign services | `backend/app/payments/`, `backend/app/services/ads.py`; `docs/09` blocked list | Compliant (activation gated) |
| 4 | Government-approved source repositories & deployment environments | This repository is the working copy; production remote must be the approved repo (record activation step); no CI/CD vendor lock-in — pipelines as scripts/Compose | Repository layout; `docs/06` Phase 6 | **Pending — confirm approved repo remote** |
| 5 | Separate production / development / testing environments | `APP_ENV` (development/staging/production) drives config, seeds, sandbox-only hooks (e.g. payment simulator disabled in production); distinct env files; DB separation enforced by config | `backend/app/config.py`, `.env.example`, seed guard | Compliant |
| 6 | Secondary DR environment in Tanzania | DR design documented (replica + encrypted media/backup restore); restore runbook is a Phase 6 gate item | `docs/03` §1 zone 7; `docs/07` R-14 | Design done · build pending |
| 7 | High availability, security, scalability, controlled opex | Stateless API + horizontal workers, DB-backed durable queue, capacity model, no premature K8s/Kafka | ADR-006/012; `docs/03` §7 | Compliant design |
| 8 | Preserve original A/V masters; never overwrite originals | Masters stored once per storage class, `is_master` immutable flag; transcode writes new derivative objects; checksum + integrity verification tests | `backend/app/services/media.py`, `tests/test_media.py` | **Implemented + tested** |
| 9 | Commercial rights & access restrictions enforced before publication | Publication workflow: content must reach `published` AND hold an active permitted rights record; public queries filter at DB level; direct-API/guessed-URL tests | `backend/app/routers/catalog.py`, `tests/test_rights_publication.py` | **Implemented + tested** |
| 10 | Public platform and internal archive administration as distinct applications | `web/` (public) vs `admin/` (staff portal) — separate builds, separate deployments, separate auth surfaces | repo layout; ADR-011 | Compliant |
| 11 | Mobile, desktop, tablet, future Smart TV | Responsive design system, fluid layouts, componentised navigation ready for D-pad focus model | `web/src/styles/`, components | Compliant (TV = future) |
| 12 | No hardcoded credentials, payment keys, secret tokens, admin passwords | Config via env only; `.env.example` templates with placeholders; seed generates random passwords printed once at seed time (never committed); tests use ephemeral secrets; CI secret-scan recommended Phase 6 | `backend/app/config.py`, `backend/scripts/seed.py`, `.env.example` | **Compliant** |

## Additional governance commitments (Part G/J/K)

| Area | Commitment | Status |
|---|---|---|
| Data residency | DB, object storage, logs, backups all inside approved environment; international delivery via approved TZ ISP/telecom partnerships; any CDN provider needs approval + data-location assessment first | Documented (`docs/03`) |
| Storage classes | masters / preservation / derivatives / artifacts / temp / backups with lifecycle + integrity checks; no invented durability claims — durability targets to be evidenced by MinIO erasure-coding design | Implemented in storage abstraction |
| Search stack | OpenSearch/Elasticsearch only if approved; SQL search now | ADR-007 |
| Identity | Keycloak "or another approved identity platform" — built-in auth isolated behind interface for federation | ADR-003 |
| Data governance | Ownership, classification, retention, deletion documented; minimal personal data; viewing history never exposed to unauthorised staff | `docs/04` §3 |
| Monitoring | Prometheus/Grafana/central logs planned Phase 6; `/health` + structured logs now | Partial |

## Approval gate register (things that MUST NOT happen without e-GA/government sign-off)

1. Any production deployment to non-approved hosting.
2. Any foreign CDN, object storage, ad server, analytics or payment SaaS touching regulated data.
3. Activation of any payment adapter beyond sandbox (requires provider credentials + certification + approval).
4. Publication of any archive item whose rights status is not documented and permitted.
5. International delivery routing for master files or databases (never permitted); audience-facing caching only, approval-gated.

## Evidence checklist for deployment approval pack (Phase 6)

- [ ] Hosting environment approval letter reference recorded in `infra/`
- [ ] Approved repository remote confirmed + branch protection enabled
- [ ] Secrets management (env injection from approved secret store)
- [ ] TLS certificates from approved CA
- [ ] Backup encryption + restore test report
- [ ] Penetration test report + remediation log
- [ ] MFA enforced for all privileged roles
- [ ] Data-processing/agreement register for every external adapter activated
