"""Automated tests for Feature 9: Clef Blurry-Photo Legibility Pre-Check."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.config import get_settings
from backend.main import create_app
from backend.routes import chapters as chapters_route


class _FakeClefClient:
    def __init__(self, probs_by_call: list[float]) -> None:
        self.probs = list(probs_by_call)
        self.calls: list[tuple[bytes, str]] = []

    async def check_image_legibility_clef(self, *, image_bytes: bytes, content_type: str) -> float:
        self.calls.append((image_bytes, content_type))
        return self.probs.pop(0) if self.probs else 0.9


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = str(tmp_path / "test_legibility.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


def _create_book(client: TestClient) -> int:
    return client.post(
        "/api/books",
        json={"title": "1984", "author": "George Orwell", "preferred_language": "ta-IN"},
    ).json()["id"]


def test_legibility_check_sharp_blurry_and_pdf_skip(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_clef = _FakeClefClient([0.92, 0.31])
    monkeypatch.setattr(chapters_route, "get_sarvam_client", lambda: fake_clef)
    book_id = _create_book(client)

    res = client.post(
        f"/api/books/{book_id}/chapters/check-legibility",
        files=[
            ("files", ("sharp.jpg", b"fake-jpeg-sharp", "image/jpeg")),
            ("files", ("blurry.png", b"fake-png-blurry", "image/png")),
            ("files", ("chapter.pdf", b"%PDF-1.4", "application/pdf")),
        ],
    )
    assert res.status_code == 200
    body = res.json()
    assert body["book_id"] == book_id
    assert body["all_legible"] is False
    assert len(body["results"]) == 3

    sharp, blurry, pdf = body["results"]
    assert sharp["is_legible"] is True
    assert sharp["warning"] is None
    assert sharp["legible_probability"] == pytest.approx(0.92, abs=1e-3)

    assert blurry["is_legible"] is False
    assert blurry["warning"] is not None
    assert "blurry" in blurry["warning"].lower()

    # PDF skips Clef completely.
    assert pdf["is_legible"] is True
    assert pdf["legible_probability"] == 1.0
    assert len(fake_clef.calls) == 2


def test_legibility_check_errors(client: TestClient) -> None:
    assert (
        client.post(
            "/api/books/9999/chapters/check-legibility",
            files=[("files", ("page.jpg", b"abc", "image/jpeg"))],
        ).status_code
        == 404
    )

    book_id = _create_book(client)
    bad = client.post(
        f"/api/books/{book_id}/chapters/check-legibility",
        files=[("files", ("notes.txt", b"hello", "text/plain"))],
    )
    assert bad.status_code == 400
