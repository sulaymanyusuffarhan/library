"""Prometheus text exposition for TBC MAX.

The endpoint is intentionally disabled unless METRICS_TOKEN is set in the
environment. Scrapes must present the token as `Authorization: Bearer` or in
`X-Metrics-Token`; deployment docs restrict this endpoint to the monitoring
network/namespace.
"""
from __future__ import annotations

import datetime as dt

from fastapi import HTTPException
from sqlalchemy import func, select, text

from .config import get_settings
from .db import get_sessionmaker
from .models import Channel, PlaybackSession, Transaction, utcnow


def render_metrics() -> tuple[str, bool]:
    Session = get_sessionmaker()
    db = Session()
    try:
        db.execute(text("SELECT 1"))
        db_up = 1
    except Exception:  # noqa: BLE001 - metrics must still expose DB failure
        db_up = 0
    now = utcnow()
    cutoff = now - dt.timedelta(seconds=90)
    lines = [
        "# HELP tbcmax_app_info TBC MAX API build information.",
        "# TYPE tbcmax_app_info gauge",
        f'tbcmax_app_info{{version="0.1.0",env="{get_settings().APP_ENV}"}} 1',
        "# HELP tbcmax_database_up Database reachability.",
        "# TYPE tbcmax_database_up gauge",
        f"tbcmax_database_up {db_up}",
    ]
    if db_up:
        for kind in ("tv", "radio"):
            for status in ("online", "offline", "error"):
                count = db.execute(select(func.count(Channel.id)).where(Channel.kind == kind, Channel.stream_status == status, Channel.is_active.is_(True))).scalar_one()
                lines.append(f'tbcmax_channels{{kind="{kind}",status="{status}"}} {count}')
        active = db.execute(select(func.count(PlaybackSession.id)).where(
            PlaybackSession.channel_id.isnot(None), PlaybackSession.ended_at.is_(None),
            ((PlaybackSession.last_heartbeat_at.isnot(None) & (PlaybackSession.last_heartbeat_at >= cutoff)) |
             ((PlaybackSession.last_heartbeat_at.is_(None)) & (PlaybackSession.started_at >= cutoff))),
        )).scalar_one()
        lines.append("# HELP tbcmax_live_sessions_active Live sessions with a heartbeat in the last 90 seconds.")
        lines.append("# TYPE tbcmax_live_sessions_active gauge")
        lines.append(f"tbcmax_live_sessions_active {active}")
        for status, count in db.execute(select(Transaction.status, func.count(Transaction.id)).group_by(Transaction.status)).all():
            lines.append(f'tbcmax_transactions_total{{status="{status}"}} {count}')
    db.close()
    return "\n".join(lines) + "\n", bool(db_up)

