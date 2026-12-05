"""Transcode worker: claims queued jobs and runs them.

Usage:
    python -m scripts.media_worker            # loop forever (dev orchestration)
    python -m scripts.media_worker --once     # one tick, then exit
    python -m scripts.media_worker --interval 10 --limit 5

Requires FFmpeg on PATH (or FFMPEG_PATH configured) to do real work; without it,
claimed jobs park explicitly in status="blocked" with the reason recorded —
they are never silently dropped and never reported as success.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import get_settings  # noqa: E402
from app.db import get_sessionmaker  # noqa: E402
from app.services import media as media_service  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="TBC MAX media transcode worker")
    parser.add_argument("--once", action="store_true", help="process due jobs once and exit")
    parser.add_argument("--interval", type=float, default=5.0, help="seconds between ticks (loop mode)")
    parser.add_argument("--limit", type=int, default=10, help="max jobs per tick")
    args = parser.parse_args()

    settings = get_settings()
    print(f"media_worker: env={settings.APP_ENV} ffmpeg_available={media_service.ffmpeg_available()}")
    session_factory = get_sessionmaker()

    while True:
        db = session_factory()
        try:
            n = media_service.process_due_jobs(db, limit=args.limit)
            if n:
                print(f"media_worker: processed {n} job(s)", flush=True)
        finally:
            db.close()
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
