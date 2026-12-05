#!/usr/bin/env python
"""Production-readiness preflight. This is a gate, not an approval.

Exits non-zero and prints a JSON report when any mandatory production control is
missing. It deliberately contains no bypass flag: deployment approval is a
human/e-GA decision (docs/28-production-deployment-approval-pack.md).
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

REQUIRED_SECRETS = ("SECRET_KEY", "PLAYBACK_SECRET", "METRICS_TOKEN")


def check(name: str, ok: bool, detail: str) -> dict:
    return {"check": name, "ok": bool(ok), "detail": detail}


def main() -> int:
    env = os.environ.get("APP_ENV", "development")
    database_url = os.environ.get("DATABASE_URL", "")
    storage_backend = os.environ.get("STORAGE_BACKEND", "")
    cors = os.environ.get("CORS_ORIGINS", "")
    checks = [
        check("APP_ENV=production", env == "production", f"APP_ENV is {env!r}"),
        check("DATABASE_URL uses PostgreSQL", database_url.startswith("postgresql"), "sqlite/local databases are not production stores"),
        check("STORAGE_BACKEND=s3", storage_backend == "s3", "local filesystem is not an approved production media store"),
        check("CORS_ORIGINS configured and not localhost", bool(cors.strip()) and "localhost" not in cors and "127.0.0.1" not in cors, f"CORS_ORIGINS={cors!r}"),
    ]
    for secret in REQUIRED_SECRETS:
        value = os.environ.get(secret, "")
        checks.append(check(f"{secret} strong", len(value) >= 32, "required in the secret store; >=32 chars"))
    ffmpeg = os.environ.get("FFMPEG_PATH", "ffmpeg")
    ffprobe = os.environ.get("FFPROBE_PATH", "ffprobe")
    ffmpeg_bin = Path(ffmpeg)
    ffprobe_bin = Path(ffprobe)
    checks.append(check("ffmpeg available", ffmpeg_bin.exists() and os.access(ffmpeg_bin, os.X_OK) or bool(shutil.which(ffmpeg)), ffmpeg))
    checks.append(check("ffprobe available", ffprobe_bin.exists() and os.access(ffprobe_bin, os.X_OK) or bool(shutil.which(ffprobe)), ffprobe))
    report = {"approved_for_production": all(c["ok"] for c in checks), "checks": checks,
              "note": "Technical preflight only. e-GA approval and business sign-off are mandatory even when all checks pass."}
    print(json.dumps(report, indent=2))
    return 0 if report["approved_for_production"] else 1


if __name__ == "__main__":
    sys.exit(main())
