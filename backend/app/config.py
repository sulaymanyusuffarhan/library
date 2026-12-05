"""Application configuration.

12-factor: every value comes from the environment (or .env in dev).
No credentials, keys or secrets are hardcoded anywhere in this repository.
In production the process refuses to start without SECRET_KEY / PLAYBACK_SECRET.
"""
from __future__ import annotations

import secrets
import warnings
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_ENV: str = "development"  # development | staging | production
    SECRET_KEY: str = ""
    DATABASE_URL: str = "sqlite:///./data/dev.db"

    STORAGE_BACKEND: str = "local"  # local | s3
    STORAGE_DIR: str = "./data/storage"
    S3_ENDPOINT_URL: str = ""
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    S3_REGION: str = ""
    S3_BUCKET_MASTERS: str = "tbcmax-masters"
    S3_BUCKET_PRESERVATION: str = "tbcmax-preservation"
    S3_BUCKET_DERIVATIVES: str = "tbcmax-derivatives"
    S3_BUCKET_ARTIFACTS: str = "tbcmax-artifacts"
    S3_BUCKET_TEMP: str = "tbcmax-temp"
    S3_BUCKET_BACKUPS: str = "tbcmax-backups"

    ACCESS_TOKEN_TTL_MINUTES: int = 30
    REFRESH_TOKEN_TTL_DAYS: int = 7
    PLAYBACK_SECRET: str = ""

    MAX_UPLOAD_MB: int = 2048
    FFMPEG_PATH: str = "ffmpeg"
    FFPROBE_PATH: str = "ffprobe"

    WORKER_ENABLED: bool = False
    WORKER_INTERVAL_SECONDS: int = 5

    DEFAULT_PPV_WINDOW_HOURS: int = 72
    DEVICE_LIMIT_DEFAULT: int = 3

    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:5174"

    # Phase 6 security gate: ordinary viewers are unaffected; privileged staff
    # must complete TOTP MFA before a session is issued.
    MFA_ENFORCE_FOR_PRIVILEGED: bool = True
    METRICS_TOKEN: str = ""
    BACKUP_VERIFY_ON_START: bool = False

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def resolved_secrets(self) -> None:
        """Validate/assign secrets. Called at startup and by tests."""
        if self.is_production:
            missing = [n for n, v in (("SECRET_KEY", self.SECRET_KEY), ("PLAYBACK_SECRET", self.PLAYBACK_SECRET)) if not v or len(v) < 32]
            if missing:
                raise RuntimeError(
                    f"APP_ENV=production requires strong {', '.join(missing)} "
                    "(>=32 chars) supplied via environment/secret store. Refusing to start."
                )
        else:
            # Ephemeral dev secrets: never persisted, regenerated per process.
            if not self.SECRET_KEY:
                object.__setattr__(self, "SECRET_KEY", secrets.token_urlsafe(48))
                warnings.warn("SECRET_KEY not set — using an ephemeral development key. Sessions will not survive restarts.")
            if not self.PLAYBACK_SECRET:
                object.__setattr__(self, "PLAYBACK_SECRET", secrets.token_urlsafe(48))
                warnings.warn("PLAYBACK_SECRET not set — using an ephemeral development key.")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.resolved_secrets()
    return s


def ensure_dirs(settings: Settings) -> None:
    """Create local data dirs (dev)."""
    base = Path(settings.STORAGE_DIR)
    for cls in ("masters", "preservation", "derivatives", "artifacts", "temp", "backups"):
        (base / cls).mkdir(parents=True, exist_ok=True)
    db_path = settings.DATABASE_URL.replace("sqlite:///", "")
    if db_path.startswith("./") or not db_path.startswith("/"):
        p = Path(db_path)
        if p.parent and str(p.parent) not in (".", ""):
            p.parent.mkdir(parents=True, exist_ok=True)
