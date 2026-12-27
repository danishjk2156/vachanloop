"""Automated tests for Features 5, 6 & 7: Coach, Glossary Micro-Bridges, Recap, and TTS Stream."""

from pathlib import Path
from typing import AsyncIterator

from fastapi.testclient import TestClient
import pytest

from backend.config import get_settings
from backend.main import create_app
from backend.routes import chapters as chapters_route
from backend.routes import companion as companion_route
from backend.routes import recall as recall_route
from backend.services.chunker import EMBEDDING_DIM
from backend.services.glossary import MAX_MAYURA_CHARS


class _FakeIngestionClient:
    async def parse_document_to_markdown(self, *, files, language):
        return (
            "# Chapter 1: Atomic Habits\n\n"
            + ("Small daily habits compound over time into remarkable results. " * 20),
            len(files),
        )

    async def extract_keyterms_and_idioms(self, *, markdown_text, language):
        return (
            ["compound interest", "systems", "goals"],
            ["double-edged sword", "tipping point", "latent potential"],
        )

    async def embed_texts(self, *, texts, is_query=False):
        return [[1.0 if i == 0 else 0.0 for i in range(EMBEDDING_DIM)] for _ in texts]


class _FakePrismClient:
    async def embed_texts(self, *, texts, is_query=False):
        return [[1.0 if i == 0 else 0.0 for i in range(EMBEDDING_DIM)] for _ in texts]

    async def evaluate_mastery_prism(self, *, state, questions):
        return {
            "answers": {
                "comprehension_depth": {
                    "type": "score",
                    "probabilities": {"solid": 0.8, "partial": 0.2},
                    "value": "solid",
                },
                "factual_misconception": {
                    "type": "noul",
                    "probabilities": {"no": 0.25, "yes": 0.75},
                    "value": "yes",
                },
                "missed_key_causal_link": {
                    "type": "noul",
                    "probabilities": {"no": 0.4, "yes": 0.6},
                    "value": "yes",
                },
                "next_action": {
                    "type": "choice",
                    "probabilities": {
                        "advance_chapter": 0.05,
                        "socratic_nudge": 0.85,
                        "bilingual_analogy": 0.05,
                        "revisit_page": 0.05,
                    },
                    "value": "socratic_nudge",
                },
            }
        }


class _FakeCompanionClient:
    def __init__(self) -> None:
        self.chat_calls: list[dict] = []
        self.translate_calls: list[dict] = []
        self.tts_calls: list[dict] = []

    async def generate_chat_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 250,
        temperature: float = 0.4,
        service: str = "chat.coach",
    ) -> str:
        self.chat_calls.append(
            {
                "service": service,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
            }
        )
        if service == "chat.recap":
            return "पिछले अध्याय में आपने सीखा कि छोटी आदतें बड़ा बदलाव लाती हैं।"
        return "बहुत अच्छा प्रयास! क्या आप बता सकते हैं कि goals और systems में क्या अंतर है?"

    async def translate_text_mayura(
        self,
        *,
        text: str,
        target_language_code: str,
        source_language_code: str = "en-IN",
        mode: str = "code-mixed",
    ) -> str:
        assert len(text) <= MAX_MAYURA_CHARS
        self.translate_calls.append(
            {"text": text, "target": target_language_code, "mode": mode}
        )
        return f"[{mode}:{target_language_code}] {text} ka simple matlab"

    async def stream_tts_mp3(
        self,
        *,
        text: str,
        target_language_code: str,
        pace: float = 0.9,
        speech_sample_rate: int = 24000,
    ) -> AsyncIterator[bytes]:
        self.tts_calls.append(
            {
                "text": text,
                "target_language_code": target_language_code,
                "pace": pace,
                "speech_sample_rate": speech_sample_rate,
            }
        )
        yield b"ID3-mock-mp3-chunk-1"
        yield b"-chunk-2"


@pytest.fixture
def fake_companion():
    return _FakeCompanionClient()


@pytest.fixture
def client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_companion: _FakeCompanionClient,
):
    db_file = str(tmp_path / "test_companion.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    monkeypatch.setattr(chapters_route, "get_sarvam_client", lambda: _FakeIngestionClient())
    monkeypatch.setattr(recall_route, "get_sarvam_client", lambda: _FakePrismClient())
    monkeypatch.setattr(companion_route, "get_sarvam_client", lambda: fake_companion)
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


def _seed_book_chapter_session(client: TestClient) -> tuple[int, int]:
    book = client.post(
        "/api/books",
        json={"title": "Atomic Habits", "author": "James Clear", "preferred_language": "hi-IN"},
    ).json()
    chapter = client.post(
        f"/api/books/{book['id']}/chapters/upload",
        data={"chapter_label": "Chapter 1"},
        files=[("files", ("ch1.pdf", b"%PDF-1.4 companion test", "application/pdf"))],
    ).json()
    client.post(
        f"/api/books/{book['id']}/chapters/{chapter['id']}/evaluate",
        json={"transcript": "Small habits help.", "matched_keyterms": ["systems"]},
    )
    return book["id"], chapter["id"]


def test_feature5_coach_nudge_and_tts_stream(
    client: TestClient,
    fake_companion: _FakeCompanionClient,
) -> None:
    book_id, chapter_id = _seed_book_chapter_session(client)

    coach_res = client.post(
        f"/api/books/{book_id}/chapters/{chapter_id}/coach",
        json={
            "routed_action": "socratic_nudge",
            "transcript": "Roz 1% better hona.",
            "excerpt": "Systems drive results.",
            "factual_misconception": True,
            "missed_causal_link": True,
        },
    )
    assert coach_res.status_code == 200
    body = coach_res.json()
    assert body["language"] == "hi-IN"
    assert body["sample_rate"] == 24000
    assert body["nudge_text"]
    assert fake_companion.chat_calls[0]["service"] == "chat.coach"

    tts_res = client.post(
        "/api/tts/stream",
        json={
            "text": body["nudge_text"],
            "language": "hi-IN",
            "pace": 0.9,
            "speech_sample_rate": 24000,
        },
    )
    assert tts_res.status_code == 200
    assert tts_res.headers["content-type"].startswith("audio/mpeg")
    assert tts_res.content == b"ID3-mock-mp3-chunk-1-chunk-2"
    assert fake_companion.tts_calls[0]["speech_sample_rate"] == 24000

    # Sample rate > 24000 Hz must be rejected by Pydantic guardrail.
    bad_rate = client.post(
        "/api/tts/stream",
        json={"text": "hello", "language": "hi-IN", "speech_sample_rate": 48000},
    )
    assert bad_rate.status_code == 422


def test_feature6_glossary_caches_per_mode_and_saves_credits(
    client: TestClient,
    fake_companion: _FakeCompanionClient,
) -> None:
    book_id, chapter_id = _seed_book_chapter_session(client)

    first = client.post(
        f"/api/books/{book_id}/chapters/{chapter_id}/glossary",
        json={"mode": "code-mixed"},
    )
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["cache_hit"] is False
    assert len(first_body["entries"]) == 3
    assert len(fake_companion.translate_calls) == 3

    # Repeat call must hit SQLite glossary_cache (₹0 — zero new translate calls).
    second = client.post(
        f"/api/books/{book_id}/chapters/{chapter_id}/glossary",
        json={"mode": "code-mixed"},
    )
    assert second.status_code == 200
    assert second.json()["cache_hit"] is True
    assert len(fake_companion.translate_calls) == 3

    # Different mode creates its own cached entries.
    colloquial = client.post(
        f"/api/books/{book_id}/chapters/{chapter_id}/glossary",
        json={"mode": "modern-colloquial"},
    )
    assert colloquial.status_code == 200
    assert colloquial.json()["cache_hit"] is False
    assert len(fake_companion.translate_calls) == 6


def test_feature7_recap_skips_llm_when_empty_and_runs_with_history(
    client: TestClient,
    fake_companion: _FakeCompanionClient,
) -> None:
    # Empty book: no wasted LLM call.
    empty_book = client.post(
        "/api/books",
        json={"title": "Empty Book", "author": "Author", "preferred_language": "ta-IN"},
    ).json()
    empty_recap = client.post(f"/api/books/{empty_book['id']}/recap")
    assert empty_recap.status_code == 200
    assert empty_recap.json()["has_content"] is False
    assert len(fake_companion.chat_calls) == 0

    # Book with chapter + session: generates native-script recap.
    book_id, _ = _seed_book_chapter_session(client)
    recap = client.post(f"/api/books/{book_id}/recap")
    assert recap.status_code == 200
    recap_body = recap.json()
    assert recap_body["has_content"] is True
    assert recap_body["language"] == "hi-IN"
    assert recap_body["sample_rate"] == 24000
    assert recap_body["script_text"]
    assert fake_companion.chat_calls[0]["service"] == "chat.recap"


def test_companion_routes_404_for_missing_book_or_chapter(client: TestClient) -> None:
    assert client.post("/api/books/9999/recap").status_code == 404
    assert (
        client.post(
            "/api/books/9999/chapters/9999/coach",
            json={"routed_action": "socratic_nudge"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/books/9999/chapters/9999/glossary",
            json={"mode": "code-mixed"},
        ).status_code
        == 404
    )
