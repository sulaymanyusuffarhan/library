# 25 — Security Assessment and Remediation (Phase 6)

**Date:** 2026-12-05 · **Scope:** repository and running development stack · **Not claimed:** independent penetration test, e-GA authorization, or production certification.

## Automated assessment results

| Check | Command / evidence | Result |
|---|---|---|
| Python static analysis | `bandit -r app scripts -q` | 0 high, 0 medium; low findings retained only where justified (`subprocess` is argv-list, no shell) |
| Python dependency audit | `pip-audit -r requirements.txt --progress-spinner off` | No known vulnerabilities found |
| Web production + dev dependencies | `npm audit` in `web/` | 0 vulnerabilities after Vite 8.4.1 / plugin-react 6.3.1 |
| Admin production + dev dependencies | `npm audit` in `admin/` | 0 vulnerabilities after Vite 8.4.1 / plugin-react 6.3.1 |
| Live feed SSRF guard | `app/routers/ops.py::_probe_feed` | Only absolute http(s), host required, userinfo forbidden |
| MFA for staff | `app/routers/auth.py`, `tests/test_mfa.py` | TOTP enrolment + challenge enforced for all staff roles when `MFA_ENFORCE_FOR_PRIVILEGED=true` (default) |
| Metrics exposure | `/metrics` | Disabled unless `METRICS_TOKEN` is set; constant-time comparison; no secrets in output |

## Remediated in this phase

- Staff logins now return `mfa_enrollment_required` or `mfa_required` instead of an access token.
- Feed checks persist `ChannelHealthCheck` rows; failures never crash monitoring and never flip an errored feed online.
- Backup rehearsal tool accepts only file-backed SQLite URLs and refuses production-style URLs.
- SQL count statements use a static allow-list.
- Transcode worker isolates per-job exceptions and marks failed jobs explicitly.

## Residual risks / outstanding evidence

- No independent ASVS Level 2 penetration test has been commissioned or passed.
- Content Security Policy must be tuned against the final CDN/player origins before production; security headers currently cover nosniff, frame deny, referrer and permissions policy.
- TOTP secrets are application-stored; production must use the approved secret-store/KMS pattern and document rotation and break-glass.
- No production WAF/DDoS evidence, PostgreSQL TLS evidence, or object-lock evidence exists yet.
- Browser layout E2E depends on system Chromium libraries and was not executable in this sandbox; static responsive invariants pass, and `LAYOUT_E2E=1` is the runner switch where libraries exist.
- Admin MFA is not a substitute for e-GA approval, annual pen tests, or operations sign-off.

## Phase 6 gate decision

Technical self-assessment is improved, but the Phase 6 production security gate remains **PENDING** until: (1) independent penetration test evidence, (2) ASVS mapping sign-off, (3) secret-store/KMS review, (4) e-GA hosting approval. Do not mark Phase 6 complete from this document.
