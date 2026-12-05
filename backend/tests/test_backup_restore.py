"""Backup/restore rehearsal: data must survive a copy-and-restore cycle."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from scripts import backup_restore


def _make_source(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT NOT NULL)")
    conn.execute("CREATE TABLE content_items (id INTEGER PRIMARY KEY, slug TEXT NOT NULL)")
    conn.execute("CREATE TABLE media_assets (id INTEGER PRIMARY KEY, sha256 TEXT NOT NULL)")
    conn.execute("CREATE TABLE transactions (id INTEGER PRIMARY KEY, status TEXT NOT NULL)")
    conn.execute("CREATE TABLE subscriptions (id INTEGER PRIMARY KEY, status TEXT NOT NULL)")
    conn.execute("CREATE TABLE audit_logs (id INTEGER PRIMARY KEY, action TEXT NOT NULL)")
    conn.execute("CREATE TABLE channels (id INTEGER PRIMARY KEY, slug TEXT NOT NULL)")
    conn.execute("INSERT INTO users(email) VALUES ('archive@tbcmax.co.tz')")
    conn.execute("INSERT INTO content_items(slug) VALUES ('backup-sample')")
    conn.execute("INSERT INTO media_assets(sha256) VALUES ('abc123')")
    conn.commit()
    conn.close()


def test_sqlite_backup_restore_round_trip(tmp_path: Path):
    source = tmp_path / "source.db"
    restored = tmp_path / "restored.db"
    dest = tmp_path / "backups"
    _make_source(source)

    manifest = backup_restore.backup(f"sqlite:///{source}", dest)
    assert Path(manifest["backup"]).exists()
    assert manifest["table_counts"]["users"] == 1
    assert len(manifest["sha256"]) == 64

    result = backup_restore.restore(Path(manifest["backup"]), f"sqlite:///{restored}", force=True)
    assert result["integrity"] == "ok"
    conn = sqlite3.connect(restored)
    assert conn.execute("SELECT email FROM users").fetchone()[0] == "archive@tbcmax.co.tz"
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    conn.close()


def test_backup_refusal_for_production_url(tmp_path: Path):
    try:
        backup_restore._sqlite_path("postgresql+psycopg://db:secret@prod/tbcmax")
    except SystemExit as exc:
        assert "only supports" in str(exc)
    else:
        raise AssertionError("production URLs must be refused by the dev rehearsal tool")


def test_restore_refuses_to_overwrite_without_force(tmp_path: Path):
    source = tmp_path / "source.db"
    target = tmp_path / "target.db"
    _make_source(source)
    target.write_text("do not overwrite")
    manifest = backup_restore.backup(f"sqlite:///{source}", tmp_path / "backups")
    try:
        backup_restore.restore(Path(manifest["backup"]), f"sqlite:///{target}", force=False)
    except SystemExit as exc:
        assert "Refusing to overwrite" in str(exc)
    else:
        raise AssertionError("restore must refuse a non-empty target without force")
