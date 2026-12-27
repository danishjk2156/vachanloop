"""'Previously On...' 45s Re-Entry Audio Briefing service (Feature 7).

WHY: Returning readers lose momentum trying to remember where they stopped.
Combining the book's rolling summary, chapter list, and latest session's flagged
gaps produces a warm, ~600-800 character briefing script ready for Bulbul TTS.
"""

from __future__ import annotations

import hashlib
from typing import Any

from backend.db import database
from backend.services.sarvam_client import SarvamClientWrapper


def _has_gap(prob: Any) -> bool:
    return isinstance(prob, (int, float)) and prob >= 0.5


def _compute_recap_hash(
    *,
    language: str,
    rolling_summary: str,
    chapter_titles: str,
    latest_session_id: int | None,
) -> str:
    payload = f"{language}|{latest_session_id or 0}|{chapter_titles}|{rolling_summary}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


async def generate_reentry_recap(
    *,
    book: dict[str, Any],
    sarvam_client: SarvamClientWrapper | None = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Generate (or reuse cached) 'Previously on...' re-entry briefing script for a book."""
    book_id = int(book["id"])
    language = str(book.get("preferred_language") or "en-IN")
    rolling_summary = str(book.get("rolling_summary") or "").strip()

    chapters = await database.list_chapters_for_book(book_id, db_path=db_path)
    latest_session = await database.get_latest_session_for_book(book_id, db_path=db_path)

    # WHY: Avoid wasting an LLM call when a newly created book has no reading history yet.
    if not rolling_summary and not chapters and not latest_session:
        return {
            "book_id": book_id,
            "language": language,
            "script_text": (
                f"You haven't captured any pages or spoken recalls for '{book.get('title', 'this book')}' yet. "
                "Upload your first chapter to unlock your personalized re-entry briefing."
            ),
            "sample_rate": 24000,
            "has_content": False,
            "cache_hit": False,
        }

    chapter_titles = ", ".join(c["title"] for c in chapters[:8]) if chapters else "None yet"
    recap_hash = _compute_recap_hash(
        language=language,
        rolling_summary=rolling_summary,
        chapter_titles=chapter_titles,
        latest_session_id=latest_session.get("id") if latest_session else None,
    )
    if (
        book.get("recap_cache_hash") == recap_hash
        and str(book.get("recap_cache_text") or "").strip()
    ):
        return {
            "book_id": book_id,
            "language": language,
            "script_text": str(book["recap_cache_text"]),
            "sample_rate": 24000,
            "has_content": True,
            "cache_hit": True,
        }

    gap_notes: list[str] = []
    if latest_session:
        if _has_gap(latest_session.get("factual_misconception_prob")):
            gap_notes.append("clarify the factual misconception from the last recall")
        if _has_gap(latest_session.get("missed_causal_link_prob")):
            gap_notes.append("re-anchor the causal link that was missed last time")
    gap_instruction = "; ".join(gap_notes) if gap_notes else "no major misconception was flagged"

    system_prompt = (
        "You are VachanLoop, crafting a warm 45-second TV-style 'Previously on...' "
        f"reading re-entry briefing in {language}. "
        "Keep it between 600 and 800 characters so it speaks naturally in ~45 seconds. "
        "Write all Indic words in their native script (never Romanized spelling) for crisp TTS. "
        "Do not use markdown, headings, or bullet points—only spoken narration."
    )
    user_prompt = (
        f"Book title: {book.get('title', 'Unknown')}\n"
        f"Author: {book.get('author') or 'Unknown'}\n"
        f"Chapters captured: {chapter_titles}\n"
        f"Rolling book summary: {rolling_summary[:1200] or '(not built yet)'}\n"
        f"Latest recall action: {(latest_session or {}).get('routed_action') or '(none)'}\n"
        f"Latest recall transcript snippet: {((latest_session or {}).get('transcript') or '')[:400]}\n"
        f"Focus to gently weave in: {gap_instruction}\n\n"
        "Write the spoken 'Previously on...' recap now."
    )

    client = sarvam_client or SarvamClientWrapper(db_path=db_path)
    script_text = await client.generate_chat_text(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        max_tokens=320,
        temperature=0.45,
        service="chat.recap",
    )
    await database.update_book_recap_cache(
        book_id,
        recap_hash,
        script_text,
        db_path=db_path,
    )
    return {
        "book_id": book_id,
        "language": language,
        "script_text": script_text,
        "sample_rate": 24000,
        "has_content": True,
        "cache_hit": False,
    }
