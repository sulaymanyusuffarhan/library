# 14 — Government Hosting Requirements (e-GA)

This checklist consolidates the infrastructure obligations for TBC MAX under e-GA (e-Government Agency)
rules. **Every item is a gate: if a requirement cannot be met, the conflict is escalated — never bypassed.**

## 1. Data residency

| # | Requirement | Status / action |
|---|---|---|
| 1.1 | All production data resides in Tanzania | Required. Dev/staging may be local only with synthetic/anonymised data |
| 1.2 | Government data in e-GA-approved hosting environment | To be contracted — see 14-3 |
| 1.3 | No foreign cloud (AWS/Azure/GCP), foreign object storage, or foreign CDN as mandatory dependency | Design enforces this: storage/payment/CDN are adapter interfaces with in-country implementations |
| 1.4 | Secondary DR environment inside Tanzania | Required before production go-live |

## 2. Repositories & environments

| # | Requirement | Status |
|---|---|---|
| 2.1 | Government-approved source code repository | Pending TBC designation |
| 2.2 | Government-approved deployment environments | Pending |
| 2.3 | Production / development / testing strictly separated | Enforced by configuration (APP_ENV, separate DBs, seed guard) |

## 3. Hosting provider selection (pending formal approval)

Compliant candidate classes (selection is TBC/e-GA's decision, not a platform dependency):
1. **e-GA National Data Centre** (government data centre) — primary candidate.
2. TBC's own licensed data centre, registered with e-GA.
3. A locally licensed ISP/hosting provider operating in-country with e-GA approval.

**If a proposal requires foreign infrastructure:** document the conflict, propose the in-country
alternative (e.g. MinIO cluster instead of S3, local CDN instead of CloudFront), and route through the
government approval process. Silent substitution or "temporary" foreign usage is prohibited.

## 4. Security requirements

| # | Requirement | Implementation |
|---|---|---|
| 4.1 | RBAC with least privilege | 35 permissions × 15 roles; staff portal separate from public app |
| 4.2 | No hardcoded credentials anywhere | Environment/secret store only; `.env` gitignored; tests use ephemeral secrets |
| 4.3 | Auditable admin operations | Append-only audit logs, 7y retention |
| 4.4 | Encrypted transport | TLS at edge; HSTS |
| 4.5 | Encrypted data at rest | PostgreSQL + object storage encryption; backups encrypted |
| 4.6 | MFA for privileged roles | Phase 6 pre-go-live (TOTP; interface prepared for Keycloak/OIDC) |

## 5. Content & media obligations

| # | Requirement | Implementation |
|---|---|---|
| 5.1 | Preserve original masters | Immutable masters, write-once class, checksums; never overwritten |
| 5.2 | Preservation separate from access copies | `preservation` storage class distinct from `derivatives` |
| 5.3 | Rights cleared before publication | Compound gate at query layer; restricted content 404s |
| 5.4 | No fabricated content/feeds | Seed data explicitly marked dev samples; channels need configured+checked feeds |

## 6. Approvals evidence to collect (Phase 6)

- [ ] e-GA hosting approval certificate for the production environment
- [ ] DR site approval
- [ ] Repository access review / approval
- [ ] Penetration test report (pre-go-live)
- [ ] Data protection impact assessment (personal-class data)
- [ ] Payment provider regulatory references (Bank of Tanzania context) for each activated provider
- [ ] NECTA/e-GA service continuity commitments mapping

See [docs/08-ega-compliance-checklist.md](08-ega-compliance-checklist.md) for the mapping table and
status of each Part B/G requirement.
