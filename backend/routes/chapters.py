"""Chapter upload and listing routes for Feature 2."""

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
import httpx

from backend.auth import get_current_user
from backend.config import get_settings
from backend.db import database
from backend.models.schemas import (
    AsyncJobAcceptedResponse,
    ChapterResponse,
    ChapterUploadResponse,
    IngestionJobResponse,
    LegibilityCheckItem,
    LegibilityCheckResponse,
)
from backend.services.ingestion import ingest_chapter_files
from backend.services.quota import QuotaExceededError, check_and_consume_quota
from backend.services.storage import get_storage_backend
from backend.services.sarvam_client import (
    SarvamClientWrapper,
    SarvamCreditsExhaustedError,
)

router = APIRouter(prefix="/api/books/{book_id}/chapters", tags=["chapters"])

ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}
IMAGE_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}
LEGIBILITY_THRESHOLD = 0.60
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MiB Doc AI cap
MAX_IMAGE_COUNT = 3


def validate_magic_bytes(data: bytes, content_type: str) -> bool:
    """Verify file contents match declared PDF/image MIME type (reject spoofed extensions)."""
    if content_type == "application/pdf":
        return data.startswith(b"%PDF")
    if content_type in {"image/jpeg", "image/jpg"}:
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


def get_sarvam_client():
    """Overridable factory so tests can inject a mock SarvamClientWrapper."""
    return None


@router.get("", response_model=list[ChapterResponse])
async def list_chapters(
    book_id: int,
    current_user: dict = Depends(get_current_user),
) -> list[dict]:
    """List all ingested chapters for a book owned by the authenticated user."""
    book = await database.get_book_by_id(book_id, user_id=int(current_user["id"]))
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    return await database.list_chapters_for_book(book_id)


@router.post(
    "/check-legibility",
    response_model=LegibilityCheckResponse,
)
async def check_legibility(
    book_id: int,
    files: list[UploadFile] = File(...),
    current_user: dict = Depends(get_current_user),
) -> LegibilityCheckResponse:
    """Pre-check page photos with Sarvam Clef before spending Document AI credits."""
    book = await database.get_book_by_id(book_id, user_id=int(current_user["id"]))
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )

    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a PDF or 1–3 page photos.",
        )

    client = get_sarvam_client() or SarvamClientWrapper()
    results: list[LegibilityCheckItem] = []

    for upload in files:
        content_type = (upload.content_type or "").lower()
        if content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file type: {content_type or 'unknown'}. Upload PDF, JPG, PNG, or WEBP.",
            )
        raw = await upload.read()
        if not raw:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Uploaded file '{upload.filename}' is empty.",
            )

        filename = upload.filename or "page"
        if content_type == "application/pdf":
            # WHY: PDFs carry embedded/vector pages that skip the camera-photo pre-check.
            results.append(
                LegibilityCheckItem(
                    filename=filename,
                    is_legible=True,
                    legible_probability=1.0,
                    warning=None,
                )
            )
            continue

        try:
            probability = await client.check_image_legibility_clef(
                image_bytes=raw,
                content_type=content_type,
            )
        except SarvamCreditsExhaustedError as exc:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=str(exc),
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Upstream Sarvam API error ({exc.response.status_code}): {exc.response.text[:250]}",
            ) from exc
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc

        is_legible = probability >= LEGIBILITY_THRESHOLD
        warning = (
            None
            if is_legible
            else "Photo looks blurry or dim — consider retaking before spending Document AI credits."
        )
        results.append(
            LegibilityCheckItem(
                filename=filename,
                is_legible=is_legible,
                legible_probability=round(float(probability), 4),
                warning=warning,
            )
        )

    return LegibilityCheckResponse(
        book_id=book_id,
        all_legible=all(item.is_legible for item in results),
        results=results,
    )


@router.post(
    "/upload",
    response_model=ChapterUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_chapter(
    book_id: int,
    chapter_label: str = Form(..., min_length=1, max_length=200),
    files: list[UploadFile] = File(...),
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Upload 1 PDF or 1–3 page photos, cache via SHA-256, parse, and embed."""
    book = await database.get_book_by_id(book_id, user_id=int(current_user["id"]))
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )

    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a PDF or 1–3 page photos.",
        )

    file_tuples: list[tuple[str, bytes, str]] = []
    total_bytes = 0
    for upload in files:
        content_type = (upload.content_type or "").lower()
        if content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file type: {content_type or 'unknown'}. Upload PDF, JPG, PNG, or WEBP.",
            )
        raw = await upload.read()
        if not raw:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Uploaded file '{upload.filename}' is empty.",
            )
        max_bytes = get_settings().max_upload_bytes
        if len(raw) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Uploaded file '{upload.filename}' exceeds the {get_settings().max_upload_mb} MB limit.",
            )
        if not validate_magic_bytes(raw, content_type):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Uploaded file '{upload.filename}' content does not match {content_type}.",
            )
        total_bytes += len(raw)
        if total_bytes > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Total upload exceeds the 100 MiB limit.",
            )
        file_tuples.append((upload.filename or "page", raw, content_type))

    has_pdf = any(ct == "application/pdf" for _, _, ct in file_tuples)
    if has_pdf and len(file_tuples) > 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Upload either a single chapter PDF or up to 3 page photos.",
        )
    if not has_pdf and len(file_tuples) > MAX_IMAGE_COUNT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You can upload up to {MAX_IMAGE_COUNT} page photos at a time.",
        )

    try:
        await check_and_consume_quota(
            user_id=int(current_user["id"]),
            resource="pages",
            units=len(file_tuples),
        )
    except QuotaExceededError as exc:
        return JSONResponse(status_code=status.HTTP_429_TOO_MANY_REQUESTS, content=exc.to_payload())

    try:
        result = await ingest_chapter_files(
            book_id=book_id,
            chapter_label=chapter_label,
            files=file_tuples,
            language=book["preferred_language"],
            sarvam_client=get_sarvam_client(),
        )
    except SarvamCreditsExhaustedError as exc:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=str(exc),
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Upstream Sarvam API error ({exc.response.status_code}): {exc.response.text[:250]}",
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return result


async def _run_ingestion_job(
    *,
    job_id: str,
    book_id: int,
    user_id: int,
    chapter_label: str,
    file_tuples: list[tuple[str, bytes, str]],
    language: str,
) -> None:
    await database.update_ingestion_job(job_id=job_id, status="processing")
    try:
        result = await ingest_chapter_files(
            book_id=book_id,
            chapter_label=chapter_label,
            files=file_tuples,
            language=language,
            sarvam_client=get_sarvam_client(),
        )
        await database.update_ingestion_job(
            job_id=job_id,
            status="completed",
            chapter_id=int(result["id"]),
        )
    except Exception as exc:
        await database.update_ingestion_job(
            job_id=job_id,
            status="failed",
            error_message=str(exc)[:300],
        )


@router.post(
    "/upload-async",
    response_model=AsyncJobAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_chapter_async(
    book_id: int,
    background_tasks: BackgroundTasks,
    chapter_label: str = Form(..., min_length=1, max_length=200),
    files: list[UploadFile] = File(...),
    current_user: dict = Depends(get_current_user),
):
    """Queue chapter ingestion as a background job and return HTTP 202 + job_id."""
    user_id = int(current_user["id"])
    book = await database.get_book_by_id(book_id, user_id=user_id)
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a PDF or 1–3 page photos.",
        )

    storage = get_storage_backend()
    file_tuples: list[tuple[str, bytes, str]] = []
    job_id = uuid.uuid4().hex
    for idx, upload in enumerate(files):
        content_type = (upload.content_type or "").lower()
        if content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file type: {content_type or 'unknown'}.",
            )
        raw = await upload.read()
        if not raw:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Uploaded file '{upload.filename}' is empty.",
            )
        filename = upload.filename or f"page-{idx}"
        storage.put_bytes(f"uploads/{job_id}/{idx}_{filename}", raw, content_type=content_type)
        file_tuples.append((filename, raw, content_type))

    try:
        await check_and_consume_quota(
            user_id=user_id,
            resource="pages",
            units=len(file_tuples),
        )
    except QuotaExceededError as exc:
        return JSONResponse(status_code=status.HTTP_429_TOO_MANY_REQUESTS, content=exc.to_payload())

    await database.create_ingestion_job(job_id=job_id, user_id=user_id, book_id=book_id)
    background_tasks.add_task(
        _run_ingestion_job,
        job_id=job_id,
        book_id=book_id,
        user_id=user_id,
        chapter_label=chapter_label,
        file_tuples=file_tuples,
        language=book["preferred_language"],
    )
    return AsyncJobAcceptedResponse(job_id=job_id, book_id=book_id, status="queued")


@router.get(
    "/jobs/{job_id}",
    response_model=IngestionJobResponse,
)
async def get_chapter_job_status(
    book_id: int,
    job_id: str,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Poll the status of a user's async chapter ingestion job."""
    job = await database.get_ingestion_job(
        job_id=job_id,
        user_id=int(current_user["id"]),
        book_id=book_id,
    )
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingestion job not found",
        )
    return job
