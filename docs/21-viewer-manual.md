# 21 — Viewer Manual (Public Platform)

Audience: TBC MAX viewers. Swahili-first, English available — switch languages from the header.

## Getting started

1. Open the TBC MAX public platform.
2. Browse without an account: free (AVOD) content, live channels with verified feeds, and public catalogue
   pages are available to everyone.
3. Create a free account (email + password, minimum 10 characters with letters and numbers) to unlock
   Continue Watching, favourites and personalised shelves.

## What you can watch

| Access | What it means |
|---|---|
| **Free (AVOD)** | Watch at no cost; supported by advertising |
| **Premium (SVOD)** | Monthly/annual subscription; ad-free catalogue, more devices |
| **TVOD (pay-per-view)** | Buy a single event/film; access for the purchase window (typically 72 hours) |

## Live TV & radio

- The **Live** section lists TV channels and radio stations.
- A channel appears live only when TBC has activated its authorised feed. If a channel shows *offline*,
  the source is not available right now — this is accurate status, not an error.
- **TV Guide** (`/tv-guide`) shows the daily EPG grid: pick a date, filter by TV/radio, move the 4-hour
  window with the arrows. Red line marks the current time. Development builds show clearly-marked fixture
  listings only.

## Playback

- Press **Watch/Listen** on any item you are entitled to. Playback is authorised securely: your session is
  checked server-side before the player is granted a short-lived, signed authorisation.
- If you see a lock notice instead of playback, you need a subscription, a purchase, or you are signed out.
- **Devices:** subscriptions allow a limited number of simultaneous devices (shown on your plan). Starting
  playback on too many devices will ask you to stop one.

## Your account

- **Account Details**: update your name, date of birth and mobile number; change your password
  (all sessions are signed out after a password change); set or remove a **Profile PIN** (4–6 digits,
  bcrypt-hashed, never visible again after saving).
- **Manage Subscription**: see active plans, cancel a plan, or browse weekly/monthly/annual options.
- **Transaction History**: your own checkout and payment records (references, amounts, status).
- **Manage Devices**: see every device signed into your account and remove ones you no longer use
  (device removal enforces plan device limits).
- **App Settings**: app language (Kiswahili/English — switch is instant), subtitle language, audio
  language and video quality. Preferences are stored on this device.
- **Linked Accounts** (Google/Facebook/Apple) and **Gift subscriptions**: not available in this build —
  they need TBC-supplied OAuth credentials and provider approvals respectively.
- **Favourites** and **History**: favourites save titles for later; Continue Watching resumes where you
  stopped. Your viewing history is private: only you can see it; TBC staff see aggregate statistics,
  never individual histories.
- **Help**: support requests open through TBC customer care at deployment; the in-app form is disabled
  until a production support mailbox is configured.
- **Account → Subscriptions**: view, cancel or renew subscriptions. Cancelling stops at the current period
  end; refunds follow the published refund policy and are processed by finance.

## Payments

- Payments use approved Tanzanian providers (mobile money / bank channels). You are redirected to the
  provider to confirm; TBC MAX never sees or stores your PIN or full card details.
- You receive a transaction reference for every payment. Keep it for support queries.

## Troubleshooting

| Symptom | What to do |
|---|---|
| "Subscribe to watch" on free content | You may be signed into a different account, or the item's access changed — refresh or contact support |
| Playback stops on a second device | Device limit reached — stop playback on another device |
| Channel offline | The broadcaster feed is unavailable; try again later |
| Video keeps buffering | Check your connection; the player adapts quality automatically (ABR) |
| Payment made but no access | Contact support with your transaction reference — finance reconciles stuck payments |

## Privacy in one paragraph

TBC MAX stores your account details, your viewing progress (so you can continue watching), and your
payment records. Viewing history is visible only to you. Aggregate, anonymised statistics are used for
analytics. All data is hosted in Tanzania under e-GA-approved infrastructure.
