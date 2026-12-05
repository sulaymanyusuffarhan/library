# TBC MAX

**Tanzania Broadcasting Corporation — OTT streaming, digital media archive and content monetisation platform.**

TBC MAX is a production-oriented platform, not a landing page. It ships three integrated applications on a
single FastAPI backend with a shared PostgreSQL schema:

| App | Directory | Purpose |
|---|---|---|
| **Public streaming platform** | `web/` | Home shelves, search, detail pages, authenticated playback, live TV/radio, premium subscriptions, Swahili/English |
| **Staff portal** | `admin/` | Archive & rights management, publication workflow, business administration, billing, audit logs — strictly RBAC-gated |
| **API & media engine** | `backend/` | REST API (`/api/v1`), auth, RBAC, entitlements, FFmpeg media pipeline, payment adapters, billing, analytics |

## Key design commitments

- **Tanzania data residency.** All production infrastructure and government data must live in e-GA-approved
  hosting inside Tanzania. No foreign SaaS, object storage or CDN is a mandatory dependency (ADR-002, ADR-003).
- **Revenue protection is backend-enforced.** Signed, time-limited playback tokens bound to user + device +
  content, issued only after server-side entitlement checks (publication status, rights, subscription/purchase,
  device limits). Hiding frontend buttons is never the control.
- **Rights before publication.** Content cannot be published — and never appears in public search or shelves —
  unless a rights record explicitly permits public visibility. Unpublished/restricted content returns 404, not 403.
- **Preservation-first media engine.** Original masters are stored immutable (SHA-256 checksummed, write-once)
  and never overwritten; transcoding produces derivatives only. No upscaling of archival sources.
- **Configurable live channels.** A channel is never assumed to have a feed; it goes live only when an
  authorised source is configured and passes a health check.
- **Auditable operations.** Every administrative action is recorded in an append-only audit log.
- **Honest numbers.** Financial figures come only from recorded transactions; no invented concurrency or
  durability claims. See [Feature status](docs/09-feature-status.md) for implemented/tested/pending/blocked.

## Documentation map (Part P / Part O deliverables)

| # | Document | Covers |
|---|---|---|
| 01 | [Product Requirements](docs/01-product-requirements.md) | PRD, personas, requirement IDs, acceptance criteria |
| 02 | [Architecture Decision Records](docs/02-architecture-decision-records.md) | ADR-001…014 |
| 03 | [System Architecture](docs/03-system-architecture.md) | Diagrams, zones, playback sequence, capacity model |
| 04 | [Database Schema](docs/04-database-schema.md) | ERD, table catalogue, retention classes |
| 05 | [API Design](docs/05-api-design.md) | Full `/api/v1` contract, error envelope, pagination |
| 06 | [Development Roadmap](docs/06-development-roadmap.md) | Phases 1–6 with acceptance checklists |
| 07 | [Risk Register](docs/07-risk-register.md) | R-01…R-18 |
| 08 | [e-GA Compliance Checklist](docs/08-ega-compliance-checklist.md) | Part B/G requirements → evidence |
| 09 | [Feature Status](docs/09-feature-status.md) | Implemented / tested / pending / blocked |
| 10 | [ERD & Data Dictionary](docs/10-erd-data-dictionary.md) | Extended schema notes |
| 11 | [Security Architecture](docs/11-security-architecture.md) | AuthN/AuthZ, playback security, hardening |
| 12 | [Data Governance & Privacy](docs/12-data-governance-privacy.md) | Retention, PII classes, NECTA/personal-data posture |
| 13 | [Deployment Guide](docs/13-deployment-guide.md) | Environments, build, rollout |
| 14 | [Government Hosting Requirements](docs/14-government-hosting-requirements.md) | e-GA checklist for infrastructure |
| 15 | [Environment Configuration Template](docs/15-environment-configuration.md) | All variables explained |
| 16 | [Backup & Disaster Recovery Manual](docs/16-backup-dr-manual.md) | RPO/RTO, restore drills |
| 17 | [Infrastructure Capacity Plan](docs/17-infrastructure-capacity-plan.md) | Sizing scenarios 2k/10k/50k+ viewers |
| 18 | [Admin Manual](docs/18-admin-manual.md) | Staff portal operations |
| 19 | [Archive Manual](docs/19-archive-manual.md) | Digitisation & preservation workflows |
| 20 | [Publishing Manual](docs/20-publishing-manual.md) | Editorial workflow guide |
| 21 | [Viewer Manual](docs/21-viewer-manual.md) | End-user guide |
| 22 | [Payment Integration Guide](docs/22-payment-integration-guide.md) | Adapter surface + activation requirements |
| 23 | [Testing & Test Reports](docs/23-test-reports.md) | How to run; latest results |
| 24 | [Monitoring & Alerting Guide](docs/24-monitoring-guide.md) | What to watch, when to page |
| 25 | [Security Assessment & Remediation](docs/25-security-assessment-and-remediation.md) | Dev-stack assessment; production gate pending |
| 26 | [Performance Testing Report](docs/26-performance-testing-report.md) | Smoke load results + staging ramp requirements |
| 27 | [Disaster Recovery Drill Report](docs/27-disaster-recovery-drill-report.md) | Backup/restore rehearsal evidence |
| 28 | [Production Deployment Approval Pack](docs/28-production-deployment-approval-pack.md) | Human decision pack; approval not granted |
| 29 | [Live Broadcasting Runbook](docs/29-live-broadcasting-runbook.md) | Feed probes, EPG, alert thresholds, sign-off gates |

## Quick start (development)

Prerequisites: Python 3.11+, Node 20+, FFmpeg (optional in dev — media jobs park as `blocked` without it).

```bash
# 1. Backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
cp backend/.env.example backend/.env     # fill in secrets — never commit .env
cd backend && alembic upgrade head
TBMAX_SEED_PASSWORD='YourStrongDevPass!' python -m scripts.seed
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# (optional) process queued transcode jobs; requires FFmpeg, else jobs park as 'blocked'
python -m scripts.media_worker --once

# 2. Public platform (port 5173, proxies /api to :8000)
cd web && npm install && npm run dev

# 3. Staff portal (port 5174)
cd admin && npm install && npm run dev
```

Seeded development accounts all use `@tbcmax.co.tz` (role-prefixed, e.g. `super.admin@…`,
`archive.manager@…`, `viewer@…`) with the seed password you supplied. Realistic-looking development data
only — never real TBC content, feeds or credentials.

### Playing an uploaded video in development

The archive master is **never** served to viewers. To watch a title you uploaded in the staff portal:

1. In **Content & Archive → edit title**, the title must be *published* and its rights record cleared for public use,
   then either upload a **Web playback copy** (derivatives storage, H.264 MP4 — watchable right away once published),
   or (with FFmpeg installed) click the **transcode** button on the master's asset row and run
   `python -m scripts.media_worker --once` to build HLS renditions.
2. Then open the title on the public site and press **Watch** — playback is authorised by a signed, time-limited
   token issued after a server-side entitlement check. The explanatory notice on the watch page is informational,
   not an error.

### Windows (PowerShell) notes

- Use `python` (not `python3`) to create the virtual environment: `python -m venv .venv`, then
  `.venv\Scripts\Activate.ps1`. If script execution is blocked, run
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once first.
- `source .venv/bin/activate` is bash-only; the PowerShell equivalent is `.venv\Scripts\Activate.ps1`.
- Set environment variables inline with `$env:`, e.g.
  `$env:TBMAX_SEED_PASSWORD='DevOnly-Seed-2026!'; python -m scripts.seed` (or use a venv-local `.env`).
- Run `npm run dev` inside `web/` or `admin/`, not at the repository root (there is no root package.json).
- The API creates its own `data/` directory on first migration/run; no manual `mkdir` is needed.
- Transcode worker (optional, needs FFmpeg): `python -m scripts.media_worker --once` (or loop with no arguments).

## Testing

```bash
cd backend && ../.venv/bin/python -m pytest tests/ -q
```

The suite (**109 tests**) covers authentication lifecycle, RBAC least privilege, the rights/publication gate,
catalogue visibility, server-side entitlements + signed tokens + device limits, media integrity and
no-upscaling, billing idempotency and callback safety, ad targeting/budget, audit coverage, dashboard
truthfulness, staff MFA, live broadcast monitoring/EPG, account area (profile/devices/PIN), TV Guide, backup/restore rehearsal and Part N acceptance.
See [docs/23](docs/23-test-reports.md).

## Licence & provenance

Internal TBC MAX build. The visual identity is an original design; supplied reference screenshots were used
for layout inspiration only — no third-party logos, artwork or copyrighted assets are included.


## Honest status

Phases 1–4 are implemented and tested in the development stack. Phase 5 (live broadcasting) is
implemented and tested, but **cannot be accepted live until TBC Broadcast Ops supplies authorised feed
URLs and a check passes**. Phase 6 (production readiness) has engineering evidence (security scans, smoke
load tests, backup rehearsal, documentation), but **deployment is not approved** — see
[docs/28](docs/28-production-deployment-approval-pack.md). No production
availability, audience, durability, revenue or deployment claim is made by this repository.
