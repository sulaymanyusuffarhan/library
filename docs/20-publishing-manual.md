# 20 — Publishing Manual (Editorial Workflow)

Audience: content editors, rights officers, technical reviewers, publication approvers.

## The gate model

An item becomes visible on the public platform only when **all** of these hold — enforced server-side at
the query layer, not in the frontend:

1. `status = published`
2. Rights record status ∈ {tbc_owned, licensed, public_domain_verified} with a licence window covering now
3. Availability flag = available
4. (For live items) channel online status from a verified feed

Any failure ⇒ the item returns **404** publicly (it does not exist to unauthorised users) and disappears
from shelves and search immediately.

## Workflow steps

| Stage | Who | What happens |
|---|---|---|
| 1. Draft | Cataloguer/editor | Create item, bilingual metadata, attach assets, set access type (free/premium/ppv) and pricing |
| 2. Submit | `content.edit` | Item enters `metadata_review`; submission is attributed + audited |
| 3. Metadata review | Reviewer | Check titles (SW/EN), synopsis, category, ratings, contributors, subtitles. Advance → `rights_review`; return → draft with comment |
| 4. Rights review | Rights officer | Verify rights record, territory, licence window, provenance. Advance → `technical_review`; block if rights unclear |
| 5. Technical review | Reviewer/tech | Check probe results, rendition completeness, checksums, no-upscaling compliance. Advance → `approved` |
| 6. Approval | `content.approve` | Final editorial sign-off, recorded as a `publication_approvals` row |
| 7. Publication | `content.publish` | Item goes live on the public platform; audit entry `content.publish` |

Separation of duties: approvers and publishers are distinct permissions; reviewers cannot advance past
their own stage's boundary without the matching permission.

## Editing published items

- Minor metadata edits do not unpublish; changes are versioned through the audit log.
- Changing **access type, pricing, or rights** on a published item requires rights/publication permissions
  and is audited.
- **Takedown**: `restrict` (rights.manage) or `unpublish` (content.publish) removes public visibility
  immediately; both require a comment (reason) which is stored.

## Scheduling & availability

- Availability flag toggles public presence without deleting records.
- Items scheduled for future release stay `approved` until published.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Item approved but not public | Rights not publicly permitted, or licence window expired | Rights officer updates/extends the record |
| Item vanished after edit | Rights changed to restricted/unknown | Review rights history in the audit log |
| Search finds nothing for a published item | Category/language filter mismatch, or availability=unavailable | Check filters and flags |
| 404 on detail page | Status not published, or item restricted | Check status badges in staff portal |

## Compliance notes

- Every publish/unpublish/restrict action is attributable and retained 7 years.
- Restricted content must never appear in public search results or shelves — this is tested
  (rights/publication gate tests) and enforced at the query layer.
