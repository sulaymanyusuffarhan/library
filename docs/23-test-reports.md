## How to run

```bash
cd backend
../.venv/bin/python -m pytest tests/ -q
```

Frontends: `npm run build` in `web/` and `admin/` runs TypeScript strict-mode checks plus the Vite build —
type errors fail the build. `npm run test:layout` in `web/` runs responsive-layout contract tests.

## Latest run (this build)

**109 passed in ~40 s** — backend suite green on 2026-12-05 with the Phase 5/6 test set. Frontend builds green;
`npm run test:layout` passes; web/admin `npm audit` reports 0 vulnerabilities after Vite 8.4.1.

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
| `test_live_broadcast.py` | Live broadcasting | Feed probe persists health; failures fail closed; EPG create/edit/delete/overlap; live sessions and 90-second freshness; offline channels hide HLS URLs |
| `test_mfa.py` | Staff MFA | TOTP enrolment, challenge success/failure, privileged-role enforcement, no session before MFA |
| `test_backup_restore.py` | Backup/restore | Backup → restore → SHA-256/integrity check; refuses production URLs; target-protection |
| `test_account_area.py` | Account area | Profile name/DOB/mobile update + future-DOB rejection; device list/remove (own only); PIN set/verify/clear; viewer-scoped transactions; public EPG endpoint (blocks, no HLS leak, bad-date 422) |
| `test_part_n_acceptance.py` | Part N acceptance | Auth/RBAC/rights/publication/media/payments/ads/analytics/Audit-trail/direct-API isolation/media-URL guessing negatives |
| `web/tests/layout.spec.mjs` | Mobile/desktop layout | CSS invariants (breakpoints, `overflow-x`, auto-fill grids, sidebar wrapping); optional `LAYOUT_E2E=1` browser run when system Chromium libraries exist |

## Test environment discipline

- Tests run on SQLite in-memory/temp files with ephemeral storage dirs and test-only secrets
  (set in `conftest.py` before app import) — never production values.
- Fixture emails use `@tbcmax.co.tz` (pydantic rejects reserved domains like `.test`/`.local`).
- All fixture data is synthetic; no real TBC content, feeds or subscriber data.

## Known gaps (honest register)

| Gap | Why | Plan |
|---|---|---|
| Load testing is smoke-scale only | 2 vCPU sandbox, no production-like infrastructure | Staging ramp 500→10,000 concurrent viewers; see [docs/26](26-performance-testing-report.md) |
| Live HLS playback unverified end-to-end | Authorised feeds not yet supplied | Broadcast Ops supplies feeds; verify player/ABR/failover; see [docs/29](29-live-broadcasting-runbook.md) |
| Backup drill not witnessed in production | Hosting not contracted | Production DR rehearsal; [docs/27](27-disaster-recovery-drill-report.md) |
| Real payment providers untested | Credentials not issued | Adapter + checklist ([docs/22](22-payment-integration-guide.md)) |
| FFmpeg pipeline untested end-to-end | FFmpeg not installed in dev sandbox | Tests assert `blocked`/`failed` parking; run pipeline tests where FFmpeg exists |
| Browser E2E limited | System Chromium missing in sandbox | `LAYOUT_E2E=1 web/tests/layout.spec.mjs` where nspr/nss/alsa libraries exist; static contract passes everywhere |

## Reporting rules

- "Phase complete" requires its acceptance tests passing in the target environment — never asserted
  without a dated run.
- Test reports include the commit/environment they ran against.
