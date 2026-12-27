"""Streaming Socratic Voice Coach service (Feature 5).

WHY: Turns the Glass-Box Mastery Gate's routed action and flagged comprehension
gaps into a warm, 2-sentence Socratic nudge spoken directly in the reader's
preferred language (with native script so Bulbul TTS pronounces Indic words cleanly).
"""

from __future__ import annotations

from typing import Any

from backend.services.sarvam_client import SarvamClientWrapper


def _build_coach_prompts(
    *,
    book: dict[str, Any],
    chapter: dict[str, Any],
    routed_action: str,
    transcript: str,
    excerpt: str,
    factual_misconception: bool,
    missed_causal_link: bool,
) -> tuple[str, str]:
    language = book.get("preferred_language", "en-IN")
    system_prompt = (
        "You are VachanLoop, a warm, encouraging Socratic reading coach. "
        f"Respond in the reader's preferred language ({language}). "
        "Write EXACTLY 2 short sentences: first affirm one thing the reader noticed, "
        "then ask one gentle guiding question that helps them discover the answer themselves. "
        "CRITICAL: Write all Indic words in their native script (never Romanized/transliterated spelling) "
        "so text-to-speech pronounces them accurately. Do not use bullet points, quotes, or markdown."
    )

    gaps: list[str] = []
    if factual_misconception:
        gaps.append("there was a factual misconception")
    if missed_causal_link:
        gaps.append("a key causal link was missed")
    gap_note = "; ".join(gaps) if gaps else "no major gap was flagged"

    user_prompt = (
        f"Book: {book.get('title', 'Unknown')}\n"
        f"Chapter: {chapter.get('title', 'Unknown')}\n"
        f"Routed action from Mastery Gate: {routed_action}\n"
        f"Gap flags: {gap_note}\n"
        f"Reader's spoken recall: {transcript[:600] or '(none)'}\n"
        f"Relevant book excerpt: {excerpt[:800] or '(none)'}\n\n"
        "Give a warm 2-sentence Socratic nudge tailored to this action."
    )
    return system_prompt, user_prompt


async def generate_socratic_nudge(
    *,
    book: dict[str, Any],
    chapter: dict[str, Any],
    routed_action: str,
    transcript: str = "",
    excerpt: str = "",
    factual_misconception: bool = False,
    missed_causal_link: bool = False,
    sarvam_client: SarvamClientWrapper | None = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Generate a concise 2-sentence Socratic voice coach nudge via sarvam-105b."""
    client = sarvam_client or SarvamClientWrapper(db_path=db_path)
    system_prompt, user_prompt = _build_coach_prompts(
        book=book,
        chapter=chapter,
        routed_action=routed_action,
        transcript=transcript,
        excerpt=excerpt,
        factual_misconception=factual_misconception,
        missed_causal_link=missed_causal_link,
    )
    nudge_text = await client.generate_chat_text(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        max_tokens=220,
        temperature=0.45,
        service="chat.coach",
    )
    return {
        "book_id": int(book["id"]),
        "chapter_id": int(chapter["id"]),
        "language": book.get("preferred_language", "en-IN"),
        "routed_action": routed_action,
        "nudge_text": nudge_text,
        "sample_rate": 24000,
    }
