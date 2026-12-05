# TBC MAX — System Architecture

**Status:** v1.1 (Phase 5/6 update) · **Jurisdiction:** Tanzania (e-GA-approved hosting only)

## 1. Context

TBC MAX comprises three applications over one API platform and one media plane:

```mermaid
flowchart LR
    subgraph Users["Audience & Staff"]
        V[Public viewers\nmobile / desktop / tablet]
        S[Archive staff\nDigitisation, Cataloguers, Rights officers]
        B[Business staff\nFinance, Ads, Support, Admin]
    end

    subgraph TZ["Tanzania — e-GA approved hosting environment"]
        subgraph Edge["Edge / Delivery zone"]
            NGX[Reverse proxy + TLS\nnginx/Caddy, rate limiting]
            CACHE[Cache layer\nRedis (prod)]
            CDN[TZ ISP / telecom caching partners\napproval-gated]
        end
        subgraph App["Application zone"]
            WEB[web/ — Public streaming SPA]
            ADM[admin/ — Staff portal SPA\nArchive + Business modules, RBAC-separated]
            API[backend/ — FastAPI\nREST /api/v1, OpenAPI]
            WORK[Worker process\nJobs: transcode, probe, integrity]
        end
        subgraph Data["Data zone"]
            PG[(PostgreSQL 16\nprimary)]
            REDIS[(Redis\ncache/queue prod)]
            MINIO[(MinIO cluster\nmasters | preservation | derivatives | artifacts | temp | backups)]
        end
        subgraph Ops["Operations zone"]
            MON[Prometheus + Grafana\n+ log aggregation]
            BKU[Backup service\nencrypted, offsite-in-TZ]
        end
    end

    subgraph Live["Live plane (Phase 5)"]
        FEED[TBC Broadcast Ops
authorised HLS feeds]
        CHK[check-feed probes
ChannelHealthCheck rows]
    end

    subgraph DR["Secondary DR environment (Tanzania)"]
        DBR[(DB replica / restore target)]
        DBK[(Media replica / restore target)]
    end

    subgraph EXT["External (adapter-gated, approval required)"]
        PAY[Mobile money & banks\nM-Pesa, Airtel, Mixx, HaloPesa, gateways]
        ADS[Ad servers / SSAI]
        IDP[Keycloak (future federation)]
    end

    V --> NGX --> WEB & ADM
    WEB & ADM -->|HTTPS /api/v1| NGX --> API
    API --> PG & REDIS & MINIO
    WORK --> PG & MINIO
    API <-->|callbacks, webhooks| PAY
    API <--> ADS
    FEED --> CHK --> API
    MON --> API & PG & MINIO & WORK
    BKU --> PG & MINIO
    PG -.replication.-> DBR
    MINIO -.replication.-> DBK
```

## 2. Applications

| App | Path | Audience | Notes |
|---|---|---|---|
| Public streaming platform | `web/` | Viewers | React+TS SPA; shelves, search, detail, watch, account |
| Staff portal (archive + business) | `admin/` | TBC staff | RBAC-separated modules; archive workflow + business admin; deployed as one app (ADR-011), network boundaries enforceable at proxy; TOTP MFA gate for staff |
| API backend | `backend/` | Both + workers | FastAPI, single codebase, permission-scoped routers |

## 3. Infrastructure zones (per specification Part G)

1. **Production application environment** — API, workers, SPA bundles behind reverse proxy.
2. **Production media storage** — MinIO cluster; object-lock on `masters` bucket class.
3. **Database environment** — PostgreSQL primary + streaming replica; PITR backups.
4. **Internal archive administration environment** — staff portal + archive API scopes; restricted network segment (proxy ACLs), MFA mandatory.
5. **Development environment** — Compose; SQLite/local-disk defaults.
6. **Testing/staging** — isolated; seeds only synthetic data.
7. **Secondary DR (Tanzania)** — same topology; async DB replica + nightly encrypted media/DB backups; restore runbooks tested quarterly.

Network boundaries: zones separated by firewall rules; only the reverse proxy is internet-facing; staff segment requires VPN/proxy allowlist + MFA.

## 4. Request & entitlement flow (playback)

```mermaid
sequenceDiagram
    participant W as web/ (player)
    participant A as API (FastAPI)
    participant DB as PostgreSQL
    participant M as MinIO / media origin

    W->>A: GET /catalog/{slug} (JWT optional)
    A->>DB: content + rights + entitlement check
    A-->>W: metadata, access_type, can_play reason
    W->>A: POST /playback-token (content_id, device_id)
    A->>DB: verify status=published AND rights active AND (free|sub|ppv) AND device limit
    A-->>W: signed, time-limited HLS playlist token (HMAC, exp)
    W->>M: GET /hls/{asset}/master.m3u8?token=...
    M-->>W: segments (token validated at edge/origin)
```

Entitlement is enforced **server-side only**; the UI merely reflects `can_play`. Signed tokens are short-lived (minutes) and bound to user+device+asset.

## 5. Media pipeline (ADR-009)

`upload → validate (type/size/magic) → SHA-256 checksum → store as master (immutable) → probe (ffprobe) → enqueue rendition/HLS jobs → worker transcodes to derivatives bucket → register renditions → publish-ready`

- Storage classes: `masters` (object-lock), `preservation`, `derivatives` (HLS ladders, audio bitrates), `artifacts` (thumbnails, posters, waveforms, subtitles), `temp` (scratch, lifecycle-deleted), `backups`.
- Rendition ladder derived from probed quality; archival SD sources never upscaled-and-labelled-HD.
- Jobs durable in DB, retry with backoff, idempotent, failure states inspectable; FFmpeg absence parks jobs as `blocked` with reason.
- Scheduled integrity verification re-hashes masters and records `PreservationEvent`.

## 6. Security architecture (summary — full detail Phase 6)

- **AuthN:** bcrypt; JWT access (30 min) + revocable refresh sessions; staff TOTP MFA enforced (all staff roles receive an enrollment/challenge instead of a session); rate-limited auth endpoints; strong password policy.
- **AuthZ:** DB-driven RBAC, 15 roles, ~40 permission codenames; every mutating endpoint declares `require_permission(...)`; public content visibility filtered in the query layer (published + rights-active only).
- **Data:** TLS in transit; at-rest encryption via storage/DB-level encryption in approved environment; secrets only via environment/secret store — none in the repository; no raw card data ever stored (adapter payloads minimised and tokenised by provider reference).
- **Audit:** append-only `audit_logs` for all admin mutations (actor, action, entity, before/after summary, IP, timestamp).
- **OWASP:** validation via Pydantic; parameterised ORM; CSP + hardened headers at proxy; upload allowlists + size caps + optional malware-scan hook; IDOR protection by ownership/permission checks; no stack traces to clients.
- **Ops:** backup encryption; vulnerability management cadence; incident log table/process.

## 7. Capacity planning (model, not invented figures)

Egress bandwidth model: `peak_concurrent_viewers × avg_bitrate × headroom(1.5)`.

| Scenario | Concurrent viewers | Avg bitrate | Peak egress | Storage growth note |
|---|---|---|---|---|
| Initial | 2,000 | 2.5 Mbps (ABR mid) | ~7.5 Gbps | ~50 TB library + 2× masters |
| Growth | 10,000 | 3.0 Mbps | ~45 Gbps → needs TZ ISP peering/caching | +100 TB/yr archival ingest |
| Large scale | 50,000+ | 3.0 Mbps | ~225 Gbps → multi-CDN (approval-gated) + K8s assessment | tiered storage + lifecycle |

Transcoding throughput: 1 worker ≈ N× realtime on 4 vCPU (measure in Phase 6); workers scale horizontally via the shared job table. **No maximum-audience claim is made until load tests (Phase 6) evidence it.** Full plan expands in `docs/17-infrastructure-capacity-plan.md` (Phase 6 deliverable).

## 8. Technology register

| Concern | MVP | Production target | Approval gate |
|---|---|---|---|
| Frontend | React 18 + TS (Vite) SPA | + Next.js/SSR for public SEO pages (ADR-002) | e-GA infra review |
| Backend | FastAPI + SQLAlchemy | same | — |
| Database | PostgreSQL 16 (SQLite in dev) | + replica, PITR | — |
| Object storage | Local disk (dev) | MinIO in approved DC | storage design approval |
| Cache/queue | In-process + DB jobs | Redis + separate worker | — |
| Identity | Built-in JWT/RBAC | Keycloak federation option | approved identity platform |
| Media | FFmpeg (adapter) | same + hardware accel eval | licensing review |
| Search | SQL indexed | PG FTS → OpenSearch if justified | OpenSearch approval |
| Monitoring | /health, structured logs | Prometheus + Grafana + logs | — |
| Packaging | Dockerfiles + Compose | K8s only if justified | — |


## Live plane (Phase 5)

```mermaid
flowchart TB
    ENC[TBC encoder/origin
supplied by Broadcast Ops] -->|authorised HTTPS HLS| CHK[staff check-feed probe]
    CHK -->|result persisted| HCH[(channel_health_checks)]
    CHK -->|healthy only| ON[Channel: online]
    ENC --> VIEW[HLS.js player
tokenless live stream URL]
    VIEW --> HB[playback session heartbeat]
    HB --> MON[Fresh-session count 90s]
    MON --> ADM[Staff health panel + /metrics]
```

- Public catalogue lists the six TBC stations but hides HLS URLs until a channel is active, configured and healthy.
- Feed probes are HTTP(S) only, no userinfo, no redirects to file/localhost; every probe is persisted.
- Live playback is intentionally not behind playback tokens (broadcaster feeds are public station streams), but viewer sessions are recorded for monitoring; rights-restricted viewing is untouched.
- Deployment approval for live operations remains gated on Broadcast Ops sign-off (docs/28, docs/29).
