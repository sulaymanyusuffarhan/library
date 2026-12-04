"""Object storage abstraction (ADR-004).

Backends:
- LocalStorageBackend: development/test; versioned directories under STORAGE_DIR.
- S3Backend: MinIO (or other approved in-country S3-API object storage) for production.

Storage classes map to buckets/paths: masters | preservation | derivatives |
artifacts | temp | backups. Masters are write-once from the application's
perspective (no overwrite/replace API is exposed for is_master assets).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import shutil
from pathlib import Path
from typing import BinaryIO

from ..config import get_settings


class StorageError(Exception):
    pass


class StorageBackend:
    def put_object(self, storage_class: str, key: str, data: BinaryIO, size_hint: int | None = None) -> dict:
        raise NotImplementedError

    def put_file(self, storage_class: str, key: str, path: str) -> dict:
        raise NotImplementedError

    def get_object(self, storage_class: str, key: str) -> BinaryIO:
        raise NotImplementedError

    def open_local(self, storage_class: str, key: str) -> str:
        """Return a local filesystem path (local backend) or download to temp (s3)."""
        raise NotImplementedError

    def stat(self, storage_class: str, key: str) -> dict | None:
        raise NotImplementedError

    def delete(self, storage_class: str, key: str) -> None:
        raise NotImplementedError

    def checksum(self, storage_class: str, key: str, algorithm: str = "sha256") -> str:
        raise NotImplementedError


def _date_prefix() -> str:
    now = dt.datetime.now(dt.timezone.utc)
    return f"{now:%Y}/{now:%m}"


class LocalStorageBackend(StorageBackend):
    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, storage_class: str, key: str) -> Path:
        safe_key = key.lstrip("/").replace("..", "_")
        return self.root / storage_class / _date_prefix() / safe_key

    def put_object(self, storage_class: str, key: str, data: BinaryIO, size_hint: int | None = None) -> dict:
        path = self._path(storage_class, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        size = 0
        with open(path, "wb") as out:
            shutil.copyfileobj(data, out, length=1024 * 1024)
        # stream a second hash pass (files here are ingested once; see media service
        # which hashes during upload transfer to avoid double reads on large files)
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
        return {"bucket": "local", "object_key": str(path.relative_to(self.root)), "size_bytes": size, "sha256": digest.hexdigest()}

    def put_file(self, storage_class: str, key: str, path: str) -> dict:
        return self.put_object(storage_class, key, open(path, "rb"))

    def get_object(self, storage_class: str, key: str) -> BinaryIO:
        # stored keys are root-relative (include class + date prefix)
        p = self.root / key
        if not p.exists():
            raise StorageError(f"Object not found: {key}")
        return open(p, "rb")

    def open_local(self, storage_class: str, key: str) -> str:
        p = self.root / key
        if not p.exists():
            raise StorageError(f"Object not found: {key}")
        return str(p)

    def stat(self, storage_class: str, key: str) -> dict | None:
        p = self.root / key
        if not p.exists():
            return None
        st = p.stat()
        return {"size_bytes": st.st_size}

    def delete(self, storage_class: str, key: str) -> None:
        p = self.root / key
        if p.exists():
            os.remove(p)

    def checksum(self, storage_class: str, key: str, algorithm: str = "sha256") -> str:
        p = self.root / key
        digest = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()


class S3Backend(StorageBackend):
    """MinIO / S3-API backend for production.

    Uses boto3 when installed. Credentials come from configuration/environment
    only — never hardcoded. In this repository's dev sandbox boto3 is optional;
    the class fails loudly with a clear message if it is missing.
    """

    def __init__(self) -> None:
        settings = get_settings()
        try:
            import boto3  # noqa: F401
        except ImportError as exc:  # pragma: no cover
            raise StorageError("S3Backend requires boto3 (install in the production image).") from exc
        self._boto3 = boto3
        self.settings = settings
        self.buckets = {
            "masters": settings.S3_BUCKET_MASTERS,
            "preservation": settings.S3_BUCKET_PRESERVATION,
            "derivatives": settings.S3_BUCKET_DERIVATIVES,
            "artifacts": settings.S3_BUCKET_ARTIFACTS,
            "temp": settings.S3_BUCKET_TEMP,
            "backups": settings.S3_BUCKET_BACKUPS,
        }
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL or None,
            aws_access_key_id=settings.S3_ACCESS_KEY or None,
            aws_secret_access_key=settings.S3_SECRET_KEY or None,
            region_name=settings.S3_REGION or None,
        )

    def _key(self, storage_class: str, key: str) -> str:
        return f"{_date_prefix()}/{key.lstrip('/')}"

    def put_object(self, storage_class: str, key: str, data, size_hint: int | None = None) -> dict:
        full = self._key(storage_class, key)
        self.client.upload_fileobj(data, self.buckets[storage_class], full)
        # object_key is the full in-bucket key used for all later reads
        return {"bucket": self.buckets[storage_class], "object_key": full, "size_bytes": size_hint or 0, "sha256": ""}

    def put_file(self, storage_class: str, key: str, path: str) -> dict:
        full = self._key(storage_class, key)
        self.client.upload_file(path, self.buckets[storage_class], full)
        return {"bucket": self.buckets[storage_class], "object_key": full, "size_bytes": os.path.getsize(path), "sha256": ""}

    def get_object(self, storage_class: str, key: str):
        import io
        buf = io.BytesIO()
        self.client.download_fileobj(self.buckets[storage_class], key, buf)
        buf.seek(0)
        return buf

    def open_local(self, storage_class: str, key: str) -> str:
        import tempfile
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".bin")
        self.client.download_fileobj(self.buckets[storage_class], key, tmp)
        tmp.close()
        return tmp.name

    def stat(self, storage_class: str, key: str) -> dict | None:
        from botocore.exceptions import ClientError
        try:
            head = self.client.head_object(Bucket=self.buckets[storage_class], Key=key)
            return {"size_bytes": head["ContentLength"]}
        except ClientError:
            return None

    def delete(self, storage_class: str, key: str) -> None:
        self.client.delete_object(Bucket=self.buckets[storage_class], Key=key)

    def checksum(self, storage_class: str, key: str, algorithm: str = "sha256") -> str:
        import tempfile
        path = self.open_local(storage_class, key)
        try:
            digest = hashlib.sha256()
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(chunk)
            return digest.hexdigest()
        finally:
            os.unlink(path)


_backend: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _backend
    if _backend is None:
        settings = get_settings()
        if settings.STORAGE_BACKEND == "s3":
            _backend = S3Backend()
        else:
            _backend = LocalStorageBackend(settings.STORAGE_DIR)
    return _backend


def set_storage(backend: StorageBackend | None) -> None:
    """Test/initialisation hook."""
    global _backend
    _backend = backend
