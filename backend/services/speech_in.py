"""Speech-to-text routing and keyterm helpers for Feature 3 (Saaras v4)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.services.sarvam_client import SarvamClientWrapper

# WHY: Sarvam REST STT caps audio near 30s; keeping a 28s safety buffer routes
# longer 60s recalls through the streaming path without unexpected API rejections.
REST_DURATION_LIMIT_SECONDS = 28.0
MAX_KEYTERMS = 50
MAX_KEYTERM_CHARS = 64


def sanitize_keyterms(keyterms: list[str]) -> list[str]:
    """Normalize chapter keyterms to satisfy Saaras v4 limits.

    - Strip blanks
    - Truncate each term to <= 64 chars
    - Deduplicate preserving original order (case-insensitive)
    - Cap total list at 50 terms
    """
    cleaned: list[str] = []
    seen: set[str] = set()
    for term in keyterms:
        trimmed = str(term).strip()
        if not trimmed:
            continue
        shortened = trimmed[:MAX_KEYTERM_CHARS].strip()
        if not shortened:
            continue
        key = shortened.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(shortened)
        if len(cleaned) >= MAX_KEYTERMS:
            break
    return cleaned


def find_matched_keyterms(transcript: str, keyterms: list[str]) -> list[str]:
    """Return keyterms that appear in the transcript (case-insensitive substring match)."""
    if not transcript or not keyterms:
        return []
    haystack = transcript.casefold()
    matched: list[str] = []
    for term in keyterms:
        if term.casefold() in haystack:
            matched.append(term)
    return matched


async def transcribe_recall_audio(
    *,
    chapter_id: int,
    file_bytes: bytes,
    filename: str,
    content_type: str,
    keyterms: list[str],
    duration_seconds: float | None = None,
    sarvam_client: SarvamClientWrapper | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Route spoken recall audio to Saaras v4 REST (<=28s) or stream (>28s)."""
    safe_keyterms = sanitize_keyterms(keyterms)
    client = (
        sarvam_client
        if sarvam_client is not None
        else SarvamClientWrapper(db_path=str(db_path) if db_path else None)
    )

    use_stream = duration_seconds is not None and duration_seconds > REST_DURATION_LIMIT_SECONDS
    if use_stream:
        route_used = "stream"
        transcript = await client.transcribe_audio_stream(
            file_bytes=file_bytes,
            filename=filename,
            content_type=content_type,
            keyterms=safe_keyterms,
        )
    else:
        route_used = "rest"
        transcript = await client.transcribe_audio_rest(
            file_bytes=file_bytes,
            filename=filename,
            content_type=content_type,
            keyterms=safe_keyterms,
        )

    matched = find_matched_keyterms(transcript, safe_keyterms)
    return {
        "chapter_id": chapter_id,
        "transcript": transcript,
        "duration_seconds": duration_seconds,
        "route_used": route_used,
        "matched_keyterms": matched,
        "all_keyterms_sent": safe_keyterms,
    }
