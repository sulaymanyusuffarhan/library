# 12 — Data Governance & Privacy

## Data classes and retention

| Class | Examples | Retention | Disposal |
|---|---|---|---|
| **personal** | users, viewing history, watch progress, device records | Life of account + account deletion | Delete or anonymise on account closure; viewing history not disclosed to staff |
| **financial** | transactions, refunds, invoices, payment references | 7 years (statutory) | Immutable after settlement; corrections only via refunds |
| **archive** | media masters, preservation copies, metadata, rights records | Permanent (national heritage) | Never destroyed; masters immutable |
| **audit** | audit_logs, publication approvals | 7 years | Append-only |
| **operational** | playback session telemetry (aggregate), job logs, health events | 90 days | Rolling purge |

## Data residency

All production data — user records, archive metadata, payment records, authentication records — resides in
e-GA-approved hosting inside Tanzania. No foreign SaaS may hold government or citizen data without formal
government approval (Part B/G constraint; see [docs/08](08-ega-compliance-checklist.md)).

## Viewing history access rules

- A viewer can list their own history (`/catalog/history`) and continue-watching state.
- Staff analytics consume **aggregate** figures only (top programmes, geo counts, watch totals).
- Individual viewing histories are not exposed to support or business roles; there is no admin endpoint
  that lists another user's history.

## Rights & provenance (archive governance)

Every archive item carries a `rights_records` entry: status, owner, territory, licence window, permitted
uses, provenance notes. Digitisation records preserve source description, operator, equipment and checksum
of the original carrier where known. Original masters are never overwritten; preservation masters are kept
separate from access copies.

## Publication integrity

Public visibility is a **compound gate**: published status + rights publicly permitted + licence window
covering now + availability flag. All transitions are attributed (user + timestamp) in
`publication_approvals` and the audit log.

## Personal data posture (Tanzania)

- Collection minimisation: no national ID, no payment PAN storage, no location tracking beyond coarse
  country resolution at playback time (aggregate only).
- Consent: registration terms + privacy notice placeholders must be legal-approved before go-live.
- Deletion: account deletion path must anonymise personal-class rows while preserving financial/audit
  records (statutory retention overrides).
- Cross-border transfer: none by design. Any future processing outside Tanzania requires formal approval —
  this is a governance gate, not a configuration toggle.

## Roles touching personal data

| Role | Sees |
|---|---|
| viewer | Own profile, own history, own subscriptions |
| customer_support_officer | Account status, own tickets (no viewing history) |
| finance_officer | Financial records (no viewing history) |
| auditors | Aggregate analytics + audit logs (no raw histories) |
| super/system admin | System config + audit; user management with audit trail |

## Backup data handling

Backups contain production data and are therefore treated as the same class as their source (see
[docs/16](16-backup-dr-manual.md)). Backup storage stays in-country; encryption at rest is required;
restore drills are part of the DR manual.
