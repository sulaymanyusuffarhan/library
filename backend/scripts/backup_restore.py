#!/usr/bin/env python
"""SQLite development-backup and restore rehearsal for TBC MAX.

This tool exists for reproducible drills on the disposable SQLite development
database. Production PostgreSQL/PITR and object storage remain operator
procedures documented in docs/16-backup-dr-manual.md; this script does not
touch production infrastructure.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

KEY_TABLES = ("users", "content_items", "media_assets", "transactions", "subscriptions", "audit_logs", "channels")
COUNT_SQL = {
    "users": "SELECT COUNT(*) FROM users",
    "content_items": "SELECT COUNT(*) FROM content_items",
    "media_assets": "SELECT COUNT(*) FROM media_assets",
    "transactions": "SELECT COUNT(*) FROM transactions",
    "subscriptions": "SELECT COUNT(*) FROM subscriptions",
    "audit_logs": "SELECT COUNT(*) FROM audit_logs",
    "channels": "SELECT COUNT(*) FROM channels",
}


def _sqlite_path(url: str) -> Path:
    if not url.startswith("sqlite:///"):
        raise SystemExit("This rehearsal tool only supports disposable sqlite:/// development URLs, not production databases.")
    raw = url[len("sqlite:///"):]
    if raw in ("", ":memory:"):
        raise SystemExit("An in-memory database cannot be backed up to disk. Point DATABASE_URL at a file-backed dev DB.")
    return Path(raw)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _table_counts(path: Path) -> dict[str, int]:
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA query_only=ON")
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise ValueError(f"SQLite integrity check failed: {integrity}")
        counts: dict[str, int] = {}
        existing = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in KEY_TABLES:
            counts[table] = conn.execute(COUNT_SQL[table]).fetchone()[0] if table in existing else 0
        return counts
    finally:
        conn.close()


def backup(database_url: str, dest_dir: Path) -> dict:
    source = _sqlite_path(database_url)
    if not source.exists():
        raise SystemExit(f"Database not found: {source}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = dest_dir / f"tbcmax-dev-{ts}.db"
    src = sqlite3.connect(source)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    manifest = {
        "created_at": ts,
        "source": str(source),
        "backup": str(target),
        "sha256": _sha256(target),
        "size_bytes": target.stat().st_size,
        "table_counts": _table_counts(target),
    }
    manifest_path = target.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def verify(backup_file: Path, manifest_file: Path | None = None) -> dict:
    if not backup_file.exists():
        raise SystemExit(f"Backup not found: {backup_file}")
    manifest_file = manifest_file or backup_file.with_suffix(".manifest.json")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.exists() else {}
    actual_hash = _sha256(backup_file)
    counts = _table_counts(backup_file)
    result = {"backup": str(backup_file), "sha256": actual_hash, "table_counts": counts,
              "integrity": "ok", "hash_matches_manifest": (not manifest or manifest.get("sha256") == actual_hash)}
    if manifest and not result["hash_matches_manifest"]:
        raise SystemExit("Backup SHA-256 does not match its manifest.")
    if manifest.get("table_counts") and manifest["table_counts"] != counts:
        raise SystemExit("Backup table counts do not match the manifest.")
    return result


def restore(backup_file: Path, target_url: str, *, force: bool = False) -> dict:
    target = _sqlite_path(target_url)
    backup_file = backup_file.resolve()
    verify(backup_file)
    if target.exists() and not force:
        raise SystemExit(f"Refusing to overwrite existing database: {target}. Pass --force for a disposable target.")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(backup_file, target)
    result = verify(target)
    result["restored_to"] = str(target)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_backup = sub.add_parser("backup")
    p_backup.add_argument("--database-url", required=True)
    p_backup.add_argument("--dest-dir", type=Path, required=True)

    p_verify = sub.add_parser("verify")
    p_verify.add_argument("--backup", type=Path, required=True)
    p_verify.add_argument("--manifest", type=Path)

    p_restore = sub.add_parser("restore")
    p_restore.add_argument("--backup", type=Path, required=True)
    p_restore.add_argument("--target-url", required=True)
    p_restore.add_argument("--force", action="store_true")

    args = parser.parse_args()
    if args.command == "backup":
        result = backup(args.database_url, args.dest_dir)
    elif args.command == "verify":
        result = verify(args.backup, args.manifest)
    else:
        result = restore(args.backup, args.target_url, force=args.force)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
