"""Bilingual Micro-Bridges glossary service (Feature 6).

WHY: Readers often stumble on dense idioms or jargon. Caching Mayura v1
translations in SQLite keyed by (chapter_id, target_language, mode, phrase)
ensures repeated opens cost ₹0 and return instantaneously.
"""

from __future__ import annotations

from typing import Any

from backend.db import database
from backend.services.chunker import sanitize_markdown
from backend.services.sarvam_client import SarvamClientWrapper

MAX_MAYURA_CHARS = 1000


def _select_phrases(chapter: dict[str, Any]) -> list[str]:
    """Pick up to 5 idioms, falling back to top 3 keyterms if idioms are empty."""
    idioms = [str(p).strip() for p in (chapter.get("idioms") or []) if str(p).strip()]
    if idioms:
        return idioms[:5]
    keyterms = [str(k).strip() for k in (chapter.get("keyterms") or []) if str(k).strip()]
    return keyterms[:3]


async def get_or_create_glossary(
    *,
    book: dict[str, Any],
    chapter: dict[str, Any],
    mode: str = "code-mixed",
    sarvam_client: SarvamClientWrapper | None = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Return cached Mayura micro-bridge entries or generate and cache them."""
    chapter_id = int(chapter["id"])
    target_language = str(book.get("preferred_language") or "en-IN")

    cached = await database.get_cached_glossary(
        chapter_id,
        target_language,
        mode,
        db_path=db_path,
    )
    if cached:
        return {
            "chapter_id": chapter_id,
            "target_language": target_language,
            "mode": mode,
            "cache_hit": True,
            "entries": cached,
        }

    client = sarvam_client or SarvamClientWrapper(db_path=db_path)
    phrases = _select_phrases(chapter)
    if not phrases:
        # WHY: Backfill idioms/keyterms from stored Markdown if initial extraction returned empty.
        markdown = sanitize_markdown(
            await database.get_chapter_markdown(chapter_id, db_path=db_path)
        )
        if markdown:
            keyterms, idioms = await client.extract_keyterms_and_idioms(
                markdown_text=markdown,
                language=target_language,
            )
            if keyterms or idioms:
                await database.update_chapter_terms(
                    chapter_id,
                    keyterms,
                    idioms,
                    db_path=db_path,
                )
                phrases = _select_phrases({"idioms": idioms, "keyterms": keyterms})
    if not phrases:
        return {
            "chapter_id": chapter_id,
            "target_language": target_language,
            "mode": mode,
            "cache_hit": False,
            "entries": [],
        }

    # WHY: Enforce Mayura v1's hard 1000-character input cap per phrase before calling the API.
    bounded_phrases = [p[:MAX_MAYURA_CHARS] for p in phrases]
    entries: list[dict[str, str]] = []

    if target_language == "en-IN":
        # WHY: Skip redundant en-IN -> en-IN Mayura calls and return clean English cues.
        for phrase in bounded_phrases:
            entries.append(
                {
                    "phrase": phrase,
                    "translation": f"Key phrase from '{chapter.get('title', 'this chapter')}' — notice how it shapes the author's idea.",
                    "mode": mode,
                }
            )
    else:
        for phrase in bounded_phrases:
            translated = await client.translate_text_mayura(
                text=phrase,
                target_language_code=target_language,
                source_language_code="en-IN",
                mode=mode,
            )
            entries.append(
                {
                    "phrase": phrase,
                    "translation": translated,
                    "mode": mode,
                }
            )

    saved = await database.save_glossary_entries(
        chapter_id,
        target_language,
        mode,
        entries,
        db_path=db_path,
    )
    return {
        "chapter_id": chapter_id,
        "target_language": target_language,
        "mode": mode,
        "cache_hit": False,
        "entries": saved,
    }
