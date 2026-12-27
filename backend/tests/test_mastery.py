"""Automated tests for Feature 4: Glass-Box Mastery Gate (sarvam-prism + Dual Memory)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.config import get_settings
from backend.main import create_app
from backend.routes import chapters as chapters_route
from backend.routes import recall as recall_route
from backend.services.chunker import EMBEDDING_DIM


class _FakeIngestionClient:
    async def parse_document_to_markdown(self, *, files, language):
        return (
            "# Part One: Fundamentals\n\n"
            + ("Goals are results while systems are processes. " * 35)
            + "\n\n# Part Two: Compounding\n\n"
            + ("Getting 1 percent better every day compounds to 37x in a year. " * 35)
            + "\n\n# Part Three: Identity\n\n"
            + ("Every action is a vote for the type of person you wish to become. " * 35),
            len(files),
        )

    async def extract_keyterms_and_idioms(self, *, markdown_text, language):
        return (["systems", "goals", "identity", "compounding"], ["double-edged sword"])

    async def embed_texts(self, *, texts, is_query=False):
        vectors = []
        for idx, _ in enumerate(texts):
            vec = [0.0] * EMBEDDING_DIM
            vec[idx % EMBEDDING_DIM] = 1.0
            vectors.append(vec)
        return vectors


class _FakePrismClient:
    def __init__(self, top_choice: str = "advance_chapter", top_prob: float = 0.88) -> None:
        self.top_choice = top_choice
        self.top_prob = top_prob
        self.last_state = None
        self.last_questions = None
        self.last_embed_is_query = None

    async def embed_texts(self, *, texts, is_query=False):
        self.last_embed_is_query = is_query
        # Point directly at chunk index 1 (Part Two: Compounding).
        vec = [0.0] * EMBEDDING_DIM
        vec[1] = 1.0
        return [vec for _ in texts]

    async def evaluate_mastery_prism(self, *, state, questions):
        self.last_state = state
        self.last_questions = questions
        rem = round((1.0 - self.top_prob) / 3.0, 4)
        choice_probs = {
            "advance_chapter": rem,
            "socratic_nudge": rem,
            "bilingual_analogy": rem,
            "revisit_page": rem,
        }
        choice_probs[self.top_choice] = self.top_prob
        return {
            "answers": {
                "comprehension_depth": {
                    "type": "score",
                    "probabilities": {
                        "no_understanding": 0.02,
                        "surface": 0.05,
                        "partial": 0.13,
                        "solid": 0.65,
                        "deep_mastery": 0.15,
                    },
                    "value": "solid",
                },
                "factual_misconception": {
                    "type": "noul",
                    "probabilities": {"no": 0.85, "yes": 0.15},
                    "value": "no",
                },
                "missed_key_causal_link": {
                    "type": "noul",
                    "probabilities": {"no": 0.72, "yes": 0.28},
                    "value": "no",
                },
                "next_action": {
                    "type": "choice",
                    "probabilities": choice_probs,
                    "value": self.top_choice,
                },
            }
        }


def _make_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prism_client: _FakePrismClient):
    db_file = str(tmp_path / "test_mastery.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    monkeypatch.setattr(chapters_route, "get_sarvam_client", lambda: _FakeIngestionClient())
    monkeypatch.setattr(recall_route, "get_sarvam_client", lambda: prism_client)
    get_settings.cache_clear()
    return create_app()


def _seed_book_and_chapter(client: TestClient) -> tuple[int, int]:
    book = client.post(
        "/api/books",
        json={"title": "Atomic Habits", "author": "James Clear", "preferred_language": "hi-IN"},
    ).json()
    chapter = client.post(
        f"/api/books/{book['id']}/chapters/upload",
        data={"chapter_label": "Chapter 1"},
        files=[("files", ("ch1.pdf", b"%PDF-1.4 mastery test", "application/pdf"))],
    ).json()
    return book["id"], chapter["id"]


def test_mastery_gate_high_confidence_updates_memory_and_persists_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prism = _FakePrismClient(top_choice="advance_chapter", top_prob=0.88)
    app = _make_client(tmp_path, monkeypatch, prism)

    with TestClient(app) as client:
        book_id, chapter_id = _seed_book_and_chapter(client)

        eval_res = client.post(
            f"/api/books/{book_id}/chapters/{chapter_id}/evaluate",
            json={
                "transcript": "Roz 1 percent improve karne se compounding hoti hai.",
                "matched_keyterms": ["compounding"],
            },
        )
        assert eval_res.status_code == 200
        body = eval_res.json()

        # Verify query embedding prefix mode was requested.
        assert prism.last_embed_is_query is True
        # Verify chunk index 1 (closest vector match) ranked #1.
        assert body["retrieved_chunks"][0]["chunk_index"] == 1
        assert body["routed_action"] == "advance_chapter"
        assert body["confidence_badge"] == "high_confidence"
        assert body["top_probability"] == pytest.approx(0.88, abs=1e-3)
        assert body["updated_mastery_pct"] > 0.0
        assert body["updated_rolling_summary"] != ""

        # Verify dual memory persisted on GET /api/books/{book_id}.
        book_after = client.get(f"/api/books/{book_id}").json()
        assert book_after["mastery_pct"] == body["updated_mastery_pct"]
        assert book_after["rolling_summary"] == body["updated_rolling_summary"]

        # Verify reading_sessions persisted on GET /api/books/{book_id}/sessions.
        sessions = client.get(f"/api/books/{book_id}/sessions").json()
        assert len(sessions) == 1
        assert sessions[0]["id"] == body["session_id"]
        assert sessions[0]["routed_action"] == "advance_chapter"
        assert sessions[0]["matched_keyterms"] == ["compounding"]

    get_settings.cache_clear()


def test_mastery_gate_low_confidence_routes_safely_to_clarifying_nudge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Raw top probability 0.48 < 0.65 threshold must safely route to clarifying_nudge.
    prism = _FakePrismClient(top_choice="revisit_page", top_prob=0.48)
    app = _make_client(tmp_path, monkeypatch, prism)

    with TestClient(app) as client:
        book_id, chapter_id = _seed_book_and_chapter(client)

        eval_res = client.post(
            f"/api/books/{book_id}/chapters/{chapter_id}/evaluate",
            json={
                "transcript": "Mujhe thoda confusion hai is chapter mein.",
                "matched_keyterms": [],
            },
        )
        assert eval_res.status_code == 200
        body = eval_res.json()
        assert body["routed_action"] == "clarifying_nudge"
        assert body["confidence_badge"] == "low_confidence_safe_route"
        assert body["top_probability"] == pytest.approx(0.48, abs=1e-3)

    get_settings.cache_clear()
