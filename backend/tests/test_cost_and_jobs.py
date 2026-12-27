"""Phase 2 tests: TTS audio cache, recap DB cache, daily quotas (429), async jobs & 5xx retry."""

from pathlib import Path
from typing import AsyncIterator

from fastapi.testclient import TestClient
import httpx
import pytest

from backend.config import get_settings
from backend.db.database import init_db
from backend.main import create_app
from backend.routes import chapters as chapters_route
from backend.routes import companion as companion_route
from backend.routes import recall as recall_route
from backend.services.chunker import EMBEDDING_DIM
from backend.services.sarvam_client import SarvamClientWrapper


class _FakeIngestionClient:
    async def parse_document_to_markdown(self, *, files, language):
        return (
            "# Chapter 1\n\n"
            + ("Atomic habits compound daily into big results. " * 20),
            len(files),
        )

    async def extract_keyterms_and_idioms(self, *, markdown_text, language):
        return (["habits", "compounding"], ["tipping point"])

    async def embed_texts(self, *, texts, is_query=False):
        return [[1.0 if i == 0 else 0.0 for i in range(EMBEDDING_DIM)] for _ in texts]


class _FakeCompanionClient:
    def __init__(self) -> None:
        self.tts_calls = 0
        self.chat_calls = 0

    async def stream_tts_mp3(
        self,
        *,
        text: str,
        target_language_code: str,
        pace: float = 0.9,
        speech_sample_rate: int = 24000,
    ) -> AsyncIterator[bytes]:
        self.tts_calls += 1
        yield b"MP3-CACHED-BYTES-"
        yield b"12345"

    async def generate_chat_text(self, **_kwargs) -> str:
        self.chat_calls += 1
        return "Previously on Atomic Habits: small habits compound every day."


class _FakeRecallClient:
    async def transcribe_audio_rest(self, **_kwargs) -> str:
        return "Short summary."


@pytest.fixture
def phase2_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = str(tmp_path / "test_phase2.db")
    storage_dir = str(tmp_path / "storage")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("STORAGE_LOCAL_DIR", storage_dir)
    monkeypatch.setenv("DAILY_MAX_PAGES", "2")
    monkeypatch.setenv("DAILY_MAX_STT_SECONDS", "30")
    monkeypatch.setenv("DAILY_MAX_TTS_CHARS", "30")
    get_settings.cache_clear()

    fake_companion = _FakeCompanionClient()
    monkeypatch.setattr(chapters_route, "get_sarvam_client", lambda: _FakeIngestionClient())
    monkeypatch.setattr(companion_route, "get_sarvam_client", lambda: fake_companion)
    monkeypatch.setattr(recall_route, "get_sarvam_client", lambda: _FakeRecallClient())

    app = create_app()
    with TestClient(app) as client:
        yield client, fake_companion
    get_settings.cache_clear()


def test_tts_audio_cache_hit_skips_api_and_quota(phase2_client) -> None:
    client, fake_companion = phase2_client
    payload = {"text": "Hello reader!", "language": "en-IN", "speech_sample_rate": 24000}

    first = client.post("/api/tts/stream", json=payload)
    assert first.status_code == 200
    assert first.headers["x-audio-cache"] == "MISS"
    assert first.content == b"MP3-CACHED-BYTES-12345"
    assert fake_companion.tts_calls == 1

    # Second replay hits SHA-256 audio_cache (0 Bulbul calls, 0 quota charged!).
    second = client.post("/api/tts/stream", json=payload)
    assert second.status_code == 200
    assert second.headers["x-audio-cache"] == "HIT"
    assert second.content == b"MP3-CACHED-BYTES-12345"
    assert fake_companion.tts_calls == 1

    # Third *different* long text exceeds DAILY_MAX_TTS_CHARS (30) -> HTTP 429 with resets_at.
    over = client.post(
        "/api/tts/stream",
        json={"text": "This new sentence is longer than twenty chars!", "language": "en-IN"},
    )
    assert over.status_code == 429
    over_body = over.json()
    assert over_body["resource"] == "tts_chars"
    assert "resets_at" in over_body


def test_recap_db_cache_hit_skips_llm_calls(phase2_client) -> None:
    client, fake_companion = phase2_client
    book = client.post(
        "/api/books",
        json={"title": "Atomic Habits", "author": "James Clear", "preferred_language": "en-IN"},
    ).json()
    client.post(
        f"/api/books/{book['id']}/chapters/upload",
        data={"chapter_label": "Ch 1"},
        files=[("files", ("ch1.pdf", b"%PDF-1.4 recap cache", "application/pdf"))],
    )

    first = client.post(f"/api/books/{book['id']}/recap")
    assert first.status_code == 200
    assert first.json()["cache_hit"] is False
    assert fake_companion.chat_calls == 1

    second = client.post(f"/api/books/{book['id']}/recap")
    assert second.status_code == 200
    assert second.json()["cache_hit"] is True
    assert second.json()["script_text"] == first.json()["script_text"]
    assert fake_companion.chat_calls == 1


def test_async_ingestion_job_lifecycle_and_page_quota(phase2_client) -> None:
    client, _ = phase2_client
    book = client.post(
        "/api/books",
        json={"title": "1984", "author": "George Orwell", "preferred_language": "ta-IN"},
    ).json()

    accepted = client.post(
        f"/api/books/{book['id']}/chapters/upload-async",
        data={"chapter_label": "Chapter 1"},
        files=[("files", ("ch1.pdf", b"%PDF-1.4 async job 1", "application/pdf"))],
    )
    assert accepted.status_code == 202
    job_id = accepted.json()["job_id"]

    # TestClient executes BackgroundTasks synchronously before returning response.
    status_res = client.get(f"/api/books/{book['id']}/chapters/jobs/{job_id}")
    assert status_res.status_code == 200
    job = status_res.json()
    assert job["status"] == "completed"
    assert job["chapter_id"] is not None

    # Use up 2nd page quota.
    second = client.post(
        f"/api/books/{book['id']}/chapters/upload-async",
        data={"chapter_label": "Chapter 2"},
        files=[("files", ("ch2.pdf", b"%PDF-1.4 async job 2", "application/pdf"))],
    )
    assert second.status_code == 202

    # 3rd page hits DAILY_MAX_PAGES (2) -> HTTP 429 with resets_at.
    third = client.post(
        f"/api/books/{book['id']}/chapters/upload-async",
        data={"chapter_label": "Chapter 3"},
        files=[("files", ("ch3.pdf", b"%PDF-1.4 async job 3", "application/pdf"))],
    )
    assert third.status_code == 429
    assert third.json()["resource"] == "pages"
    assert "resets_at" in third.json()


def test_stt_daily_quota_returns_429_with_resets_at(phase2_client) -> None:
    client, _ = phase2_client
    book = client.post(
        "/api/books",
        json={"title": "Godaan", "author": "Premchand", "preferred_language": "hi-IN"},
    ).json()
    chapter = client.post(
        f"/api/books/{book['id']}/chapters/upload",
        data={"chapter_label": "Ch 1"},
        files=[("files", ("ch1.pdf", b"%PDF-1.4 stt quota", "application/pdf"))],
    ).json()

    ok = client.post(
        f"/api/books/{book['id']}/chapters/{chapter['id']}/transcribe",
        data={"duration_seconds": "20"},
        files=[("file", ("a.wav", b"audio-bytes", "audio/wav"))],
    )
    assert ok.status_code == 200

    # 20 + 20 = 40 > DAILY_MAX_STT_SECONDS (30) -> HTTP 429.
    over = client.post(
        f"/api/books/{book['id']}/chapters/{chapter['id']}/transcribe",
        data={"duration_seconds": "20"},
        files=[("file", ("b.wav", b"audio-bytes", "audio/wav"))],
    )
    assert over.status_code == 429
    assert over.json()["resource"] == "stt_seconds"
    assert "resets_at" in over.json()


class _MockServerError(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"HTTP {code}")
        self.status_code = code
        self.response = httpx.Response(status_code=code)


@pytest.mark.asyncio
async def test_sarvam_client_retries_transient_5xx_with_backoff(tmp_path: Path) -> None:
    db_file = str(tmp_path / "test_5xx.db")
    await init_db(db_file)
    sleeps: list[float] = []

    async def fake_sleep(sec: float) -> None:
        sleeps.append(sec)

    client = SarvamClientWrapper(
        api_key="dummy",
        db_path=db_file,
        max_retries=3,
        base_backoff_seconds=0.5,
        sleep_fn=fake_sleep,
    )

    attempts = 0

    async def flaky_5xx():
        nonlocal attempts
        attempts += 1
        if attempts <= 2:
            raise _MockServerError(503)
        return "recovered"

    result = await client.execute_with_retry(
        service="chat.coach",
        model="sarvam-105b",
        operation=flaky_5xx,
    )
    assert result == "recovered"
    assert attempts == 3
    assert sleeps == [0.5, 1.0]
