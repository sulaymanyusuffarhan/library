# 19 — Archive Management Manual

Audience: digitisation officers, archive managers and cataloguers.

## Principles (non-negotiable)

1. **Original masters are preserved, never modified.** Ingest writes an immutable master with a SHA-256
   checksum; transcoding never touches it.
2. **Preservation copies are separate from access copies.** Access renditions live in the derivatives
   class; preservation masters live in their own storage class with stricter access rules.
3. **No upscaling claims.** Rendition profiles above source resolution are rejected; archival quality is
   represented honestly.
4. **Rights before publication.** No item is publicly visible without a rights record permitting it.

## Ingest workflow (digitisation)

1. **Register the item** — title (Swahili + English where known), category, collection, source description
   (tape format, reel number, donor, provenance notes).
2. **Attach the media asset** — upload the digitised file (or register an existing asset). The system:
   - streams the upload through a SHA-256 hash into temporary storage,
   - verifies checksum integrity,
   - moves it to the `masters` storage class (immutable).
3. **Probe** — FFmpeg records duration, resolution, codecs into `media_assets`. If FFmpeg is unavailable
   the job parks as `blocked`; it is **not** marked complete.
4. **Preservation copy** — copy the master to the `preservation` class before derivative work.
5. **Transcode** — idempotent jobs produce the HLS/DASH ladder (video: 1080p/720p/480p/360p; audio:
   128k/64k) and thumbnails. Re-running a job for an existing `(asset, profile)` pair is a no-op.

## Metadata & bilingual cataloguing

- Every catalogue field supports `title`/`title_sw` and `synopsis`/`synopsis_sw`; at least one language
  must be populated before review submission.
- Contributors carry role types (director, presenter, narrator…) and credits.
- Subtitles are registered per language with display labels.
- Collections group items (e.g. Historical Collections) with codes and historical periods.

## Rights management

Each item has a rights record: status (tbc_owned / licensed / third_party / public_domain_verified /
restricted / under_review / unknown), owner, territory, licence window, permitted uses, commercial-use flag,
provenance notes. Only super admin / rights officers may edit (`rights.manage`); every change is audited.
Public visibility requires a publicly-permitted status **and** a licence window covering the current date.

## Publication workflow (archive items)

`draft → metadata_review → rights_review → technical_review → approved → published`

- Each stage has a dedicated reviewer role; reviewers cannot approve their own submissions (separation enforced
  by permission model).
- Rejections return the item to draft with a stored comment.
- Publication is a separate permission (`content.publish`) from approval (`content.approve`).

## Preservation management

- Quarterly: verify checksums of a random sample of masters against `media_assets.checksum_sha256`.
- Storage media refresh: migrate before vendor end-of-life; record migration in the item's provenance notes.
- Disaster recovery: preservation copies are replicated in-country ([docs/16](16-backup-dr-manual.md)).

## What staff must never do

- Overwrite, delete or "re-wrap" a master (the API refuses — 409 — and the audit log records the attempt).
- Publish an item whose rights record is unknown/under review.
- Claim an item is HD/original-HD without probe evidence at that resolution.
- Import real TBC historical recordings into development or staging environments — synthetic dev samples
  only.
