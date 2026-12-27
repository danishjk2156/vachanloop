"""Phase 1 tests: Supabase Bearer JWT verification & multi-tenant IDOR isolation."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import jwt
import pytest

from backend.config import get_settings
from backend.main import create_app

TEST_JWT_SECRET = "phase1-test-supabase-jwt-secret-key-32bytes"


def _make_jwt(sub: str, email: str, *, expired: bool = False) -> str:
    now = datetime.now(timezone.utc)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(hours=1)
    return jwt.encode(
        {"sub": sub, "email": email, "exp": int(exp.timestamp())},
        TEST_JWT_SECRET,
        algorithm="HS256",
    )


@pytest.fixture
def auth_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = str(tmp_path / "test_multitenant.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("AUTH_DISABLED", "false")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_JWT_SECRET)
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()


def test_unauthenticated_and_invalid_tokens_return_401(auth_client: TestClient) -> None:
    # Public health check stays accessible.
    assert auth_client.get("/api/health").status_code == 200

    # Protected routes fail closed without a Bearer token.
    assert auth_client.get("/api/books").status_code == 401
    assert auth_client.post("/api/books", json={"title": "X", "preferred_language": "en-IN"}).status_code == 401
    assert auth_client.get("/api/telemetry/summary").status_code == 401

    # Invalid & expired JWTs return 401.
    assert (
        auth_client.get("/api/books", headers={"Authorization": "Bearer not-a-jwt"}).status_code
        == 401
    )
    expired = _make_jwt("uid-expired", "exp@example.com", expired=True)
    assert (
        auth_client.get("/api/books", headers={"Authorization": f"Bearer {expired}"}).status_code
        == 401
    )


def test_cross_user_idor_isolation_across_books_and_subresources(
    auth_client: TestClient,
) -> None:
    token_a = _make_jwt("uid-alice", "alice@example.com")
    token_b = _make_jwt("uid-bob", "bob@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Alice creates a book.
    alice_book = auth_client.post(
        "/api/books",
        headers=headers_a,
        json={"title": "Alice Secret Book", "author": "Alice", "preferred_language": "hi-IN"},
    )
    assert alice_book.status_code == 201
    book_id = alice_book.json()["id"]

    # Bob creates his own book and only sees his own shelf.
    bob_book = auth_client.post(
        "/api/books",
        headers=headers_b,
        json={"title": "Bob Public Book", "author": "Bob", "preferred_language": "ta-IN"},
    )
    assert bob_book.status_code == 201

    alice_books = auth_client.get("/api/books", headers=headers_a).json()
    bob_books = auth_client.get("/api/books", headers=headers_b).json()
    assert [b["title"] for b in alice_books] == ["Alice Secret Book"]
    assert [b["title"] for b in bob_books] == ["Bob Public Book"]

    # Bob CANNOT access Alice's book or any sub-resource (returns 404, no data leak).
    assert auth_client.get(f"/api/books/{book_id}", headers=headers_b).status_code == 404
    assert auth_client.get(f"/api/books/{book_id}/chapters", headers=headers_b).status_code == 404
    assert auth_client.get(f"/api/books/{book_id}/sessions", headers=headers_b).status_code == 404
    assert auth_client.post(f"/api/books/{book_id}/recap", headers=headers_b).status_code == 404
    assert (
        auth_client.post(
            f"/api/books/{book_id}/chapters/1/glossary",
            headers=headers_b,
            json={"mode": "code-mixed"},
        ).status_code
        == 404
    )
    assert (
        auth_client.post(
            f"/api/books/{book_id}/chapters/1/evaluate",
            headers=headers_b,
            json={"transcript": "steal"},
        ).status_code
        == 404
    )
