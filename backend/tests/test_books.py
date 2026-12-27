"""Automated tests for Feature 1: Bilingual Bookshelf & Language Profile."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.config import get_settings
from backend.main import create_app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide a TestClient backed by an isolated temporary SQLite file."""
    db_file = str(tmp_path / "test_books.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    # WHY: get_settings() is cached via @lru_cache, so clear it per test
    # to pick up the isolated tmp_path DATABASE_PATH.
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


def test_create_and_list_books(client: TestClient) -> None:
    create_res = client.post(
        "/api/books",
        json={
            "title": "Atomic Habits",
            "author": "James Clear",
            "preferred_language": "ta-IN",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["title"] == "Atomic Habits"
    assert created["author"] == "James Clear"
    assert created["preferred_language"] == "ta-IN"
    assert created["rolling_summary"] == ""
    assert created["mastery_pct"] == 0.0

    list_res = client.get("/api/books")
    assert list_res.status_code == 200
    books = list_res.json()
    assert len(books) == 1
    assert books[0]["id"] == created["id"]


def test_get_book_by_id_and_404(client: TestClient) -> None:
    create_res = client.post(
        "/api/books",
        json={"title": "Deep Work", "author": "Cal Newport", "preferred_language": "hi-IN"},
    )
    book_id = create_res.json()["id"]

    found = client.get(f"/api/books/{book_id}")
    assert found.status_code == 200
    assert found.json()["title"] == "Deep Work"

    missing = client.get("/api/books/9999")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Book not found"


def test_rejects_invalid_language_code(client: TestClient) -> None:
    res = client.post(
        "/api/books",
        json={"title": "Invalid Lang Book", "preferred_language": "fr-FR"},
    )
    assert res.status_code == 422
