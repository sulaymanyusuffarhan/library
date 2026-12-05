# 23 — Testing & Test Reports

## How to run

```bash
cd backend
../.venv/bin/python -m pytest tests/ -q
```

Frontends: `npm run build` in `web/` and `admin/` runs TypeScript strict-mode checks plus the Vite build —
type errors fail the build.

## Latest run (this build)

**79 passed, 2 warnings in ~33 s** — backend suite green at commit time of this document. Warnings are
third-party (httpx/starlette deprecation notices), not application code.

## Test modules and what they prove

| Module | Spec area (Part N) | Key assertions |
|---|---|---|
| `test_auth.py` | Auth lifecycle | Register/login, bcrypt verification, refresh rotation, logout revokes session, suspension blocks login, password policy |
| `test_rbac.py` | Least privilege | Permission matrix; viewers hold no staff permissions; role escalation requires super admin; audited role changes |
| `test_rights_publication.py` | Rights gate | Publish blocked without rights; unpublished/restricted items 404 publicly; workflow transitions audited; separation of approve vs publish |
| `test_catalog.py` | Catalogue visibility | Shelves contain only published+rights-cleared items; search excludes restricted; detail pages bilingual |
| `test_entitlements.py` | Revenue protection | Token issued only with valid entitlement; signed token verification; device limit enforcement; expired subscription denied; TVOD window expiry |
| `test_media.py` | Media integrity | Checksum verification; masters immutable (delete refused 409); no upscaling (profile > source rejected); FFmpeg absent ⇒ jobs `blocked`, not faked |
| `test_billing.py` | Payments | Checkout idempotency (`{"replay": true}`); duplicate callback returns `{"duplicate": true}`; amount mismatch fails transaction; failed callback marks failed; refund revokes entitlement; institutional flow |
| `test_ads.py` | Advertising | Targeting (category) honoured; untargeted slots return no campaign; budget exhaustion auto-pauses; schedule windows; spend accrual |
| `test_ops_audit_dashboard.py` | Audit & truthfulness | Publish/advance/rights-change/refund/suspend all audited; dashboard KPIs match recorded rows; fresh system returns zeros (no invented figures) |
| `test_smoke.py` | Error envelopes | `/health`; 404/403/422 envelope shape; pagination shape; docs disabled in production config |

## Test environment discipline

- Tests run on SQLite in-memory/temp files with ephemeral storage dirs and test-only secrets
  (set in `conftest.py` before app import) — never production values.
- Fixture emails use `@tbcmax.co.tz` (pydantic rejects reserved domains like `.test`/`.local`).
- All fixture data is synthetic; no real TBC content, feeds or subscriber data.

## Known gaps (honest register)

| Gap | Why | Plan |
|---|---|---|
| No load testing yet | No declared concurrency exists | Phase 6 gate ([docs/17](17-infrastructure-capacity-plan.md)) |
| No restore drills yet | Hosting not contracted | Phase 6 ([docs/16](16-backup-dr-manual.md)) |
| Real payment providers untested | Credentials not issued | Adapter + checklist ([docs/22](22-payment-integration-guide.md)) |
| FFmpeg pipeline untested end-to-end | FFmpeg not installed in dev sandbox | Tests assert `blocked` parking; run pipeline tests where FFmpeg exists |
| E2E browser tests absent | Scope decision | API-level coverage + frontend type-check/build gates |

## Reporting rules

- "Phase complete" requires its acceptance tests passing in the target environment — never asserted
  without a dated run.
- Test reports include the commit/environment they ran against.
