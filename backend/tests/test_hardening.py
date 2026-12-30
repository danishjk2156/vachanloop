"""Phase 4 tests: magic-byte upload validation, 5 MB cap, /health, /ready & CORS parsing."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.config import Settings, get_settings
from backend.main import create_app


@pytest.fixture
def hardening_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = str(tmp_path / "test_hardening.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")  # Use 1 MB cap in test for speed
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()


def test_health_and_ready_endpoints(hardening_client: TestClient) -> None:
    assert hardening_client.get("/health").status_code == 200
    assert hardening_client.get("/api/health").status_code == 200

    ready = hardening_client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["db"] == "sqlite"


def test_cors_origins_parses_comma_separated_env() -> None:
    s = Settings(CORS_ORIGINS="https://a.vercel.app, https://b.vercel.app")
    assert s.cors_origins == ["https://a.vercel.app", "https://b.vercel.app"]
    s_json = Settings(CORS_ORIGINS='["https://c.onrender.com"]')
    assert s_json.cors_origins == ["https://c.onrender.com"]


def test_upload_rejects_spoofed_magic_bytes_and_oversized_file(
    hardening_client: TestClient,
) -> None:
    book = hardening_client.post(
        "/api/books",
        json={"title": "Security Test", "author": "QA", "preferred_language": "en-IN"},
    ).json()

    # Fake PDF (missing %PDF magic header) must be rejected with 400.
    spoofed = hardening_client.post(
        f"/api/books/{book['id']}/chapters/upload",
        data={"chapter_label": "Bad PDF"},
        files=[("files", ("fake.pdf", b"not-actually-a-pdf", "application/pdf"))],
    )
    assert spoofed.status_code == 400
    assert "does not match" in spoofed.json()["detail"].lower()

    # Oversized (> 1 MB test cap) valid PDF must be rejected with 413.
    big_pdf = b"%PDF-1.4\n" + (b"x" * (1024 * 1024 + 100))
    oversized = hardening_client.post(
        f"/api/books/{book['id']}/chapters/upload",
        data={"chapter_label": "Huge PDF"},
        files=[("files", ("huge.pdf", big_pdf, "application/pdf"))],
    )
    assert oversized.status_code == 413
