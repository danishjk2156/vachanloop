"""Daily free-beta fair-use quota enforcement backed by SQLite/Postgres `usage_ledger`."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from backend.config import get_settings
from backend.db import database

QuotaResource = Literal["pages", "stt_seconds", "tts_chars"]


class QuotaExceededError(RuntimeError):
    """Raised when a user hits their daily free-beta fair-use quota."""

    def __init__(self, *, resource: str, limit: int, used: int, resets_at: str) -> None:
        self.resource = resource
        self.limit = limit
        self.used = used
        self.resets_at = resets_at
        super().__init__(
            f"Daily {resource} limit reached ({used}/{limit}). Resets at {resets_at}."
        )

    def to_payload(self) -> dict:
        return {
            "detail": str(self),
            "resource": self.resource,
            "limit": self.limit,
            "used": self.used,
            "resets_at": self.resets_at,
        }


def _utc_today_and_reset() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    next_midnight = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return today, next_midnight.isoformat().replace("+00:00", "Z")


def _limit_for_resource(resource: QuotaResource) -> int:
    settings = get_settings()
    if resource == "pages":
        return settings.daily_max_pages
    if resource == "stt_seconds":
        return settings.daily_max_stt_seconds
    return settings.daily_max_tts_chars


async def check_and_consume_quota(
    *,
    user_id: int,
    resource: QuotaResource,
    units: int,
    db_path: str | Path | None = None,
) -> dict:
    """Verify the user has remaining daily quota and record consumption."""
    units_to_charge = max(0, int(units))
    today, resets_at = _utc_today_and_reset()
    limit = _limit_for_resource(resource)
    used = await database.get_daily_usage(
        user_id=user_id,
        usage_date=today,
        resource=resource,
        db_path=db_path,
    )

    if units_to_charge > 0 and used + units_to_charge > limit:
        raise QuotaExceededError(
            resource=resource,
            limit=limit,
            used=used,
            resets_at=resets_at,
        )

    if units_to_charge > 0:
        await database.record_usage(
            user_id=user_id,
            usage_date=today,
            resource=resource,
            units=units_to_charge,
            db_path=db_path,
        )

    return {
        "resource": resource,
        "limit": limit,
        "used": used + units_to_charge,
        "resets_at": resets_at,
    }
