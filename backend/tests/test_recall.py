"""Automated tests for Feature 3: 60s Spoken Recall Studio (saaras:v4)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.config import get_settings
from backend.main import create_app
from backend.routes import chapters as chapters_route
from backend.routes import recall as recall_route
from backend.services.chunker import EMBEDDING_DIM
from backend.services.speech_in import find_matched_keyterms, sanitize_keyterms


class _FakeIngestionClient:
    async def parse_document_to_markdown(self, *, files, language):
        return (
            "# Chapter 1\n\n"
            + ("Small daily habits compound into remarkable results. " * 20),
            len(files),
        )

    async def extract_keyterms_and_idioms(self, *, markdown_text, language):
        # Include duplicates, blanks, and >64 char term to verify sanitization.
        return (
            ["compound interest", "Compound Interest", "", "Atomic Habits", "a" * 80],
            ["tipping point"],
        )

    async def embed_texts(self, *, texts, is_query=False):
        return [[1.0 if i == 0 else 0.0 for i in range(EMBEDDING_DIM)] for _ in texts]


class _FakeRecallClient:
    def __init__(self) -> None:
        self.rest_calls = 0
        self.stream_calls = 0
        self.last_keyterms: list[str] = []

    async def transcribe_audio_rest(self, *, file_bytes, filename, content_type, keyterms=None):
        self.rest_calls += 1
        self.last_keyterms = list(keyterms or [])
        return "Atomic Habits says small daily compound interest creates big change."

    async def transcribe_audio_stream(self, *, file_bytes, filename, content_type, keyterms=None):
        self.stream_calls += 1
        self.last_keyterms = list(keyterms or [])
        return "Long explanation about Atomic Habits over thirty seconds."


@pytest.fixture
def fake_recall_client():
    return _FakeRecallClient()


@pytest.fixture
def client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_recall_client: _FakeRecallClient,
):
    db_file = str(tmp_path / "test_recall.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    monkeypatch.setattr(chapters_route, "get_sarvam_client", lambda: _FakeIngestionClient())
    monkeypatch.setattr(recall_route, "get_sarvam_client", lambda: fake_recall_client)
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


def _seed_book_and_chapter(client: TestClient) -> tuple[int, int]:
    book = client.post(
        "/api/books",
        json={"title": "Atomic Habits", "author": "James Clear", "preferred_language": "ta-IN"},
    ).json()
    chapter = client.post(
        f"/api/books/{book['id']}/chapters/upload",
        data={"chapter_label": "Chapter 1"},
        files=[("files", ("ch1.pdf", b"%PDF-1.4 recall test", "application/pdf"))],
    ).json()
    return book["id"], chapter["id"]


def test_sanitize_keyterms_caps_and_deduplicates() -> None:
    raw = [f"term_{i}" for i in range(60)] + ["TERM_0", "  ", "x" * 90]
    cleaned = sanitize_keyterms(raw)
    assert len(cleaned) == 50
    assert all(len(t) <= 64 for t in cleaned)
    assert cleaned[0] == "term_0"


def test_find_matched_keyterms_case_insensitive() -> None:
    matched = find_matched_keyterms(
        "I learned about compound interest and ATOMIC HABITS today.",
        ["compound interest", "Atomic Habits", "systems"],
    )
    assert matched == ["compound interest", "Atomic Habits"]


def test_transcribe_routes_rest_under_28s_and_stream_over_28s(
    client: TestClient,
    fake_recall_client: _FakeRecallClient,
) -> None:
    book_id, chapter_id = _seed_book_and_chapter(client)

    rest_res = client.post(
        f"/api/books/{book_id}/chapters/{chapter_id}/transcribe",
        data={"duration_seconds": "20"},
        files=[("file", ("recall.webm", b"fake-audio-bytes", "audio/webm;codecs=opus"))],
    )
    assert rest_res.status_code == 200
    rest_body = rest_res.json()
    assert rest_body["route_used"] == "rest"
    assert rest_body["chapter_id"] == chapter_id
    assert "Atomic Habits" in rest_body["matched_keyterms"]
    assert "compound interest" in rest_body["matched_keyterms"]
    assert all(len(t) <= 64 for t in rest_body["all_keyterms_sent"])
    assert fake_recall_client.rest_calls == 1
    assert fake_recall_client.stream_calls == 0

    stream_res = client.post(
        f"/api/books/{book_id}/chapters/{chapter_id}/transcribe",
        data={"duration_seconds": "45"},
        files=[("file", ("long_recall.mp3", b"fake-long-audio-bytes", "audio/mpeg"))],
    )
    assert stream_res.status_code == 200
    stream_body = stream_res.json()
    assert stream_body["route_used"] == "stream"
    assert fake_recall_client.stream_calls == 1


def test_transcribe_rejects_empty_audio_and_missing_chapter(client: TestClient) -> None:
    book_id, chapter_id = _seed_book_and_chapter(client)

    empty_res = client.post(
        f"/api/books/{book_id}/chapters/{chapter_id}/transcribe",
        files=[("file", ("empty.wav", b"", "audio/wav"))],
    )
    assert empty_res.status_code == 400

    missing_res = client.post(
        f"/api/books/{book_id}/chapters/9999/transcribe",
        files=[("file", ("ok.wav", b"bytes", "audio/wav"))],
    )
    assert missing_res.status_code == 404
