"""Spoken recall transcription and Glass-Box Mastery Gate routes (Features 3 & 4)."""

import math

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse

from backend.auth import get_current_user
from backend.db import database
from backend.services.quota import QuotaExceededError, check_and_consume_quota
from backend.models.schemas import (
    MasteryEvaluateRequest,
    MasteryEvaluateResponse,
    ReadingSessionResponse,
    RecallTranscribeResponse,
)
from backend.services.mastery_gate import evaluate_recall_mastery
from backend.services.sarvam_client import SarvamCreditsExhaustedError
from backend.services.speech_in import transcribe_recall_audio

router = APIRouter(prefix="/api/books/{book_id}", tags=["recall"])


def get_sarvam_client():
    """Overridable factory so tests can inject a mock SarvamClientWrapper."""
    return None


def _is_supported_audio_type(content_type: str) -> bool:
    normalized = (content_type or "").lower().split(";")[0].strip()
    return (
        normalized.startswith("audio/")
        or normalized in {"application/octet-stream", "video/webm"}
    )


async def _require_book_and_chapter(
    book_id: int,
    chapter_id: int,
    user_id: int,
) -> tuple[dict, dict]:
    book = await database.get_book_by_id(book_id, user_id=user_id)
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    chapter = await database.get_chapter_by_id(chapter_id)
    if not chapter or chapter["book_id"] != book_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chapter not found for this book",
        )
    return book, chapter


@router.post(
    "/chapters/{chapter_id}/transcribe",
    response_model=RecallTranscribeResponse,
)
async def transcribe_recall(
    book_id: int,
    chapter_id: int,
    file: UploadFile = File(...),
    duration_seconds: float | None = Form(default=None),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Transcribe a reader's spoken recall using Saaras v4 with chapter keyterms."""
    _book, chapter = await _require_book_and_chapter(book_id, chapter_id, int(current_user["id"]))

    content_type = (file.content_type or "").lower()
    if not _is_supported_audio_type(content_type):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio type: {content_type or 'unknown'}.",
        )

    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file is empty.",
        )

    estimated_seconds = max(1, math.ceil(duration_seconds)) if duration_seconds else 15
    try:
        await check_and_consume_quota(
            user_id=int(current_user["id"]),
            resource="stt_seconds",
            units=estimated_seconds,
        )
    except QuotaExceededError as exc:
        return JSONResponse(status_code=status.HTTP_429_TOO_MANY_REQUESTS, content=exc.to_payload())

    try:
        return await transcribe_recall_audio(
            chapter_id=chapter_id,
            file_bytes=audio_bytes,
            filename=file.filename or "recall.webm",
            content_type=content_type.split(";")[0].strip(),
            keyterms=chapter.get("keyterms", []),
            duration_seconds=duration_seconds,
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
    "/chapters/{chapter_id}/evaluate",
    response_model=MasteryEvaluateResponse,
)
async def evaluate_recall(
    book_id: int,
    chapter_id: int,
    payload: MasteryEvaluateRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Evaluate a spoken recall transcript via Sarvam Prism and update dual memory."""
    book, chapter = await _require_book_and_chapter(book_id, chapter_id, int(current_user["id"]))

    try:
        return await evaluate_recall_mastery(
            book=book,
            chapter=chapter,
            transcript=payload.transcript,
            matched_keyterms=payload.matched_keyterms,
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


@router.get("/sessions", response_model=list[ReadingSessionResponse])
async def list_sessions(
    book_id: int,
    current_user: dict = Depends(get_current_user),
) -> list[dict]:
    """List past spoken recall mastery sessions for a book owned by the authenticated user."""
    book = await database.get_book_by_id(book_id, user_id=int(current_user["id"]))
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    return await database.list_sessions_for_book(book_id)
