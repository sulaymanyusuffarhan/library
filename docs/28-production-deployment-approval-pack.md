# 28 — Production Deployment Approval Pack (Phase 6)

**Status:** PENDING — this pack is for evidence collection and human decision-making. It is not an approval and must not be represented as one.

## Decision owners (signatures required)

| Authority | Scope | Status |
|---|---|---|
| TBC — Director General / delegated executive | Business go-live authority | PENDING |
| TBC ICT / Infrastructure | Hosting, network, observability, backups, change window | PENDING |
| e-GA | Government approval of hosting/security data location | PENDING |
| TBC Broadcast Ops | Authorised live feeds and failover runbook | PENDING |
| TBC Rights Office | Production rights determinations | PENDING |
| TBC Finance | Live payment provider certification and reconciliation sign-off | PENDING |
| TBC Information Security | Security assessment sign-off | PENDING |

## Evidence checklist

- [ ] Production secrets provisioned in the approved secret store (no file `.env`)
- [ ] `APP_ENV=production`, strong `SECRET_KEY`, `PLAYBACK_SECRET`, `METRICS_TOKEN`
- [ ] PostgreSQL with automated backup + PITR tested in situ
- [ ] Object storage (MinIO or approved e-GA service) with versioning/object-lock for masters and preservation copies
- [ ] FFmpeg media worker image deployed; blocked jobs reach zero
- [ ] Live feed URLs supplied by Broadcast Ops and checked online; EPG approved
- [ ] DR restore executed and witnessed on production-like infrastructure
- [ ] Monitoring/alerting (Prometheus + Grafana or approved stack) with 24/7 rota
- [ ] Independent penetration test report and remediation closure
- [ ] OWASP ASVS checklist signed
- [ ] Payment provider sandbox certification evidence and Finance reconciliation sign-off
- [ ] e-GA compliance mapping (`docs/08-ega-compliance-checklist.md`) reviewed with evidence
- [ ] Incident response and rollback plan exercised
- [ ] Data processing and privacy notices published (viewer terms, staff acceptable use)

## Technical preflight

Run `python backend/scripts/production_preflight.py` in the target environment. A passing run confirms only technical prerequisites; it never grants deployment authority.

## Current development-stack result

**FAIL by design**: development uses SQLite (`APP_ENV=development`), local filesystem storage, ephemeral secrets and no production observability credentials. Live payments and live feeds are not configured. Deployment approval cannot and must not be granted from this sandbox.

## Rollback trigger examples (must be in change plan)

- Health endpoint degraded >5 minutes or media uploads failing >1%
- Authorization defect or rights-gate regression
- Payment activation mismatch against reconciliation
- Live feed loop/outage affecting national broadcast-linked streams
