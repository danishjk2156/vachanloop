"""Scaffold verification tests for DB init, /api/health, and 429 retry logic."""

from pathlib import Path

import httpx
import pytest
import sqlite3

from backend.db.database import get_connection, init_db
from backend.main import create_app
from backend.services.sarvam_client import SarvamClientWrapper


@pytest.mark.asyncio
async def test_db_init_and_unique_sha256(tmp_path: Path) -> None:
    db_file = str(tmp_path / "test_vachanloop.db")
    await init_db(db_file)

    expected_tables = {
        "books",
        "chapters",
        "chunks",
        "reading_sessions",
        "api_usage_log",
    }

    conn = await get_connection(db_file)
    try:
        cursor = await conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
        rows = await cursor.fetchall()
        found_tables = {row["name"] for row in rows}
        assert expected_tables.issubset(found_tables)

        await conn.execute(
            "INSERT INTO books (title, author, preferred_language) VALUES (?, ?, ?)",
            ("Test Book", "Author", "en-IN"),
        )
        await conn.commit()

        await conn.execute(
            """
            INSERT INTO chapters (book_id, title, chapter_index, source_sha256)
            VALUES (1, 'Chapter 1', 0, 'abc123')
            """
        )
        await conn.commit()

        # Duplicate source_sha256 must be rejected by SQLite UNIQUE constraint.
        with pytest.raises(sqlite3.IntegrityError):
            await conn.execute(
                """
                INSERT INTO chapters (book_id, title, chapter_index, source_sha256)
                VALUES (1, 'Chapter 1 Duplicate', 1, 'abc123')
                """
            )
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_health_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = str(tmp_path / "health.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    await init_db(db_file)

    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "vachanloop-api"}


class _MockRateLimitError(Exception):
    def __init__(self, retry_after: str | None = None) -> None:
        super().__init__("Rate limit exceeded")
        self.status_code = 429
        headers = {"Retry-After": retry_after} if retry_after is not None else {}
        self.response = httpx.Response(status_code=429, headers=headers)


@pytest.mark.asyncio
async def test_sarvam_client_retries_429_honoring_retry_after(tmp_path: Path) -> None:
    db_file = str(tmp_path / "retry.db")
    await init_db(db_file)

    recorded_sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        recorded_sleeps.append(seconds)

    client = SarvamClientWrapper(
        api_key="dummy-test-key",
        db_path=db_file,
        max_retries=3,
        base_backoff_seconds=0.5,
        sleep_fn=fake_sleep,
    )

    attempts = 0

    async def flaky_operation() -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise _MockRateLimitError(retry_after="2")
        if attempts == 2:
            raise _MockRateLimitError(retry_after=None)
        return "ok"

    result = await client.execute_with_retry(
        service="doc_ai.parse",
        model="sarvam-doc-ai",
        operation=flaky_operation,
    )

    assert result == "ok"
    assert attempts == 3
    # First 429 honored Retry-After: 2; second fell back to 0.5 * 2^(2-1) = 1.0
    assert recorded_sleeps == [2.0, 1.0]

    conn = await get_connection(db_file)
    try:
        cursor = await conn.execute(
            "SELECT service, status_code, attempt FROM api_usage_log ORDER BY id"
        )
        rows = await cursor.fetchall()
        assert [(r["service"], r["status_code"], r["attempt"]) for r in rows] == [
            ("doc_ai.parse", 429, 1),
            ("doc_ai.parse", 429, 2),
            ("doc_ai.parse", 200, 3),
        ]
    finally:
        await conn.close()
