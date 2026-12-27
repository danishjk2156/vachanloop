"""Object storage abstraction (local temp dir for tests/dev, S3/R2 for production)."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from backend.config import get_settings


class StorageBackend(Protocol):
    """Minimal object storage interface for page uploads and cached TTS audio."""

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        ...

    def get_bytes(self, key: str) -> bytes | None:
        ...


class LocalStorageBackend:
    """Stores objects under a configurable local directory (no hardcoded user paths)."""

    def __init__(self, base_dir: str | Path) -> None:
        self._base_dir = Path(base_dir)
        self._base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, key: str) -> Path:
        # WHY: Prevent directory traversal outside base_dir.
        cleaned = key.lstrip("/").replace("..", "_")
        target = (self._base_dir / cleaned).resolve()
        if not str(target).startswith(str(self._base_dir.resolve())):
            raise ValueError(f"Invalid storage key: {key}")
        return target

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        target = self._safe_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def get_bytes(self, key: str) -> bytes | None:
        target = self._safe_path(key)
        if not target.exists():
            return None
        return target.read_bytes()


class S3StorageBackend:
    """S3-compatible storage backend for Cloudflare R2 or Supabase Storage."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket: str,
        access_key_id: str,
        secret_access_key: str,
    ) -> None:
        import boto3

        self._bucket = bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
        )

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return key

    def get_bytes(self, key: str) -> bytes | None:
        try:
            resp = self._client.get_object(Bucket=self._bucket, Key=key)
            return resp["Body"].read()
        except Exception:
            return None


def get_storage_backend() -> StorageBackend:
    """Return the configured StorageBackend (S3/R2 in prod, local in dev/tests)."""
    settings = get_settings()
    if (
        settings.storage_backend.lower() == "s3"
        and settings.s3_endpoint_url
        and settings.s3_bucket
        and settings.s3_access_key_id
        and settings.s3_secret_access_key
    ):
        return S3StorageBackend(
            endpoint_url=settings.s3_endpoint_url,
            bucket=settings.s3_bucket,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
        )
    return LocalStorageBackend(settings.storage_local_dir)
