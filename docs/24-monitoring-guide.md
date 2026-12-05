# 24 — Monitoring & Alerting Guide

## Principles

- Monitor what matters operationally: availability, media delivery, payment health, storage capacity.
- No invented figures: alert thresholds derive from measured baselines, never from guesses.
- Monitoring data is operational-class (90-day retention) unless it contains audit content.

## Health endpoint and metrics

`GET /api/v1/health` → `{"status": "ok", "env", "database": true, "storage": true, "ffmpeg": false, "version"}`

Watch: `database`, `storage`, `ffmpeg` booleans and `env`. `ffmpeg=false` is expected in environments
without FFmpeg (media jobs park as `blocked`/`failed` rather than silently succeeding).

`GET /metrics` exports Prometheus text format and is disabled unless `METRICS_TOKEN` is set. When enabled,
callers must pass `Authorization: Bearer <token>` or `X-Metrics-Token: <token>`; comparison is constant-time.
Exported: build/env, database up, channels by kind/status, live sessions active. No secrets, viewer data or
customer PII are exported.

## What to alert on

| Signal | Source | Suggested threshold | Severity |
|---|---|---|---|
| API down / health non-ok | Synthetic probe (1/min) | 3 consecutive failures | Critical |
| 5xx rate | Edge/API logs | >1% of requests over 5 min | High |
| p95 API latency | Edge | >1.5 s sustained 10 min | High |
| Playback token failures | Audit/API logs | Spike >3× baseline | High (revenue signal) |
| Payment callback failures / amount mismatches | Audit (`payment.*`) | Any mismatch | Critical |
| Stuck transactions >24 h | `GET /billing/reconciliation` | Count > 0 for 2 consecutive checks | High |
| Media jobs `blocked` backlog | `media_jobs` | Age > 24 h | Medium |
| Storage capacity | Object storage metrics | >75% of contracted capacity | Medium; >90% High |
| Channel feed down / probe error | `channels.stream_status` + `channel_health_checks` | Any online channel → error; 2 consecutive errors | High (live events) |
| Live viewer count drops to zero | `tbcmax_live_sessions_active` / admin health panel | Unexpected drop on a watched channel | High |
| EPG gap | `schedule_entries` | >15 min gap for an online channel | Medium |
| DB replication lag | PostgreSQL | > 60 s | High |
| Backup verification failure | Nightly job | Any | Critical (DR risk) |
| Login rate anomalies | Rate limiter | 3× baseline | Medium (possible attack) |

## Dashboards to build in the ops environment

1. **Live broadcast** — feed status per channel, check latency/http_status, EPG coverage, live sessions, ffmpeg/player errors.
2. **Service health** — request rate, 5xx rate, p95 latency, health probe, metrics-token failures (403 spikes).
2. **Revenue integrity** — transaction states, callback success, reconciliation queue, MRR trend
   (from recorded data only).
3. **Media pipeline** — job queue depth, blocked jobs, renditions per profile, egress (cache hit ratio).
4. **Audience (aggregate)** — playback sessions, concurrent viewers, geo distribution. Individual
   histories are never monitored or exposed.

## Logging

- Application logs: structured (request id, user id where authenticated, action). Secrets never logged.
- Audit logs: append-only, 7-year retention, separate from operational logs.
- Log retention: operational 90 days; security-relevant events 1 year.

## Runbook links

| Incident | Runbook |
|---|---|
| Database restore / PITR | [docs/16](16-backup-dr-manual.md) |
| Payment stuck/mismatch | [docs/22](22-payment-integration-guide.md) |
| Live channel offline | [docs/29](29-live-broadcasting-runbook.md) — feed probe/rollback procedure |
| Capacity scaling decisions | [docs/17](17-infrastructure-capacity-plan.md) |

## Pre-production monitoring checklist (Phase 6)

- [ ] Synthetic probes on `/health`, login page, one shelf, one live channel page
- [ ] Alert routing to TBC ops on-call (SMS/email through approved channels)
- [ ] Nightly backup verification job with alert on failure
- [ ] Replication lag + storage capacity dashboards
- [ ] Load-test baseline recorded before any concurrency claim
