"""Glass-Box Mastery Gate powered by local embeddings and Sarvam Prism."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.db import database
from backend.services.chunker import cosine_similarity, dot_product, unpack_embedding
from backend.services.sarvam_client import SarvamClientWrapper

# WHY: Raw top probability below 0.65 triggers a conservative clarifying nudge
# instead of overconfidently advancing or flagging the reader.
PRISM_CONFIDENCE_THRESHOLD = 0.65
MAX_ROLLING_SUMMARY_CHARS = 1200

COMPREHENSION_LEVELS = [
    "no_understanding",
    "surface",
    "partial",
    "solid",
    "deep_mastery",
]


def retrieve_top_chunks(
    *,
    query_embedding: list[float],
    chunk_rows: list[dict[str, Any]],
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """Score chapter chunks against the transcript embedding and return top_k."""
    scored: list[dict[str, Any]] = []
    for row in chunk_rows:
        blob = row.get("embedding_blob")
        if not blob:
            continue
        vec = unpack_embedding(blob)
        if not vec or len(vec) != len(query_embedding):
            continue
        # WHY: Prefer cosine_similarity for safety while using dot_product directly
        # if callers pass unit-normalized embeddings; both produce identical ordering.
        score = cosine_similarity(query_embedding, vec)
        if score == 0.0 and any(query_embedding) and any(vec):
            score = dot_product(query_embedding, vec)
        scored.append({**row, "score": float(score)})

    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]


def _build_prism_questions() -> dict[str, Any]:
    return {
        "comprehension_depth": {
            "type": "score",
            "instructions": (
                "Rate how accurately and deeply the reader's spoken summary explains "
                "the core ideas in the retrieved book excerpts."
            ),
            "criteria": COMPREHENSION_LEVELS,
        },
        "factual_misconception": {
            "type": "noul",
            "instructions": (
                "Does the reader state a factual misconception that contradicts "
                "the retrieved book excerpts?"
            ),
        },
        "missed_key_causal_link": {
            "type": "noul",
            "instructions": (
                "Did the reader omit an important cause-and-effect link present in "
                "the retrieved book excerpts?"
            ),
        },
        "next_action": {
            "type": "choice",
            "instructions": (
                "Choose the single best coaching move for the reader based on their "
                "spoken recall and the book excerpts."
            ),
            "criteria": {
                "advance_chapter": "Reader shows solid/deep mastery with no major misconception.",
                "socratic_nudge": "Reader mostly understands but missed a key causal link or nuance.",
                "bilingual_analogy": "Reader struggled with an abstract idea and benefits from a bilingual analogy.",
                "revisit_page": "Reader has a major misconception or very little recall and should re-read.",
            },
        },
    }


def _parse_noul_result(raw: dict[str, Any]) -> dict[str, Any]:
    yes_prob = float(raw.get("noul", 0.0))
    yes_prob = max(0.0, min(1.0, yes_prob))
    no_prob = round(1.0 - yes_prob, 6)
    probs = {"true": round(yes_prob, 6), "false": no_prob}
    top_option = "true" if yes_prob >= 0.5 else "false"
    return {
        "type": "noul",
        "top_option": top_option,
        "top_probability": probs[top_option],
        "probabilities": probs,
    }


def _parse_choice_result(raw: dict[str, Any]) -> dict[str, Any]:
    raw_probs = raw.get("probabilities") or {}
    probs = {str(k): round(float(v), 6) for k, v in raw_probs.items()}
    choice = raw.get("choice")
    if probs:
        # WHY: Always route on the RAW top probability from `probabilities`,
        # never on Prism's rescaled `confidence` field.
        if choice is not None and str(choice) in probs:
            top_option = str(choice)
        else:
            top_option = max(probs, key=lambda k: probs[k])
        top_probability = float(probs[top_option])
    else:
        top_option = str(choice or "clarifying_nudge")
        top_probability = float(raw.get("top_probability", 0.0))
        probs = {top_option: round(top_probability, 6)}
    return {
        "type": "choice",
        "top_option": top_option,
        "top_probability": top_probability,
        "probabilities": probs,
    }


def _parse_score_result(raw: dict[str, Any]) -> tuple[dict[str, Any], float]:
    raw_probs = raw.get("probabilities") or {}
    legend = raw.get("legend") or {}
    probs: dict[str, float] = {}
    for k, v in raw_probs.items():
        label = str(legend.get(str(k), k))
        probs[label] = round(float(v), 6)

    score_value = raw.get("score")
    if score_value is None and raw_probs:
        level_index = {name: float(idx) for idx, name in enumerate(COMPREHENSION_LEVELS)}
        weighted = 0.0
        for k, v in raw_probs.items():
            key_str = str(k)
            if key_str.isdigit():
                weighted += float(key_str) * float(v)
            elif key_str in level_index:
                weighted += level_index[key_str] * float(v)
        score_value = weighted
    numeric_score = float(score_value or 0.0)
    numeric_score = max(0.0, min(4.0, numeric_score))

    if probs:
        top_option = max(probs, key=lambda k: probs[k])
        top_probability = float(probs[top_option])
    else:
        idx = int(round(numeric_score))
        top_option = COMPREHENSION_LEVELS[min(max(idx, 0), len(COMPREHENSION_LEVELS) - 1)]
        top_probability = float(raw.get("top_probability", 0.0))
        probs = {top_option: round(top_probability, 6)}

    return (
        {
            "type": "score",
            "top_option": top_option,
            "top_probability": top_probability,
            "probabilities": probs,
        },
        numeric_score,
    )


def _update_rolling_summary(
    existing_summary: str,
    chapter_title: str,
    transcript: str,
    routed_action: str,
) -> str:
    snippet = " ".join(transcript.split())[:220]
    recap = f"[{chapter_title} -> {routed_action}] {snippet}"
    combined = f"{existing_summary.strip()}\n{recap}".strip() if existing_summary.strip() else recap
    if len(combined) > MAX_ROLLING_SUMMARY_CHARS:
        combined = combined[-MAX_ROLLING_SUMMARY_CHARS:]
    return combined


def _compute_updated_mastery(existing_mastery: float, comprehension_score: float) -> float:
    session_pct = (comprehension_score / 4.0) * 100.0
    if existing_mastery <= 0.0:
        return round(session_pct, 2)
    # Smoothly blend previous mastery with the latest recall session.
    return round((existing_mastery * 0.4) + (session_pct * 0.6), 2)


async def evaluate_recall_mastery(
    *,
    book: dict[str, Any],
    chapter: dict[str, Any],
    transcript: str,
    matched_keyterms: list[str],
    sarvam_client: SarvamClientWrapper | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Retrieve top 3 chapter chunks, run Sarvam Prism, persist session & dual memory."""
    client = (
        sarvam_client
        if sarvam_client is not None
        else SarvamClientWrapper(db_path=str(db_path) if db_path else None)
    )

    chunk_rows = await database.get_chapter_chunks(chapter["id"], db_path=db_path)
    embeddings = await client.embed_texts(texts=[transcript], is_query=True)
    query_embedding = embeddings[0] if embeddings else []

    top_chunks = retrieve_top_chunks(
        query_embedding=query_embedding,
        chunk_rows=chunk_rows,
        top_k=3,
    )

    state = {
        "preferred_language": book.get("preferred_language", "en-IN"),
        "rolling_summary": book.get("rolling_summary", ""),
        "chapter_title": chapter.get("title", ""),
        "top_chunks": [str(c.get("content", ""))[:600] for c in top_chunks],
        "reader_transcript": transcript,
    }
    questions = _build_prism_questions()

    prism_raw = await client.evaluate_mastery_prism(state=state, questions=questions)
    answers = prism_raw.get("answers", prism_raw)

    comprehension_depth, numeric_score = _parse_score_result(answers.get("comprehension_depth", {}))
    factual_misconception = _parse_noul_result(answers.get("factual_misconception", {}))
    missed_key_causal_link = _parse_noul_result(answers.get("missed_key_causal_link", {}))
    next_action = _parse_choice_result(answers.get("next_action", {}))

    raw_top_prob = float(next_action["top_probability"])
    if raw_top_prob < PRISM_CONFIDENCE_THRESHOLD:
        routed_action = "clarifying_nudge"
        confidence_badge = "low_confidence_safe_route"
    else:
        routed_action = next_action["top_option"]
        confidence_badge = "high_confidence"

    updated_summary = _update_rolling_summary(
        existing_summary=str(book.get("rolling_summary") or ""),
        chapter_title=str(chapter.get("title") or "Chapter"),
        transcript=transcript,
        routed_action=routed_action,
    )
    updated_mastery = _compute_updated_mastery(
        existing_mastery=float(book.get("mastery_pct") or 0.0),
        comprehension_score=numeric_score,
    )

    session = await database.create_reading_session(
        book_id=book["id"],
        chapter_id=chapter["id"],
        transcript=transcript,
        matched_keyterms=matched_keyterms,
        prism_raw=prism_raw,
        routed_action=routed_action,
        top_probability=raw_top_prob,
        comprehension_score=numeric_score,
        factual_misconception_prob=float(factual_misconception["probabilities"]["true"]),
        missed_causal_link_prob=float(missed_key_causal_link["probabilities"]["true"]),
        mastery_score=updated_mastery,
        db_path=db_path,
    )
    await database.update_book_memory(
        book_id=book["id"],
        rolling_summary=updated_summary,
        mastery_pct=updated_mastery,
        db_path=db_path,
    )

    retrieved_refs = [
        {
            "chunk_id": int(c["id"]),
            "chunk_index": int(c["chunk_index"]),
            "score": round(float(c["score"]), 4),
            "excerpt": str(c.get("content", ""))[:240],
        }
        for c in top_chunks
    ]

    return {
        "session_id": int(session["id"]),
        "book_id": int(book["id"]),
        "chapter_id": int(chapter["id"]),
        "comprehension_depth": comprehension_depth,
        "factual_misconception": factual_misconception,
        "missed_key_causal_link": missed_key_causal_link,
        "next_action": next_action,
        "routed_action": routed_action,
        "top_probability": raw_top_prob,
        "confidence_badge": confidence_badge,
        "retrieved_chunks": retrieved_refs,
        "updated_rolling_summary": updated_summary,
        "updated_mastery_pct": updated_mastery,
    }
