# 26 — Performance Testing Report (Phase 6)

**Environment:** local development sandbox (2 vCPU, 3.8 GB RAM), SQLite dev database, no CDN/object storage, no FFmpeg. This is smoke evidence only — **not** a production capacity certification.

## Tool

`backend/scripts/load_test.py` performs a bounded GET load and prints JSON. It measures latency and error rate; it does not fabricate throughput or viewer-capacity claims.

## Measured results (2026-12-05)

### `GET /api/v1/health`
`python scripts/load_test.py --url http://127.0.0.1:8000/api/v1/health --requests 120 --concurrency 12`

- 120/120 HTTP 200; elapsed 2.057 s; 58.33 req/s
- p50 195.3 ms · p95 288.15 ms · p99 305.38 ms · max 305.86 ms · error rate 0.0

### `GET /api/v1/catalog/channels`
`python scripts/load_test.py --url http://127.0.0.1:8000/api/v1/catalog/channels --requests 60 --concurrency 6`

- 60/60 HTTP 200; elapsed 1.066 s; 56.28 req/s
- p50 102.57 ms · p95 149.11 ms · p99 153.45 ms · max 156.16 ms · error rate 0.0

## Behavioural load coverage

- Playback session heartbeat/concurrency: `tests/test_live_broadcast.py` verifies live sessions, 90-second fresh-heartbeat counting and stale-session exclusion.
- Upload/hash separation: `tests/test_part_n_acceptance.py::test_concurrent_uploads_record_distinct_hashes`.
- Concurrent VOD sessions: `tests/test_part_n_acceptance.py::test_concurrent_playback_sessions_do_not_cross_contaminate`.
- Network/worker failure: `test_failed_transcode_job_surfaces_error_and_retry_is_idempotent`.
- Media pipeline is blocked without FFmpeg by design and reports `blocked`/`failed` rather than fake success.

## Required before production capacity sign-off

1. Staging environment matching hosting design (PostgreSQL, MinIO/object storage, CDN/egress, Redis).
2. Realistic catalogue (tens of thousands of items), rights rows and package mix.
3. Ramp: 500 → 2,000 → 10,000 concurrent viewers; HLS ABR segment traffic; radio concurrency.
4. Upload/transcode load with production-size mezzanine files and the actual worker queue.
5. Failover drill: origin/DB replica loss; object storage read after master-copy restoration.
6. SLO report signed by TBC Broadcast Ops, Infrastructure and Product. Until then Phase 6 capacity approval is **PENDING**.
