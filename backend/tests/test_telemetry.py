"""Automated tests for Feature 8: Engineering Telemetry Summary & HTTP 402 Resilience."""

from pathlib import Path

from fastapi.testclient import TestClient
import httpx
import pytest

from backend.config import get_settings
from backend.db.database import get_connection, init_db
from backend.main import create_app
from backend.routes import companion as companion_route
from backend.services.sarvam_client import (
    SarvamClientWrapper,
    SarvamCreditsExhaustedError,
)


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = str(tmp_path / "test_telemetry.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client, db_file
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_telemetry_summary_aggregates_p95_by_model_and_cache_stats(
    client,
) -> None:
    test_client, db_file = client
    await init_db(db_file)

    conn = await get_connection(db_file)
    try:
        await conn.execute(
            "INSERT INTO books (title, author, preferred_language) VALUES (?, ?, ?)",
            ("1984", "George Orwell", "ta-IN"),
        )
        await conn.execute(
            """
            INSERT INTO chapters (book_id, title, chapter_index, source_sha256, status, page_count)
            VALUES (1, 'Ch 1', 0, 'sha-test-1', 'completed', 2)
            """
        )
        await conn.execute(
            "INSERT INTO chunks (chapter_id, chunk_index, content, token_estimate) VALUES (1, 0, 'hello', 2)"
        )
        await conn.execute(
            """
            INSERT INTO glossary_cache (chapter_id, target_language, mode, phrase, translation)
            VALUES (1, 'ta-IN', 'code-mixed', 'wiped out', 'அழிஞ்சிடுச்சு')
            """
        )
        # Seed latencies: 100, 200, 300, 400, 2000 -> avg=600, nearest-rank p95=2000
        rows = [
            ("doc_ai.parse", "sarvam-doc-ai", 200, 100.0, None),
            ("embeddings.embed", "embeddinggemma-2", 200, 200.0, None),
            ("chat.keyterms", "sarvam-105b", 200, 300.0, None),
            ("translate.mayura", "mayura:v1", 200, 400.0, None),
            ("embeddings.embed", "embeddinggemma-2", 400, 2000.0, "HTTPStatusError"),
        ]
        for service, model, status_code, latency_ms, err in rows:
            await conn.execute(
                """
                INSERT INTO api_usage_log (service, model, status_code, latency_ms, error_message)
                VALUES (?, ?, ?, ?, ?)
                """,
                (service, model, status_code, latency_ms, err),
            )
        await conn.commit()
    finally:
        await conn.close()

    res = test_client.get("/api/telemetry/summary")
    assert res.status_code == 200
    body = res.json()

    assert body["total_calls"] == 5
    assert body["total_errors"] == 1
    assert body["avg_latency_ms"] == pytest.approx(600.0, abs=0.1)
    assert body["p95_latency_ms"] == pytest.approx(2000.0, abs=0.1)
    assert body["by_service"]["embeddings.embed"] == 2

    models = {item["model"]: item for item in body["by_model"]}
    assert models["embeddinggemma-2"]["calls"] == 2
    assert models["embeddinggemma-2"]["errors"] == 1
    assert models["embeddinggemma-2"]["avg_latency_ms"] == pytest.approx(1100.0, abs=0.1)

    assert body["cache_stats"] == {
        "books_count": 1,
        "chapters_cached": 1,
        "chunks_embedded": 1,
        "glossary_entries_cached": 1,
        "sessions_saved": 0,
    }
    assert len(body["recent_calls"]) == 5


class _MockPaymentRequiredError(Exception):
    def __init__(self) -> None:
        super().__init__("Payment Required")
        self.status_code = 402
        self.response = httpx.Response(status_code=402)


@pytest.mark.asyncio
async def test_sarvam_client_maps_402_to_credits_exhausted_error(tmp_path: Path) -> None:
    db_file = str(tmp_path / "test_402.db")
    await init_db(db_file)

    wrapper = SarvamClientWrapper(api_key="dummy", db_path=db_file, max_retries=2)

    async def fail_402():
        raise _MockPaymentRequiredError()

    with pytest.raises(SarvamCreditsExhaustedError):
        await wrapper.execute_with_retry(
            service="tts.bulbul_stream",
            model="bulbul:v4-flash",
            operation=fail_402,
        )


def test_tts_route_returns_402_on_credits_exhausted(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    test_client, _ = client

    class _ExhaustedClient:
        async def stream_tts_mp3(self, **_kwargs):
            raise SarvamCreditsExhaustedError("Credits exhausted.")
            yield b""  # pragma: no cover

    monkeypatch.setattr(companion_route, "get_sarvam_client", lambda: _ExhaustedClient())
    res = test_client.post(
        "/api/tts/stream",
        json={"text": "Hello", "language": "en-IN", "speech_sample_rate": 24000},
    )
    assert res.status_code == 402
    assert "credits" in res.json()["detail"].lower()
