# 27 — Disaster Recovery Drill Report (Phase 6)

**Date:** 2026-12-05 · **Scope:** disposable SQLite development database only.

## Commands and evidence

1. Backup before the Phase 5/6 migration:
   `python scripts/backup_restore.py backup --database-url sqlite:///./data/dev.db --dest-dir ./data/backups`
   - File: `data/backups/tbcmax-dev-20261205T013920Z.db`
   - SHA-256: `bd8efa7e45acd2dca73d18aed797437432a76704334338a7665828f755c3ae78`
   - Table counts: users 10, content_items 10, transactions 0, audit_logs 7, channels 5
2. Post-migration backup and restore to a disposable target:
   - Backup: `/tmp/tbcmax-dr-drill/tbcmax-dev-20261205T013950Z.db`
   - SHA-256: `fa8331d2b60e1ad97a01a826ce879dae32c59fd0b98c04c1551191b14c3f629b`
   - Restored target: `/tmp/tbcmax-dr-drill/restored.db`
   - `PRAGMA integrity_check`: **ok**
   - Hash after restore matched SHA-256; table counts identical (users 10, content_items 10, channels 8, audit_logs 7)
3. Automated tests: `backend/tests/test_backup_restore.py` covers backup → restore → integrity, refusal of production URLs and non-empty target protection.

## What this does **not** prove

- PostgreSQL PITR, cross-region/approved-site failover, MinIO replication or object-lock retention have not been exercised on government infrastructure.
- Full RPO/RTO sign-off, restoration of media masters from preservation buckets and CDN invalidation remain external operational exercises.
- Backup files produced under `data/` are development artifacts and are excluded from Git.

## Phase 6 gate decision

**Rehearsal pass for the dev backup path. Production DR remains PENDING** until TBC/e-GA infrastructure is available and the restore is witnessed there (see `docs/16-backup-dr-manual.md` and `docs/28-production-deployment-approval-pack.md`).
