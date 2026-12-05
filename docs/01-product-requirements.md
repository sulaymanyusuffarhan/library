# TBC MAX — Product Requirements Document (PRD)

**Organisation:** Tanzania Broadcasting Corporation (TBC)
**Product:** TBC MAX — OTT Streaming Platform + Digital Media Archive + Content Monetisation System
**Document status:** v1.0 — Phase 1 baseline
**Primary market:** Tanzania · **Secondary:** International audiences
**Infrastructure jurisdiction:** Tanzania (e-GA-approved hosting only)

---

## 1. Product summary

TBC MAX is a national streaming and digital-archive platform combining:

1. **Public streaming platform** — AVOD/SVOD/TVOD audience product (web first, mobile-ready, Smart TV later).
2. **Archive Management System** — secure staff portal for digitisation, cataloguing, rights management, preservation and publication of TBC's historical and contemporary media.
3. **Business & Administration Portal** — user/role management, catalogue, live channels, subscriptions, packages, advertising, sponsorship, TVOD, licensing, transactions, refunds, analytics, support, audit and system configuration.

## 2. Personas

| Persona | Description | Primary app |
|---|---|---|
| Public Viewer | Anonymous or registered free user; AVOD consumption | Public platform |
| Premium Subscriber | Paid SVOD/TVOD consumer | Public platform |
| Institutional User | School, university, hotel, corporate account | Public platform + Admin |
| Digitisation Officer | Registers tapes, runs digitisation, records QC | Archive System |
| Content Cataloguer | Metadata (Swahili + English), collections | Archive System |
| Rights & Copyright Officer | Rights status, licences, takedowns | Archive System |
| Publication Approver | Workflow approvals Draft → … → Published | Archive System |
| Content Editor / Business Development | Programming, sponsorships, licensing | Admin portal |
| Advertising Manager | Campaigns, budgets, performance | Admin portal |
| Finance Officer | Transactions, refunds, revenue reports | Admin portal |
| Customer Support Officer | Tickets, complaints, account help | Admin portal |
| Auditor | Read-only audit logs and reports | Admin portal |
| Super/System Administrator | Users, roles, configuration, monitoring | Admin portal |

## 3. Functional requirements (by area)

Requirement IDs are used across the roadmap (`docs/06`) and feature-status matrix (`docs/09`).

### 3.1 Identity & access (PH1)
- FR-AUTH-01 Email/password authentication with bcrypt hashing; no hardcoded credentials anywhere.
- FR-AUTH-02 JWT access tokens (short-lived) + stored refresh sessions (revocable).
- FR-AUTH-03 RBAC with 15 system roles and granular permissions; least privilege; roles configurable by Super Admin.
- FR-AUTH-04 Public self-registration (Public Viewer); staff accounts created only by administrators.
- FR-AUTH-05 MFA for privileged users (TOTP) — *Phase 6, adapter built in Phase 1 (flag field present).*
- FR-AUTH-06 Account suspension / access revocation with audit trail.
- FR-AUTH-07 Rate limiting on auth endpoints; strong password policy enforced server-side.

### 3.2 Content catalogue & publication (PH1–2)
- FR-CAT-01 Content items with full metadata (Swahili + English), seasons/episodes, contributors, categories, languages, genres, ratings.
- FR-CAT-02 Publication workflow enforced server-side: `draft → metadata_review → rights_review → technical_review → approved → published` (+ `unpublished`, `restricted`).
- FR-CAT-03 **Only published content with an active, permitted rights record is visible to the public** — enforced in API query layer, not the frontend.
- FR-CAT-04 Collections with historical period, department, provenance, collection identifiers.
- FR-CAT-05 Search with filters: title, category, year, language, programme, contributor, channel, content type.
- FR-CAT-06 Detail pages: artwork, descriptions, year, duration, genre, language, subtitles, cast, rating, access type, availability, related content.
- FR-CAT-07 Home shelves: featured banner, continue watching, trending, most watched, recently added, TBC originals, historical collections, recommended, live now, featured radio, premium exclusives, sponsored.
- FR-CAT-08 Favourites, watch history, continue-watching positions per user.

### 3.3 Archive & preservation (PH2)
- FR-ARC-01 Secure ingest: file validation (allowlist), checksum (SHA-256) at upload, storage classes (master / preservation copy / derivative / artwork / temp / backup).
- FR-ARC-02 Original masters are immutable — never overwritten; edits/transcodes create new assets.
- FR-ARC-03 Digitisation workflow: physical media register, operator, equipment, date, format, condition, QC reports, preservation location.
- FR-ARC-04 Rights register per item with statuses (TBC-owned, licensed, third-party, public-domain-verified, restricted, under review, unknown), territory, licence period, permitted uses, commercial-use flag, expiry, takedowns.
- FR-ARC-05 Preservation events log (integrity checks, migrations, restorations), multiple copies, scheduled integrity verification.
- FR-ARC-06 Media processing: probe, metadata extraction, thumbnails, HLS/DASH packaging via FFmpeg — asynchronous, retryable, failure-recoverable. No upscaling of archival content labelled as HD.

### 3.4 Commercial (PH4)
- FR-COM-01 Packages (Free, Premium, Family, International — names proposed, prices admin-configured) with entitlements, device limits, billing cycle.
- FR-COM-02 Subscriptions: activate, renew, cancel, expire, refund, reconcile.
- FR-COM-03 TVOD: one-time purchase, time-limited access windows, purchase history, expiry, refunds.
- FR-COM-04 Payment abstraction layer with adapters (M-Pesa, Airtel Money, Mixx by Yas, HaloPesa, bank gateways, international cards where approved). Sandbox adapter ships; live adapters require provider credentials + sandbox certification (see `docs/09`).
- FR-COM-05 Payment initiation, callback verification, transaction references, idempotency, reconciliation, refunds, failure handling, full payment audit trail. **No raw card data stored, ever.**
- FR-COM-06 Backend entitlement enforcement + signed, time-limited playback authorisation; device limits.
- FR-COM-07 Advertising: advertisers, campaigns (preroll/midroll/postroll/display), budgets, scheduling, impression/completion/CTR tracking, server-side ad-insertion adapter interface, performance reports.
- FR-COM-08 Licensing (historical/commercial footage), institutional/corporate/hotel accounts, sponsorships, PPV events — with contracts, territory, duration, payment tracking.

### 3.5 Live TV & radio (PH5)
- FR-LIVE-01 Channels (TBC 1, TBC 2, TBC Taifa where applicable) and radio stations configurable; **a channel goes live only when an authorised feed is configured** — no assumed feeds.
- FR-LIVE-02 HLS live delivery, audio quality selection, programme schedule / EPG, now-playing, live status indicator, graceful failover messaging.

### 3.6 Analytics & administration (PH1 partial, PH4/6 full)
- FR-ANA-01 Dashboard KPIs computed **only from real recorded transactions/events** — no sample numbers.
- FR-ANA-02 Recommendation baseline: category + behaviour + preferences.
- FR-ANA-03 Audit logging of all administrative operations; viewing history never exposed to unauthorised staff.
- FR-ANA-04 Capacity models and load testing (no invented concurrency figures).

### 3.7 Platform & compliance (all phases)
- FR-PLT-01 All production data in e-GA-approved Tanzanian hosting; separate dev/test/prod; secondary DR site in Tanzania.
- FR-PLT-02 No foreign SaaS for government content, customer data, payment records, archive metadata or auth records without formal approval.
- FR-PLT-03 Three distinct applications: public platform, archive admin, business admin.
- FR-PLT-04 Swahili + English UI and metadata; accessible contrast; responsive (mobile/desktop/tablet; Smart TV later).
- FR-PLT-05 OpenAPI documentation; automated tests; migrations; backup/DR procedures.

## 4. Non-functional requirements

- **Availability:** HA design (multi-zone within one approved DC first; DR site second). Targets set after capacity assessment — not invented.
- **Security:** OWASP ASVS-aligned; encryption in transit (TLS) and at rest; secret management via environment/secret store; MFA for privileged roles; rate limiting; upload scanning where supported.
- **Performance:** paginated APIs, DB indexes, caching layer (Redis) for shelves/hot queries, adaptive bitrate.
- **Operability:** Docker-based deployment; monitoring (Prometheus/Grafana), centralised logs; runbooks.
- **Data governance:** documented ownership, classification, retention, deletion; minimal personal data.

## 5. Out of scope for MVP (tracked, not forgotten)

Smart TV apps, MPEG-DASH (HLS first), server-side ad insertion with a real ad server, live satellite/encoder ingest, Keycloak federation, OpenSearch, Kubernetes. Each has an adapter/interface prepared so it can be swapped in without redesign.

## 6. Acceptance criteria (summary — full test matrix in `docs/09`)

- Restricted/unpublished content returns 404/403 through **direct API calls and guessed URLs**.
- Original masters unchanged after any processing (checksum re-verification test).
- Duplicate payment callbacks and replayed idempotency keys never double-charge or double-activate.
- Every admin mutation writes an audit-log entry.
- All Phase-1 acceptance tests pass in CI before the phase is marked complete.
