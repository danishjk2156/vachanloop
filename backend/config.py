"""Application settings loaded safely from environment variables."""

from functools import lru_cache
import json
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment configuration for VachanLoop backend.

    WHY: Using pydantic-settings catches missing/mistyped env vars at startup
    and keeps secrets out of source code.
    """

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    sarvam_api_key: str = ""
    # Cloud Postgres DSN (Supabase pooled connection string). Empty -> SQLite fallback.
    database_url: str = ""
    database_path: str = str(Path(__file__).resolve().parent / "vachanloop.db")
    supabase_url: str = ""
    supabase_jwt_secret: str = ""
    # Dev-only convenience flag: MUST stay false in production so missing JWTs fail closed (401).
    auth_disabled: bool = False
    # WHY: Store as str so pydantic-settings never tries json.loads() on comma-separated
    # env vars like CORS_ORIGINS=https://app.example.com before validators run.
    cors_origins_raw: str = Field(default="http://localhost:3000", alias="CORS_ORIGINS")
    max_retries: int = 4
    base_backoff_seconds: float = 0.5

    # Phase 2: Object storage (local fallback for dev/tests; s3 for R2 / Supabase Storage).
    storage_backend: str = "local"
    storage_local_dir: str = str(Path(__file__).resolve().parent / "storage_data")
    s3_endpoint_url: str = ""
    s3_bucket: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""

    # Phase 2: Free-beta daily fair-use quotas per user (UTC day).
    daily_max_pages: int = 10
    daily_max_stt_seconds: int = 300
    daily_max_tts_chars: int = 4000

    # Phase 4: Upload hardening & optional observability.
    max_upload_mb: int = 5
    sentry_dsn: str = ""

    @property
    def cors_origins(self) -> list[str]:
        stripped = (self.cors_origins_raw or "").strip()
        if not stripped:
            return ["http://localhost:3000"]
        if stripped.startswith("["):
            return [str(item).strip() for item in json.loads(stripped) if str(item).strip()]
        return [origin.strip() for origin in stripped.split(",") if origin.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgres://", "postgresql://"))

    @property
    def max_upload_bytes(self) -> int:
        return max(1, self.max_upload_mb) * 1024 * 1024

    def __repr__(self) -> str:
        # WHY: Prevent accidental secret leakage in tracebacks or debug logs.
        key_state = "set" if self.sarvam_api_key else "unset"
        jwt_state = "set" if self.supabase_jwt_secret else "unset"
        db_kind = "postgres" if self.is_postgres else "sqlite"
        return (
            f"Settings(sarvam_api_key=<{key_state}>, "
            f"supabase_jwt_secret=<{jwt_state}>, "
            f"db_kind={db_kind!r}, "
            f"storage={self.storage_backend!r}, "
            f"cors_origins={self.cors_origins!r})"
        )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so env parsing happens once."""
    return Settings()
