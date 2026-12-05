# 18 — Admin Manual (Staff Portal Operations)

Audience: TBC MAX system administrators, super administrators and support staff using the staff portal
(`admin/`, port 5174 in dev). The staff portal is **separate from the public platform** and requires a
staff account.

## Signing in

1. Open the staff portal URL (production: internal network / approved access path).
2. Sign in with your TBC email and password. Accounts are created only by a Super Administrator.
3. Your visible menu reflects your permissions — least privilege by design. If you need a capability you
   do not see, request it from your role owner; role changes are audited.
4. Sessions expire (~30 min access token; refresh sessions revocable). Suspended accounts are locked
   immediately — contact the system administrator.

## Dashboard

The dashboard shows **only real recorded figures**: registered users, active subscribers, MRR, revenue by
kind (subscriptions, TVOD, advertising, licensing, institutional), conversion rate, payment success rate,
playback totals, top programmes/stations, geo distribution. A fresh system shows zeros — that is correct,
not an error. Never quote dashboard figures without their generated-at timestamp.

## Content & archive operations

See the [Archive Manual](19-archive-manual.md) and [Publishing Manual](20-publishing-manual.md) for
workflow detail. In the portal:

- **Content & Archive** lists items with status badges; filters by status and search.
- The **Workflow** column shows only the actions your permissions allow (submit / pass review / approve /
  publish / unpublish / restrict). Each action asks for an optional comment, which is stored with the
  approval record.
- **Rights** opens the rights record; updating it requires `rights.manage`. Changing rights to a
  non-publicly-permitted status instantly removes the item from public visibility (server-side gate).

## Users & roles

- Search users; view roles, status, last login.
- Suspend/reactivate accounts (audited; revokes active sessions).
- Create staff accounts (Super Administrator): pick a role; a **one-time password** is shown once and must
  be handed over securely — it is never stored in plain text and cannot be re-displayed.

## Billing operations

- **Transactions**: filter by kind/status; status summary cards; refund succeeded transactions
  (`refund.process` permission, reason required). Refunds revoke the matching subscription/PPV entitlement
  and are audited. Financial records are immutable otherwise.
- **Reconciliation**: surfaces payments stuck in initiated/pending over 24 h and TVOD purchases without a
  live entitlement — resolve with the payment provider team.
- **Packages**: view pricing/limits. Production pricing is set by finance; development values are fixtures.

## Live channels

- Channels are **never assumed live**. Configure the authorised feed URL, then run **Check feed** — the
  platform probes the source and only marks it online on a healthy response. Editing the URL resets the
  channel to offline.
- Deactivating a channel removes it from public listings immediately.

## Audit logs

Read-only trail of administrative operations (append-only, 7-year retention). Filter by action/entity.
If you spot an action you did not perform, escalate immediately — do not attempt to "fix" records;
financial and audit data are immutable by design.

## Incident quick-reference

| Symptom | First step |
|---|---|
| User locked out | Check suspension status → reactivate if legitimate; audit shows who did it |
| Item missing from public site | Check status + rights record — publication gate is by design |
| Payment stuck | Reconciliation tab → provider reference → provider team |
| Channel offline | Check feed probe result → TBC Broadcast Ops for the authorised feed |
| Suspected fraud | Freeze via suspension + preserve audit entries; escalate to security |
