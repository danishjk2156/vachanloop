"""Mocked tests for Feature 2: SHA-256 cache, chunking, embeddings, and upload route."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.config import get_settings
from backend.db import database
from backend.main import create_app
from backend.routes import chapters as chapters_route
from backend.services.chunker import (
    EMBEDDING_DIM,
    chunk_markdown,
    cosine_similarity,
    pack_embedding,
    unpack_embedding,
)


class _FakeSarvamClient:
    """In-memory mock client so tests spend ₹0 on Sarvam APIs."""

    def __init__(self) -> None:
        self.parse_calls = 0
        self.keyterms_calls = 0
        self.embed_calls = 0

    async def parse_document_to_markdown(self, *, files, language):
        self.parse_calls += 1
        return (
            "# Chapter 1: Atomic Habits\n\n"
            + ("Small daily habits compound over time into remarkable results. " * 25)
            + "\n\n## Systems vs Goals\n\n"
            + ("Goals are about results. Systems are about the processes that lead to them. " * 25),
            len(files),
        )

    async def extract_keyterms_and_idioms(self, *, markdown_text, language):
        self.keyterms_calls += 1
        return (
            ["compound interest", "systems", "goals"],
            ["double-edged sword", "tipping point"],
        )

    async def embed_texts(self, *, texts, is_query=False):
        self.embed_calls += 1
        vectors = []
        for idx, _ in enumerate(texts):
            vec = [0.0] * EMBEDDING_DIM
            vec[idx % EMBEDDING_DIM] = 1.0
            vectors.append(vec)
        return vectors


@pytest.fixture
def fake_client():
    return _FakeSarvamClient()


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_client: _FakeSarvamClient):
    db_file = str(tmp_path / "test_ingestion.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    monkeypatch.setattr(chapters_route, "get_sarvam_client", lambda: fake_client)
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


def test_chunk_markdown_respects_headings_and_max_words() -> None:
    md = (
        "# Heading One\n\n"
        + ("alpha " * 320)
        + "\n\n# Heading Two\n\n"
        + ("beta " * 320)
    )
    chunks = chunk_markdown(md, target_words=300, max_words=450)
    assert len(chunks) == 2
    assert "# Heading One" in chunks[0]
    assert "# Heading Two" in chunks[1]


def test_embedding_pack_unpack_roundtrip_and_similarity() -> None:
    vec_a = [0.0] * EMBEDDING_DIM
    vec_a[0] = 0.6
    vec_a[1] = 0.8

    blob = pack_embedding(vec_a)
    assert len(blob) == EMBEDDING_DIM * 4

    restored = unpack_embedding(blob)
    assert len(restored) == EMBEDDING_DIM
    assert cosine_similarity(vec_a, restored) == pytest.approx(1.0, abs=1e-6)


def test_upload_caches_on_sha256_and_skips_api_calls(
    client: TestClient,
    fake_client: _FakeSarvamClient,
) -> None:
    book_res = client.post(
        "/api/books",
        json={"title": "Atomic Habits", "author": "James Clear", "preferred_language": "ta-IN"},
    )
    assert book_res.status_code == 201
    book_id = book_res.json()["id"]

    pdf_bytes = b"%PDF-1.4 fake chapter content for sha256 test"

    first = client.post(
        f"/api/books/{book_id}/chapters/upload",
        data={"chapter_label": "Chapter 1"},
        files=[("files", ("ch1.pdf", pdf_bytes, "application/pdf"))],
    )
    assert first.status_code == 201
    first_body = first.json()
    assert first_body["cache_hit"] is False
    assert first_body["status"] == "completed"
    assert first_body["chunk_count"] >= 2
    assert "compound interest" in first_body["keyterms"]
    assert "double-edged sword" in first_body["idioms"]
    assert fake_client.parse_calls == 1
    assert fake_client.keyterms_calls == 1
    assert fake_client.embed_calls == 1

    # Uploading the exact same file again must hit SHA-256 cache (₹0).
    second = client.post(
        f"/api/books/{book_id}/chapters/upload",
        data={"chapter_label": "Chapter 1 Retry"},
        files=[("files", ("ch1.pdf", pdf_bytes, "application/pdf"))],
    )
    assert second.status_code == 201
    second_body = second.json()
    assert second_body["cache_hit"] is True
    assert second_body["id"] == first_body["id"]
    assert fake_client.parse_calls == 1
    assert fake_client.keyterms_calls == 1
    assert fake_client.embed_calls == 1

    listed = client.get(f"/api/books/{book_id}/chapters")
    assert listed.status_code == 200
    assert len(listed.json()) == 1


def test_upload_rejects_unknown_book_and_bad_file_type(client: TestClient) -> None:
    missing = client.post(
        "/api/books/9999/chapters/upload",
        data={"chapter_label": "Ch 1"},
        files=[("files", ("ch1.pdf", b"%PDF", "application/pdf"))],
    )
    assert missing.status_code == 404

    book_res = client.post(
        "/api/books",
        json={"title": "Godaan", "author": "Premchand", "preferred_language": "hi-IN"},
    )
    book_id = book_res.json()["id"]

    bad_type = client.post(
        f"/api/books/{book_id}/chapters/upload",
        data={"chapter_label": "Ch 1"},
        files=[("files", ("notes.txt", b"hello", "text/plain"))],
    )
    assert bad_type.status_code == 400
