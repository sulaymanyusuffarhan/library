"""TBC MAX relational schema (single source of truth).

Conventions:
- All timestamps UTC (timezone-aware where the DB supports it).
- Money stored as integer minor units + ISO currency code.
- Status/type fields are plain strings with module-level constant tuples
  (validated in schemas/services) to stay portable across SQLite/PostgreSQL.
- Financial and archive FK chains use RESTRICT; pure join tables CASCADE.
"""
from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> dt.datetime:
    """Naive UTC timestamp — the platform-wide convention.

    SQLite does not retain timezone info, so all datetime values are stored and
    compared as naive UTC. For PostgreSQL production deployments, set the
    connection/session timezone to UTC (see deployment notes) so timestamptz
    round-trips are unambiguous.
    """
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


def new_uid() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------- constants
CONTENT_CATEGORIES = (
    "movie", "tv_series", "documentary", "news", "entertainment",
    "sports", "kids_education", "classics", "historical_archive",
)
ACCESS_TYPES = ("free", "premium", "ppv")
CONTENT_STATUS = (
    "draft", "metadata_review", "rights_review", "technical_review",
    "approved", "published", "unpublished", "restricted",
)
# Statuses whose content may appear publicly (others never leave the API).
PUBLIC_VISIBLE_RIGHTS = ("tbc_owned", "licensed", "public_domain_verified")
RIGHTS_STATUSES = (
    "tbc_owned", "licensed", "third_party", "public_domain_verified",
    "restricted", "under_review", "unknown",
)
WORKFLOW_STAGES = ("metadata_review", "rights_review", "technical_review", "approved")
ASSET_KINDS = ("video", "audio", "image", "subtitle", "document", "other")
STORAGE_CLASSES = ("masters", "preservation", "derivatives", "artifacts", "temp", "backups")
CHANNEL_KINDS = ("tv", "radio")
STREAM_STATUSES = ("offline", "online", "error")
BILLING_CYCLES = ("weekly", "monthly", "annual", "one_time")
SUBSCRIPTION_STATUSES = ("active", "cancelled", "expired")
TRANSACTION_KINDS = ("subscription", "ppv", "institutional", "advertising", "licensing")
TRANSACTION_STATUSES = ("initiated", "pending", "succeeded", "failed", "refunded")
AD_PLACEMENTS = ("preroll", "midroll", "postroll", "display")
CAMPAIGN_STATUSES = ("draft", "scheduled", "active", "paused", "completed")
JOB_STATUSES = ("queued", "running", "succeeded", "failed", "blocked")
PRESERVATION_EVENT_TYPES = ("ingest", "integrity_check", "migration", "restoration", "copy")
CONTRACT_STATUSES = ("draft", "active", "expired", "terminated")
TAKEDOWN_STATUSES = ("open", "accepted", "rejected")


class TimestampMixin:
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# ---------------------------------------------------------------- identity
class MfaCredential(Base, TimestampMixin):
    """Single TOTP credential per user. Secrets are stored encrypted at rest in
    production via the platform secret-store pattern; here they are opaque to
    the API after enrolment and never returned by user-facing serializers."""
    __tablename__ = "mfa_credentials"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False)
    secret: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    enrolled_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_staff: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    date_of_birth: Mapped[dt.date | None] = mapped_column(nullable=True)
    mobile: Mapped[str | None] = mapped_column(String(40), nullable=True)
    profile_pin_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    codename: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    module: Mapped[str] = mapped_column(String(40), default="general", nullable=False)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id: Mapped[int] = mapped_column(ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True)


class UserRole(Base):
    __tablename__ = "user_roles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)


class AuthSession(Base):
    """Refresh-token session. Tokens are stored hashed; revocable for session monitoring."""
    __tablename__ = "auth_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    user_agent: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Device(Base):
    __tablename__ = "devices"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    platform: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    last_seen_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    """Append-only audit trail for administrative operations."""
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    entity_id: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    detail: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


# ---------------------------------------------------------------- taxonomy & archive
class Collection(Base, TimestampMixin):
    __tablename__ = "collections"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    historical_period: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    department: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    provenance: Mapped[str] = mapped_column(Text, default="", nullable=False)


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    name_sw: Mapped[str] = mapped_column(String(120), default="", nullable=False)


class Language(Base):
    __tablename__ = "languages"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    name_en: Mapped[str] = mapped_column(String(80), default="", nullable=False)


class Contributor(Base):
    __tablename__ = "contributors"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    role_type: Mapped[str] = mapped_column(String(40), default="cast", nullable=False)  # cast|director|presenter|producer|artist|documented_person
    biography: Mapped[str] = mapped_column(Text, default="", nullable=False)


class ContentItem(Base, TimestampMixin):
    __tablename__ = "content_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(200), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(300), index=True, nullable=False)
    title_sw: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    alternative_title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    synopsis: Mapped[str] = mapped_column(Text, default="", nullable=False)
    synopsis_sw: Mapped[str] = mapped_column(Text, default="", nullable=False)
    category: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    language_code: Mapped[str] = mapped_column(String(10), default="sw", nullable=False)  # sw|en|mixed
    genres: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    content_rating: Mapped[str] = mapped_column(String(10), default="PG", nullable=False)  # G|PG|13+|16+|18+
    access_type: Mapped[str] = mapped_column(String(10), default="free", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False, index=True)
    published_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    collection_id: Mapped[int | None] = mapped_column(ForeignKey("collections.id", ondelete="SET NULL"), nullable=True)
    is_tbc_original: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ppv_price_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ppv_window_hours: Mapped[int] = mapped_column(Integer, default=72, nullable=False)
    poster_asset_id: Mapped[int | None] = mapped_column(ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True)
    backdrop_asset_id: Mapped[int | None] = mapped_column(ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    watch_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # incremented on completed playback sessions


class Season(Base):
    __tablename__ = "seasons"
    id: Mapped[int] = mapped_column(primary_key=True)
    content_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), index=True, nullable=False)
    season_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    __table_args__ = (UniqueConstraint("content_id", "season_number"),)


class Episode(Base):
    __tablename__ = "episodes"
    id: Mapped[int] = mapped_column(primary_key=True)
    content_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), index=True, nullable=False)
    season_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    episode_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    synopsis: Mapped[str] = mapped_column(Text, default="", nullable=False)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    __table_args__ = (UniqueConstraint("content_id", "season_number", "episode_number"),)


class ContentContributor(Base):
    __tablename__ = "content_contributors"
    content_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), primary_key=True)
    contributor_id: Mapped[int] = mapped_column(ForeignKey("contributors.id", ondelete="CASCADE"), primary_key=True)
    credit: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    role_type: Mapped[str] = mapped_column(String(40), default="cast", nullable=False)


class Subtitle(Base):
    __tablename__ = "subtitles"
    id: Mapped[int] = mapped_column(primary_key=True)
    content_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), index=True, nullable=False)
    language_code: Mapped[str] = mapped_column(String(10), nullable=False)
    label: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    kind: Mapped[str] = mapped_column(String(20), default="subtitles", nullable=False)  # subtitles|captions
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True)


class RightRecord(Base, TimestampMixin):
    """Documented rights status per content item. No item is publicly visible
    without an active record in PUBLIC_VISIBLE_RIGHTS."""
    __tablename__ = "right_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    content_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="RESTRICT"), unique=True, nullable=False)
    owner: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(30), index=True, nullable=False)  # RIGHTS_STATUSES
    territory: Mapped[str] = mapped_column(String(200), default="TZ", nullable=False)  # ISO codes / "worldwide" / "TZ"
    licence_start: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    licence_end: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    permitted_use: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # e.g. ["streaming","clips","education"]
    commercial_use: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TakedownRequest(Base):
    __tablename__ = "takedown_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    content_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), index=True, nullable=False)
    requester: Mapped[str] = mapped_column(String(200), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    handled_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PublicationApproval(Base):
    """Workflow decision history: draft → metadata_review → rights_review →
    technical_review → approved → published."""
    __tablename__ = "publication_approvals"
    id: Mapped[int] = mapped_column(primary_key=True)
    content_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), index=True, nullable=False)
    stage: Mapped[str] = mapped_column(String(30), nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)  # submitted|approved|rejected|returned
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    comment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---------------------------------------------------------------- media
class MediaAsset(Base, TimestampMixin):
    __tablename__ = "media_assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_uid: Mapped[str] = mapped_column(String(32), unique=True, default=new_uid, nullable=False)
    content_id: Mapped[int | None] = mapped_column(ForeignKey("content_items.id", ondelete="SET NULL"), index=True, nullable=True)
    kind: Mapped[str] = mapped_column(String(20), index=True, nullable=False)  # ASSET_KINDS
    storage_class: Mapped[str] = mapped_column(String(20), nullable=False)  # STORAGE_CLASSES
    bucket: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    object_key: Mapped[str] = mapped_column(String(500), nullable=False)
    filename: Mapped[str] = mapped_column(String(300), default="", nullable=False)  # sanitised original name
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    mime: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    codec_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    probe_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_master: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Rendition(Base):
    __tablename__ = "renditions"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("media_assets.id", ondelete="CASCADE"), index=True, nullable=False)
    profile: Mapped[str] = mapped_column(String(40), nullable=False)  # e.g. hls_720p
    container: Mapped[str] = mapped_column(String(20), default="hls", nullable=False)
    hls_master_path: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    bitrate_kbps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class TranscodeJob(Base):
    """Durable, retryable job queue row (ADR-006)."""
    __tablename__ = "transcode_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("media_assets.id", ondelete="CASCADE"), index=True, nullable=False)
    profile: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="queued", nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    run_after: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PreservationEvent(Base):
    __tablename__ = "preservation_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("media_assets.id", ondelete="CASCADE"), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(30), nullable=False)
    detail: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    performed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    performed_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DigitisationRecord(Base):
    __tablename__ = "digitisation_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True)
    physical_format: Mapped[str] = mapped_column(String(80), nullable=False)  # e.g. VHS, Betacam SP, 16mm film
    condition: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    operator_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    equipment: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    digitised_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    qc_report_ref: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    qc_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    preservation_location: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---------------------------------------------------------------- live
class Channel(Base, TimestampMixin):
    """Live TV/radio. A channel is only ever 'online' when an authorised feed
    has been configured and health-checked — feeds are never assumed."""
    __tablename__ = "channels"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(10), index=True, nullable=False)  # tv|radio
    logo_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    hls_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)  # empty until authorised feed provided
    audio_bitrates: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # e.g. [64,128,192] kbps
    stream_status: Mapped[str] = mapped_column(String(10), default="offline", nullable=False)
    last_checked_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ChannelHealthCheck(Base):
    """Append-only live-feed monitoring record. Online is never inferred from
    configuration alone — every status transition is backed by a check row."""
    __tablename__ = "channel_health_checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(10), index=True, nullable=False)  # offline|online|error
    reason: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    checked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    checked_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ScheduleEntry(Base):
    __tablename__ = "schedule_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    start_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# ---------------------------------------------------------------- commercial
class Package(Base, TimestampMixin):
    __tablename__ = "packages"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    price_minor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # integer minor units; admin-configured
    currency: Mapped[str] = mapped_column(String(3), default="TZS", nullable=False)
    billing_cycle: Mapped[str] = mapped_column(String(10), default="monthly", nullable=False)
    device_limit: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    entitlements: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # {"access_types": ["free","premium"]}
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Org(Base, TimestampMixin):
    __tablename__ = "orgs"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str] = mapped_column(String(40), default="institutional", nullable=False)  # school|university|hotel|corporate|government|other
    contact_email: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class OrgMember(Base):
    __tablename__ = "org_members"
    org_id: Mapped[int] = mapped_column(ForeignKey("orgs.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_in_org: Mapped[str] = mapped_column(String(20), default="member", nullable=False)
    joined_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True)
    org_id: Mapped[int | None] = mapped_column(ForeignKey("orgs.id", ondelete="CASCADE"), index=True, nullable=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("packages.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="active", nullable=False, index=True)
    started_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    cancelled_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_transaction_ref: Mapped[str] = mapped_column(String(40), default="", nullable=False)

    package: Mapped["Package"] = relationship(lazy="joined")


class PaymentProvider(Base):
    """Adapter registry. `config` holds NON-SECRET configuration only;
    credentials live in the environment/secret store and are never persisted here."""
    __tablename__ = "payment_providers"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)  # e.g. sandbox, mpesa
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    adapter_key: Mapped[str] = mapped_column(String(40), nullable=False)
    is_sandbox: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Transaction(Base):
    __tablename__ = "transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    org_id: Mapped[int | None] = mapped_column(ForeignKey("orgs.id", ondelete="SET NULL"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), index=True, nullable=False)  # TRANSACTION_KINDS
    package_id: Mapped[int | None] = mapped_column(ForeignKey("packages.id", ondelete="SET NULL"), nullable=True)
    content_id: Mapped[int | None] = mapped_column(ForeignKey("content_items.id", ondelete="SET NULL"), nullable=True)
    campaign_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="TZS", nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="initiated", nullable=False, index=True)
    provider_key: Mapped[str] = mapped_column(String(40), default="sandbox", nullable=False)
    provider_ref: Mapped[str] = mapped_column(String(120), default="", nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    failure_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    succeeded_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Purchase(Base):
    """TVOD entitlement with time-limited access window."""
    __tablename__ = "purchases"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    content_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), index=True, nullable=False)
    transaction_ref: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    access_expires_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    revoked_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("user_id", "content_id"),)


class Advertiser(Base):
    __tablename__ = "advertisers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Campaign(Base):
    __tablename__ = "campaigns"
    id: Mapped[int] = mapped_column(primary_key=True)
    advertiser_id: Mapped[int] = mapped_column(ForeignKey("advertisers.id", ondelete="RESTRICT"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    placement: Mapped[str] = mapped_column(String(10), nullable=False)  # AD_PLACEMENTS
    budget_minor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    spent_minor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="TZS", nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="draft", nullable=False, index=True)
    start_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    targeting: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # {"categories": [...], "languages": [...]}
    impressions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    clicks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AdCreative(Base):
    __tablename__ = "ad_creatives"
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    asset_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LicenseContract(Base):
    """Historical content / commercial footage licensing with payment tracking."""
    __tablename__ = "license_contracts"
    id: Mapped[int] = mapped_column(primary_key=True)
    contract_ref: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    licensee_name: Mapped[str] = mapped_column(String(200), nullable=False)
    licensee_contact: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    content_scope: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # {"content_ids": [...], "description": "..."}
    territory: Mapped[str] = mapped_column(String(200), default="TZ", nullable=False)
    start_date: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_date: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    amount_minor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="TZS", nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="draft", nullable=False)
    payment_tracking: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # [{"date":..,"amount_minor":..,"reference":..}]
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# ---------------------------------------------------------------- engagement
class Favourite(Base):
    __tablename__ = "favourites"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    content_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ViewingHistory(Base):
    __tablename__ = "viewing_history"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    content_id: Mapped[int] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), primary_key=True)
    position_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False, index=True)


class PlaybackSession(Base):
    __tablename__ = "playback_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    content_id: Mapped[int | None] = mapped_column(ForeignKey("content_items.id", ondelete="SET NULL"), index=True, nullable=True)
    channel_id: Mapped[int | None] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"), nullable=True)
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    quality: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    started_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    last_heartbeat_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    ended_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    errors: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rebuffer_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    country: Mapped[str] = mapped_column(String(2), default="", nullable=False)  # coarse, aggregate-only analytics
