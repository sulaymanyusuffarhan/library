# 29 — Live Broadcasting Runbook (Phase 5)

**Public source of truth:** the six TBC stations listed in the TBC station directory supplied by the project owner. No other feed is assumed.

| Public name | API slug | Kind | Feed status |
|---|---|---|---|
| TBC 1 | `tbc1` | TV | Offline until Broadcast Ops supplies an authorised URL and it passes a check |
| TBC 2 | `tbc2` | TV | Offline until authorised and checked |
| TBC Safari | `safari` | TV | Offline until authorised and checked |
| TBC Taifa | `tbc-taifa` | TV | Offline until authorised and checked |
| Bongo FM | `bongofm` | Radio | Offline until authorised and checked |
| TBC International | `tbcintl` | TV | Offline until authorised and checked |

## Architecture

```
TBC encoder/origin → authorised feed URL → staff check-feed (HTTP HEAD) → ChannelHealthCheck row
                                                   │
                                                   ├─ healthy → Channel.stream_status=online → public HLS player
                                                   └─ failure → offline/error → player blocked + ops alert
```

- Internal stream details are never promised to viewers. The public API exposes the HLS URL only while a channel is `is_active=true`, a URL is configured and the latest check is `online`.
- Every check is persisted for audit and uptime calculation (`/api/v1/admin/channels/health`).
- Live playback sessions heartbeat every 30 seconds; `active_viewers` counts heartbeats in the last 90 seconds.
- EPG blocks cannot overlap per channel; management is staff-only and audited.

## Operator procedure

1. Broadcast Ops emails the authorised ingest/playback URL through the approved change process.
2. Staff opens Staff Portal → **Live Channels & Radio**, pastes the URL, selects **Set feed** (status resets to offline).
3. Staff selects **Check feed**. Only a healthy HTTP response flips the channel online; the row in the health table is retained.
4. Broadcast Ops creates/validates the EPG blocks. Public schedule renders `now_playing` automatically.
5. During incidents, staff posts the channel offline by clearing `is_active` or the feed URL; the public player and live session start both fail closed.

## Alert thresholds (wire into monitoring)

- Any `error` check → page on-call within 5 minutes.
- Two consecutive `error` checks → automatic failover messaging; Broadcast Ops + ICT joint bridge.
- `active_live_sessions` drops to zero unexpectedly for a normally watched channel → investigate CDN/origin within 10 minutes.
- EPG gap >15 minutes for an online channel → warn scheduling desk.

## Acceptance criteria and test evidence

Automated: `backend/tests/test_live_broadcast.py` (health persistence, failure handling, EPG overlap/update/delete, live session heartbeat, concurrency freshness, offline fail-closed, public URL hiding). Public players use HLS.js with native-HLS fallback, error recovery and session heartbeats (`web/src/components/HlsPlayer.tsx`, `web/src/pages/Live.tsx`).

Not complete yet: real authorised feeds, encoder specs, DR feed, Broadcast Ops sign-off, and production ABR ladder validation — tracked in `docs/09-feature-status.md`.
