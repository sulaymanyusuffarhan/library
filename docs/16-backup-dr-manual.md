# 16 — Backup & Disaster Recovery Manual

> DR environment must be inside Tanzania (Part B/G). This manual defines what is backed up, how often,
> restore procedures, and the drills that prove it works.

## Assets and RPO/RTO targets

| Asset | Method | Frequency | RPO | RTO |
|---|---|---|---|---|
| PostgreSQL (production) | `pg_basebackup` + WAL archiving (PITR) | Base nightly; WAL continuous | ≤ 15 min | ≤ 2 h |
| Object storage (masters, preservation, derivatives, artifacts, backups) | Replication to in-country DR storage | Continuous/async | ≤ 1 h | ≤ 4 h |
| Configuration & secrets | Approved secret store export + IaC in the approved repository | On change | — | ≤ 1 h |
| Application code | Git repository (approved host) | Continuous | — | ≤ 1 h |
| Database backups copies | Nightly dump to `backups` storage class, encrypted | Nightly, 30-day rolling + monthly 12-month | — | — |

**Note on durability claims:** no storage durability percentage is asserted anywhere in this platform —
durability depends on the contracted provider and replica topology; record measured evidence here once
the hosting environment is provisioned.

## Backup procedures

### PostgreSQL

```bash
# Nightly base backup (cron, service user, encrypted target)
pg_basebackup -D /backup/pg/$(date +%F) -F t -z -R -P
# WAL archiving: archive_command pushes to the backups bucket/replica
```

### Object storage

- Masters & preservation classes: enable object-lock/versioning where available; replicate to DR.
- Nightly inventory manifest (checksums) recorded in `artifacts`.

### Verification (automated)

- Nightly job verifies: backup exists, size within expected range, checksum matches, restore of a random
  sample succeeds (mount and query a restored SQLite/Postgres test instance monthly).
- Alert on any verification failure (see [docs/24](24-monitoring-guide.md)).

## Restore procedures

### Database point-in-time recovery

```bash
# 1. Stop writers (maintenance page; API health flag)
# 2. Restore base backup
pg_restore --clean --if-exists -d tbcmax /backup/pg/latest/base.tar
# 3. Replay WAL up to target time
#    restore_command = 'aws-s3-in-country-cp s3://backups/wal/%f %p'  (example)
#    recovery_target_time = '2026-12-04 12:00:00+00'
# 4. Verify: alembic current == head; counts on transactions/content_items
# 5. Restart writers; record event in audit log (restoration event)
```

### Object storage recovery

1. Identify the affected prefix (e.g. `derivatives/20261204/…`).
2. Recover from DR replica or from nightly inventory + source masters (derivatives are regenerable —
   re-run media jobs; **masters are never regenerated, only recovered**).
3. Verify checksums against `media_assets.checksum_sha256`.

### Full environment failover (DR site)

1. Declare DR activation (incident commander).
2. Promote the DR replica to primary; verify data freshness.
3. Deploy the last approved release tag to the DR environment.
4. Point DNS/edge at DR; run the staging smoke suite against it.
5. Communicate; log the event; schedule failback.

## Drills

| Drill | Frequency | Evidence |
|---|---|---|
| Sample restore (single table / random backup) | Monthly | Job report, checksums |
| Full PITR restore to scratch | Quarterly | Dated report, RPO/RTO measured |
| Site failover exercise | Semi-annually | Sign-off from TBC ops + e-GA observer if required |

Drill results are recorded with measured RPO/RTO — no target is claimed as "achieved" without a dated drill.

### Development rehearsal completed (2026-12-05)

`python scripts/backup_restore.py backup --database-url sqlite:///./data/dev.db --dest-dir ./data/backups`
then `restore` into a disposable target verified with `integrity_check` and SHA-256 manifest comparison:

- Source `data/backups/tbcmax-dev-20261205T013920Z.db` (SHA-256 `bd8efa7e…`)
- Post-migration drill backup `/tmp/tbcmax-dr-drill/tbcmax-dev-20261205T013950Z.db` (SHA-256 `fa8331d2…`)
- Restored copy passed `PRAGMA integrity_check=ok` and manifest hash comparison
- Refusal cases exercised: production-like URLs rejected; non-empty target protected

This is a development rehearsal only. Production RPO/RTO remains **unmeasured** until the hosted PostgreSQL/MinIO environment exists and a witnessed restore is signed (see docs/27, docs/28).
