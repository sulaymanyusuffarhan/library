# 17 — Infrastructure Capacity Plan

> Discipline note: this plan models capacity for engineering decisions. **No maximum concurrent audience
> figure is claimed for TBC MAX until load tests have been run in the target environment.** All figures
> below are modelling assumptions, labelled as such.

## Method

1. Model three demand scenarios (modelling assumptions, not measurements):
   - **Scenario A — Launch scale:** ~2,000 concurrent viewers
   - **Scenario B — Growth scale:** ~10,000 concurrent viewers
   - **Scenario C — National event scale:** ~50,000+ concurrent viewers
2. Size the API tier from request rates; the media tier from egress; the DB from rows/QPS.
3. Everything must remain deployable in e-GA-approved in-country hosting.

## Request-rate model (Scenario A: 2,000 concurrent)

| Workload | Assumption | Rate |
|---|---|---|
| API reads (shelves/search/detail) | ~1 req/min/viewer + browse overhead | ~50 rps |
| Playback token issue | ~1 per 30 min/viewer | ~1 rps |
| Watch-heartbeat writes | ~1 per 10 s/viewer | ~200 rps (batched writes; can be reduced) |
| Admin operations | Staff-driven | <1 rps |

API nodes are stateless (JWT + DB). Start with **2 × API nodes** (each 4 vCPU / 8 GB) behind the edge
proxy; scale out horizontally — no Kubernetes required at these sizes (ADR-011: simple, operationally
manageable architecture first).

## Media tier (the real constraint)

HLS segment egress dominates. Modelling a 720p ladder at ~2.5 Mbps:

| Scenario | Concurrent × bitrate | Egress |
|---|---|---|
| A (2k) | 2,000 × 2.5 Mbps | ~5 Gbps peak |
| B (10k) | 10,000 × 2.5 Mbps | ~25 Gbps peak |
| C (50k+) | 50,000 × 2.5 Mbps | ~125 Gbps peak |

Mitigations, in order:
1. **Origin/edge caching in-country** — an e-GA-approved CDN or ISP edge node serving HLS segments from
   the derivatives bucket. Static segment delivery is cache-friendly and removes most load from origin.
2. **ABR ladder tuning** — 360p/480p ladders cut egress ~60% on mobile-dominated traffic (Tanzania's
   primary device class).
3. **Live channels** stream at configured bitrates; radio is negligible (~128 kbps).
4. Origin (MinIO/API) only serves manifests, tokens and cache misses.

**Egress capacity must be contracted and measured** — no durability or concurrency percentage is asserted
without provider evidence.

## Database sizing

| Object | Scenario A estimate | Notes |
|---|---|---|
| users | 10⁵ | Index-heavy on email; trivial |
| content_items | 10⁵–10⁶ (archive grows permanently) | Metadata only; media lives in object storage |
| watch_progress / playback_sessions | ~10⁶ rows/quarter at Scenario A | Partition by month when > 10⁷ rows; aggregate analytics job pre-computes dashboards |
| transactions | ~10⁵/quarter | Financial spine; keep warm, archive cold yearly |

PostgreSQL 16 primary + streaming replica (read traffic for catalog/analytics). Connection pooling via
PgBouncer when API node count grows. Redis is **not** part of the design unless a measured need appears
(ADR: DB-backed durable job queue first).

## Worker/media nodes

| Phase | Nodes |
|---|---|
| Ingestion (digitisation) | 1 × 8 vCPU / 16 GB + fast disk; FFmpeg queue is DB-backed and idempotent |
| Transcode fan-out (back catalogue) | Scale workers horizontally; renditions are idempotent by `(asset, profile)` |
| Live origination | N/A — feeds originate at TBC Broadcast Ops; TBC MAX only ingests/plays configured feeds |

## Storage growth (archive)

Archive storage grows permanently (retention class = permanent). Plan capacity per ingest hour:
- Digital-native ingest: ~1–5 GB/hour source-dependent.
- Digitised tape: ~4–20 GB/hour (uncompressed/low-compression masters), preservation copies double that.
- Derivatives add ~1.5× source size across the ladder; **masters are never modified or regenerated.**

Capacity reviews each quarter; growth measured from actual checksum manifests in `artifacts`.

## Load testing gate (Phase 6)

Before any concurrency claim is published:
1. k6/Locust run against staging with a realistic shelf+playback mix at Scenario A and B rates.
2. Measure p95 API latency, token issue latency, heartbeat write lag, segment cache hit ratio.
3. Record results in [docs/23](23-test-reports.md) with dated evidence; only then can a "maximum
   concurrent" statement be made — or the architecture revised (more edge caching, higher ladders).

## Measured smoke data (2026-12-05, development sandbox)

Local 2 vCPU / 3.8 GB run; SQLite; no CDN — evidence of test tooling, not a capacity certification.

| Endpoint | Requests | Concurrency | Throughput | p95 | Errors |
|---|---:|---:|---:|---:|---:|
| `/api/v1/health` | 120 | 12 | 58.33 rps | 288 ms | 0 |
| `/api/v1/catalog/channels` | 60 | 6 | 56.28 rps | 149 ms | 0 |

The gap to Scenario A (~50 rps API reads plus ~200 rps heartbeats plus token/auth traffic) is credible on
paper, but until staging ramp measurements exist no production concurrency number may be stated.

## Decision rules

- Add capacity when measured utilisation exceeds 65% sustained — not on forecast.
- No Kubernetes/Kafka/clustered anything until measured throughput/availability requirements justify it.
- Every scale-out decision is recorded as an ADR amendment.
