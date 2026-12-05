# TBC MAX — Risk Register

**Review cadence:** monthly (engineering) + per phase gate. Likelihood/Impact: L/M/H.

| ID | Risk | L | I | Mitigation | Owner | Status |
|---|---|---|---|---|---|---|
| R-01 | e-GA hosting approval delayed → no compliant production environment | M | H | Start approval pack early (`docs/08`); all components chosen from approved/locally-deployable software; no foreign SaaS hard dependency; dev proceeds on local infrastructure | TBC Infra + PM | Open |
| R-02 | Payment provider credentials/sandbox access unavailable → monetisation blocked at launch | H | H | Adapter architecture ships with sandbox double; launch fallback: manual reconciliation flow for bank transfers; activation tracked in `docs/09` | Finance + Eng | Open |
| R-03 | Live feeds not available for channels → Live TV/Radio empty at launch | M | M | Channel config ships with `offline` status; channels go live only with authorised feeds; no fake streams | Broadcast Ops | Open |
| R-04 | Archival rights unclear; publishing restricted material unlawfully | M | H | Rights gate enforced in API (unpublished/restricted never public); default status `under_review`/`unknown`; Rights Officer sign-off stage in workflow; takedown workflow | Rights Office | Mitigated (control implemented) |
| R-05 | Master files damaged/lost during digitisation & transcoding | L | H | Immutable masters (never overwritten), SHA-256 at ingest + scheduled integrity verification, multiple preservation copies, object-lock, backups in TZ | Archive | Mitigated (control implemented) |
| R-06 | Low-quality archival sources upscaled and mislabelled | M | M | Rendition ladder derived from probe; no upscale-to-HD policy; technical review stage | Archive | Control documented |
| R-07 | Foreign CDN/SaaS creeps in for convenience → compliance breach | M | H | ADR-005 policy; dependency review in CI; approval gate for any external provider | Eng lead | Control documented |
| R-08 | Traffic growth exceeds single-node capacity | M | M | Capacity model (`docs/03` §7); stateless API scales horizontally; Redis caching; TZ ISP caching partners; load tests in Phase 6 evidence thresholds | Eng + Infra | Open |
| R-09 | Transcode backlog starves publishing | M | M | Durable job queue, retries, horizontal workers, priority classes (newest first), blocked-state visibility | Eng | Mitigated (design) |
| R-10 | Credential/secret leakage | L | H | No secrets in repo (env-only, `.env.example` templates); bcrypt; JWT short TTL + revocable sessions; MFA for privileged roles pre-go-live; secret management in approved env | Eng + Sec | Control implemented (MFA pending Phase 6) |
| R-11 | Insider misuse of archive/admin access | M | H | Least-privilege RBAC, audit logs on every mutation, session monitoring, suspension workflow, Auditor role read-only | Sec | Mitigated |
| R-12 | Personal data over-collection / viewing-history exposure | M | H | Minimal collection; history confidential; no staff permission exposes personal histories by default; retention policy documented | Data governance | Control implemented |
| R-13 | Duplicate/double payment processing | M | H | Idempotency keys, unique provider_ref, callback signature verification, reconciliation job, tests for replay | Eng | Mitigated (tests green) |
| R-14 | Single point of failure (no DR initially) | M | H | DR design in-zone-2 from Phase 1 docs; nightly encrypted backups; restore runbook tested quarterly (Phase 6) | Infra | Open |
| R-15 | Key person dependency / skills gap | M | M | Documented architecture + ADRs; runbooks per spec Part O; CI tests as living documentation | PM | Open |
| R-16 | Swahili/English quality issues in UI & metadata | M | M | i18n from day 1 (both fields on all metadata); bilingual reviewers in UAT | Product | Control implemented |
| R-17 | Smart TV requirement arrives without design headroom | L | M | SPA architecture + future SSR/TV apps share API; navigation componentised for D-pad focus model | Eng | Accepted |
| R-18 | Kubernetes/Kafka over-engineering inflates opex | M | M | ADR-006/012: DB-backed queue + Compose first; complexity gates require measured justification | Eng lead | Control documented |

## Escalation
- H/H risks escalate to TBC steering committee immediately and at every phase gate.
- Any change touching data residency, external providers, or payment handling requires e-GA re-confirmation before deploy.
