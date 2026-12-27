"""Bookshelf API routes (tenant-scoped via Supabase auth)."""

from fastapi import APIRouter, Depends, HTTPException, status

from backend.auth import get_current_user
from backend.db import database
from backend.models.schemas import BookCreate, BookResponse

router = APIRouter(prefix="/api/books", tags=["books"])


@router.post("", response_model=BookResponse, status_code=status.HTTP_201_CREATED)
async def add_book(
    payload: BookCreate,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Create a new book owned by the authenticated user."""
    title = payload.title.strip()
    if not title:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Book title cannot be blank",
        )
    return await database.create_book(
        title=title,
        author=payload.author.strip(),
        preferred_language=payload.preferred_language,
        user_id=int(current_user["id"]),
    )


@router.get("", response_model=list[BookResponse])
async def get_books(
    current_user: dict = Depends(get_current_user),
) -> list[dict]:
    """Return books owned by the authenticated user."""
    return await database.list_books(user_id=int(current_user["id"]))


@router.get("/{book_id}", response_model=BookResponse)
async def get_book(
    book_id: int,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Return a single book owned by the authenticated user or 404."""
    book = await database.get_book_by_id(book_id, user_id=int(current_user["id"]))
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Book not found",
        )
    return book
