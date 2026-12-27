"""Telemetry API routes for the Engineering Telemetry Drawer."""

from collections import defaultdict
import math

from fastapi import APIRouter, Depends

from backend.auth import get_current_user
from backend.db import database
from backend.models.schemas import (
    CacheStatsResponse,
    ModelTelemetryItem,
    RecentApiCall,
    TelemetrySummaryResponse,
)

router = APIRouter(prefix="/api/telemetry", tags=["telemetry"])


def _nearest_rank_percentile(values: list[float], percentile: float) -> float:
    """Compute nearest-rank percentile in pure stdlib Python."""
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    # WHY: Nearest-rank keeps p95 grounded in an actual observed latency value.
    rank = max(1, math.ceil((percentile / 100.0) * len(sorted_vals)))
    return round(float(sorted_vals[min(rank - 1, len(sorted_vals) - 1)]), 2)


@router.get("/summary", response_model=TelemetrySummaryResponse)
async def get_telemetry_summary(
    _current_user: dict = Depends(get_current_user),
) -> TelemetrySummaryResponse:
    """Return aggregate stats, per-model latencies, cache counts, and latest 10 calls."""
    snapshot = await database.get_telemetry_snapshot()
    logs = snapshot.get("logs", [])
    raw_cache = snapshot.get("cache_stats", {})

    total_calls = len(logs)
    total_errors = sum(1 for row in logs if row.get("error_message") is not None)
    all_latencies = [float(row.get("latency_ms") or 0.0) for row in logs]
    avg_latency_ms = round(sum(all_latencies) / total_calls, 2) if total_calls else 0.0
    p95_latency_ms = _nearest_rank_percentile(all_latencies, 95.0)

    by_service: dict[str, int] = defaultdict(int)
    model_buckets: dict[str, dict[str, object]] = {}

    for row in logs:
        service_name = str(row.get("service") or "unknown")
        by_service[service_name] += 1

        model_name = str(row.get("model") or "unknown")
        bucket = model_buckets.setdefault(
            model_name,
            {"calls": 0, "errors": 0, "latencies": []},
        )
        bucket["calls"] = int(bucket["calls"]) + 1
        if row.get("error_message") is not None:
            bucket["errors"] = int(bucket["errors"]) + 1
        latencies = bucket["latencies"]
        assert isinstance(latencies, list)
        latencies.append(float(row.get("latency_ms") or 0.0))

    by_model = [
        ModelTelemetryItem(
            model=model_name,
            calls=int(bucket["calls"]),
            errors=int(bucket["errors"]),
            avg_latency_ms=round(
                sum(bucket["latencies"]) / len(bucket["latencies"]), 2  # type: ignore[arg-type]
            )
            if bucket["latencies"]
            else 0.0,
            p95_latency_ms=_nearest_rank_percentile(bucket["latencies"], 95.0),  # type: ignore[arg-type]
        )
        for model_name, bucket in sorted(
            model_buckets.items(),
            key=lambda item: (-int(item[1]["calls"]), item[0]),
        )
    ]

    recent_calls = [
        RecentApiCall(
            id=int(row["id"]),
            service=str(row.get("service") or "unknown"),
            model=row.get("model"),
            status_code=row.get("status_code"),
            latency_ms=round(float(row.get("latency_ms") or 0.0), 2),
            error_message=row.get("error_message"),
            created_at=str(row.get("created_at") or ""),
        )
        for row in logs[:10]
    ]

    cache_stats = CacheStatsResponse(
        books_count=int(raw_cache.get("books_count") or 0),
        chapters_cached=int(raw_cache.get("chapters_cached") or 0),
        chunks_embedded=int(raw_cache.get("chunks_embedded") or 0),
        glossary_entries_cached=int(raw_cache.get("glossary_entries_cached") or 0),
        sessions_saved=int(raw_cache.get("sessions_saved") or 0),
    )

    return TelemetrySummaryResponse(
        total_calls=total_calls,
        total_errors=total_errors,
        avg_latency_ms=avg_latency_ms,
        by_service=dict(by_service),
        p95_latency_ms=p95_latency_ms,
        by_model=by_model,
        cache_stats=cache_stats,
        recent_calls=recent_calls,
    )
