"""Companion routes: Voice Coach, Micro-Bridges, Re-Entry Recap & Streaming TTS."""

import hashlib

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse, StreamingResponse

from backend.auth import get_current_user
from backend.db import database
from backend.services.quota import QuotaExceededError, check_and_consume_quota
from backend.services.storage import get_storage_backend
from backend.models.schemas import (
    CoachRequest,
    CoachResponse,
    GlossaryRequest,
    GlossaryResponse,
    RecapResponse,
    TTSStreamRequest,
)
from backend.services.coach import generate_socratic_nudge
from backend.services.glossary import get_or_create_glossary
from backend.services.recap import generate_reentry_recap
from backend.services.sarvam_client import (
    SarvamClientWrapper,
    SarvamCreditsExhaustedError,
)

router = APIRouter(prefix="/api", tags=["companion"])


def get_sarvam_client():
    """Overridable factory so tests can inject a mock SarvamClientWrapper."""
    return None


async def _require_book(book_id: int, user_id: int) -> dict:
    book = await database.get_book_by_id(book_id, user_id=user_id)
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    return book


async def _require_book_and_chapter(
    book_id: int,
    chapter_id: int,
    user_id: int,
) -> tuple[dict, dict]:
    book = await _require_book(book_id, user_id)
    chapter = await database.get_chapter_by_id(chapter_id)
    if not chapter or chapter["book_id"] != book_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chapter not found for this book",
        )
    return book, chapter


@router.post(
    "/books/{book_id}/chapters/{chapter_id}/coach",
    response_model=CoachResponse,
)
async def coach_nudge(
    book_id: int,
    chapter_id: int,
    payload: CoachRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Generate a 2-sentence Socratic voice coach nudge in the book's language."""
    book, chapter = await _require_book_and_chapter(book_id, chapter_id, int(current_user["id"]))
    try:
        return await generate_socratic_nudge(
            book=book,
            chapter=chapter,
            routed_action=payload.routed_action,
            transcript=payload.transcript,
            excerpt=payload.excerpt,
            factual_misconception=payload.factual_misconception,
            missed_causal_link=payload.missed_causal_link,
            sarvam_client=get_sarvam_client(),
        )
    except SarvamCreditsExhaustedError as exc:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.post(
    "/books/{book_id}/chapters/{chapter_id}/glossary",
    response_model=GlossaryResponse,
)
async def chapter_glossary(
    book_id: int,
    chapter_id: int,
    payload: GlossaryRequest | None = None,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Return cached or freshly translated Mayura v1 bilingual micro-bridges."""
    book, chapter = await _require_book_and_chapter(book_id, chapter_id, int(current_user["id"]))
    mode = payload.mode if payload is not None else "code-mixed"
    try:
        return await get_or_create_glossary(
            book=book,
            chapter=chapter,
            mode=mode,
            sarvam_client=get_sarvam_client(),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except SarvamCreditsExhaustedError as exc:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.post(
    "/books/{book_id}/recap",
    response_model=RecapResponse,
)
async def book_recap(
    book_id: int,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Generate a warm ~45-second 'Previously On...' re-entry briefing script."""
    book = await _require_book(book_id, int(current_user["id"]))
    try:
        return await generate_reentry_recap(
            book=book,
            sarvam_client=get_sarvam_client(),
        )
    except SarvamCreditsExhaustedError as exc:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.post("/tts/stream")
async def stream_tts(
    payload: TTSStreamRequest,
    current_user: dict = Depends(get_current_user),
):
    """Stream raw MP3 audio bytes from Bulbul v4 Flash with SHA-256 audio caching & daily quota."""
    voice_id = "bulbul:v4-flash"
    cache_key = hashlib.sha256(
        f"{payload.text}|{voice_id}|{payload.language}|{payload.pace}|{payload.speech_sample_rate}".encode("utf-8")
    ).hexdigest()
    storage = get_storage_backend()

    # WHY: Serve cached audio for ₹0 without charging the user's daily TTS quota.
    cached_row = await database.get_audio_cache(cache_key)
    if cached_row:
        cached_bytes = storage.get_bytes(cached_row["storage_key"])
        if cached_bytes:
            return StreamingResponse(
                iter([cached_bytes]),
                media_type="audio/mpeg",
                headers={"X-Audio-Cache": "HIT"},
            )

    try:
        await check_and_consume_quota(
            user_id=int(current_user["id"]),
            resource="tts_chars",
            units=len(payload.text),
        )
    except QuotaExceededError as exc:
        return JSONResponse(status_code=status.HTTP_429_TOO_MANY_REQUESTS, content=exc.to_payload())

    client = get_sarvam_client() or SarvamClientWrapper()
    try:
        audio_iter = client.stream_tts_mp3(
            text=payload.text,
            target_language_code=payload.language,
            pace=payload.pace,
            speech_sample_rate=payload.speech_sample_rate,
        )
        # WHY: Pulling the first chunk inside try/except catches 402/502/empty-audio
        # errors before StreamingResponse commits HTTP 200 headers.
        first_chunk = await audio_iter.__anext__()
    except StopAsyncIteration as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Bulbul TTS returned an empty audio stream.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except SarvamCreditsExhaustedError as exc:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    async def _chained_and_cached_stream():
        chunks = [first_chunk]
        yield first_chunk
        async for chunk in audio_iter:
            chunks.append(chunk)
            yield chunk
        full_audio = b"".join(chunks)
        if full_audio:
            storage_key = f"tts/{cache_key}.mp3"
            storage.put_bytes(storage_key, full_audio, content_type="audio/mpeg")
            await database.save_audio_cache(
                cache_key=cache_key,
                language_code=payload.language,
                voice_id=voice_id,
                storage_key=storage_key,
                byte_size=len(full_audio),
            )

    return StreamingResponse(
        _chained_and_cached_stream(),
        media_type="audio/mpeg",
        headers={"X-Audio-Cache": "MISS"},
    )
