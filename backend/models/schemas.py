"""Pydantic v2 request and response models for VachanLoop API."""

from typing import Literal

from pydantic import BaseModel, Field

# WHY: Lock to the exact 11 BCP-47 codes supported by Sarvam Bulbul TTS so
# invalid codes fail fast with HTTP 422 before hitting SQLite or the TTS API.
SupportedLanguage = Literal[
    "hi-IN",
    "ta-IN",
    "te-IN",
    "bn-IN",
    "mr-IN",
    "kn-IN",
    "ml-IN",
    "gu-IN",
    "pa-IN",
    "od-IN",
    "en-IN",
]


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "vachanloop-api"


class BookCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    author: str = Field(default="", max_length=150)
    preferred_language: SupportedLanguage


class BookResponse(BaseModel):
    id: int
    title: str
    author: str
    preferred_language: SupportedLanguage
    rolling_summary: str
    mastery_pct: float
    created_at: str


class ChapterResponse(BaseModel):
    id: int
    book_id: int
    title: str
    chapter_index: int
    source_sha256: str
    status: str
    page_count: int
    chunk_count: int
    keyterms: list[str] = Field(default_factory=list)
    idioms: list[str] = Field(default_factory=list)
    created_at: str


class ChapterUploadResponse(ChapterResponse):
    cache_hit: bool = False


class ModelTelemetryItem(BaseModel):
    model: str
    calls: int
    errors: int
    avg_latency_ms: float
    p95_latency_ms: float


class CacheStatsResponse(BaseModel):
    books_count: int = 0
    chapters_cached: int = 0
    chunks_embedded: int = 0
    glossary_entries_cached: int = 0
    sessions_saved: int = 0


class RecentApiCall(BaseModel):
    id: int
    service: str
    model: str | None = None
    status_code: int | None = None
    latency_ms: float
    error_message: str | None = None
    created_at: str


class TelemetrySummaryResponse(BaseModel):
    total_calls: int = 0
    total_errors: int = 0
    avg_latency_ms: float = 0.0
    by_service: dict[str, int] = Field(default_factory=dict)
    p95_latency_ms: float = 0.0
    by_model: list[ModelTelemetryItem] = Field(default_factory=list)
    cache_stats: CacheStatsResponse = Field(default_factory=CacheStatsResponse)
    recent_calls: list[RecentApiCall] = Field(default_factory=list)


class LegibilityCheckItem(BaseModel):
    filename: str
    is_legible: bool
    legible_probability: float
    warning: str | None = None


class LegibilityCheckResponse(BaseModel):
    book_id: int
    all_legible: bool
    results: list[LegibilityCheckItem] = Field(default_factory=list)


class RecallTranscribeResponse(BaseModel):
    chapter_id: int
    transcript: str
    duration_seconds: float | None = None
    route_used: Literal["rest", "stream"]
    matched_keyterms: list[str] = Field(default_factory=list)
    all_keyterms_sent: list[str] = Field(default_factory=list)


class MasteryEvaluateRequest(BaseModel):
    transcript: str = Field(..., min_length=1)
    matched_keyterms: list[str] = Field(default_factory=list)


class RetrievedChunkRef(BaseModel):
    chunk_id: int
    chunk_index: int
    score: float
    excerpt: str


class ProbabilityQuestionResult(BaseModel):
    type: str
    top_option: str
    top_probability: float
    probabilities: dict[str, float] = Field(default_factory=dict)


class MasteryEvaluateResponse(BaseModel):
    session_id: int
    book_id: int
    chapter_id: int
    comprehension_depth: ProbabilityQuestionResult
    factual_misconception: ProbabilityQuestionResult
    missed_key_causal_link: ProbabilityQuestionResult
    next_action: ProbabilityQuestionResult
    routed_action: str
    top_probability: float
    confidence_badge: str
    retrieved_chunks: list[RetrievedChunkRef] = Field(default_factory=list)
    updated_rolling_summary: str
    updated_mastery_pct: float


class ReadingSessionResponse(BaseModel):
    id: int
    book_id: int
    chapter_id: int | None = None
    transcript: str
    matched_keyterms: list[str] = Field(default_factory=list)
    routed_action: str
    top_probability: float | None = None
    comprehension_score: float | None = None
    factual_misconception_prob: float | None = None
    missed_causal_link_prob: float | None = None
    created_at: str


# ---------------------------------------------------------------------------
# Features 5, 6, 7: Voice Coach, Micro-Bridges, Re-Entry Recap & Streaming TTS
# ---------------------------------------------------------------------------

class CoachRequest(BaseModel):
    routed_action: str
    transcript: str = ""
    excerpt: str = ""
    factual_misconception: bool = False
    missed_causal_link: bool = False


class CoachResponse(BaseModel):
    book_id: int
    chapter_id: int
    language: str
    routed_action: str
    nudge_text: str
    sample_rate: int = 24000


class TTSStreamRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=3500)
    language: SupportedLanguage = "en-IN"
    pace: float = Field(default=0.9, ge=0.5, le=2.0)
    speech_sample_rate: int = Field(default=24000, le=24000)


class GlossaryEntry(BaseModel):
    phrase: str
    translation: str
    mode: str


class GlossaryRequest(BaseModel):
    mode: Literal["code-mixed", "modern-colloquial"] = "code-mixed"


class GlossaryResponse(BaseModel):
    chapter_id: int
    target_language: str
    mode: str
    cache_hit: bool
    entries: list[GlossaryEntry] = Field(default_factory=list)


class RecapResponse(BaseModel):
    book_id: int
    language: str
    script_text: str
    sample_rate: int = 24000
    has_content: bool = True
    cache_hit: bool = False


class AsyncJobAcceptedResponse(BaseModel):
    job_id: str
    book_id: int
    status: str = "queued"


class IngestionJobResponse(BaseModel):
    id: str
    book_id: int
    chapter_id: int | None = None
    status: str
    error_message: str | None = None
    created_at: str
    updated_at: str
