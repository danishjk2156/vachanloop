"""Centralized async wrapper around AsyncSarvamAI and Sarvam /v2 endpoints.

WHY: Funneling every Sarvam API call through one module guarantees consistent
HTTP 429 Retry-After backoff, structured telemetry in `api_usage_log`, and a
single place to enforce API key hygiene.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import time
import zipfile
from typing import Any, AsyncIterator, Awaitable, Callable, TypeVar

import httpx

from backend.config import get_settings
from backend.db.database import get_connection

logger = logging.getLogger(__name__)

T = TypeVar("T")

SARVAM_API_BASE = "https://api.sarvam.ai"
TERMINAL_DOC_AI_STATES = {"completed", "partially_completed", "failed", "rejected"}


class SarvamCreditsExhaustedError(RuntimeError):
    """Raised when Sarvam returns HTTP 402 (credits exhausted)."""


def _extract_status_code(exc: Exception) -> int | None:
    """Best-effort extraction of an HTTP status code from SDK or httpx errors."""
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status
    response = getattr(exc, "response", None)
    if response is not None:
        resp_status = getattr(response, "status_code", None)
        if isinstance(resp_status, int):
            return resp_status
    return None


def _extract_retry_after(exc: Exception) -> float | None:
    """Parse numeric HTTP Retry-After header (seconds) if present."""
    response = getattr(exc, "response", None)
    if response is None:
        return None
    headers = getattr(response, "headers", None)
    if not headers:
        return None
    raw = headers.get("Retry-After") or headers.get("retry-after")
    if raw is None:
        return None
    try:
        seconds = float(raw)
        return max(seconds, 0.0)
    except ValueError:
        return None


def _strip_code_fences(text: str) -> str:
    """Strip optional ```json ... ``` markdown fences around LLM JSON replies."""
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return stripped


class SarvamClientWrapper:
    """Centralized Sarvam AI client with retry/backoff and SQLite usage logging."""

    def __init__(
        self,
        api_key: str | None = None,
        db_path: str | None = None,
        max_retries: int | None = None,
        base_backoff_seconds: float | None = None,
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.sarvam_api_key
        self._db_path = db_path if db_path is not None else settings.database_path
        self._max_retries = max_retries if max_retries is not None else settings.max_retries
        self._base_backoff = (
            base_backoff_seconds
            if base_backoff_seconds is not None
            else settings.base_backoff_seconds
        )
        # WHY: Injectable sleep_fn lets tests verify Retry-After delays instantly.
        self._sleep = sleep_fn
        self._client: Any | None = None

    def _require_api_key(self) -> str:
        if not self._api_key:
            raise RuntimeError(
                "SARVAM_API_KEY is not set. Add it to .env before calling Sarvam APIs."
            )
        return self._api_key

    @property
    def client(self) -> Any:
        """Lazily construct AsyncSarvamAI so imports work even before keys are set."""
        if self._client is None:
            from sarvamai import AsyncSarvamAI

            self._client = AsyncSarvamAI(api_subscription_key=self._require_api_key())
        return self._client

    async def _log_usage(
        self,
        *,
        service: str,
        model: str | None,
        status_code: int | None,
        latency_ms: float,
        attempt: int,
        input_units: int | None = None,
        output_units: int | None = None,
        error_message: str | None = None,
    ) -> None:
        """Write one structured API call record into `api_usage_log`."""
        try:
            conn = await get_connection(self._db_path)
            try:
                await conn.execute(
                    """
                    INSERT INTO api_usage_log
                        (service, model, status_code, latency_ms, input_units, output_units, attempt, error_message)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        service,
                        model,
                        status_code,
                        round(latency_ms, 2),
                        input_units,
                        output_units,
                        attempt,
                        error_message,
                    ),
                )
                await conn.commit()
            finally:
                await conn.close()
        except Exception as log_exc:
            # WHY: Telemetry failures should never break the user-facing reading flow.
            logger.warning("Failed to record api_usage_log entry: %s", type(log_exc).__name__)

    async def execute_with_retry(
        self,
        *,
        service: str,
        operation: Callable[[], Awaitable[T]],
        model: str | None = None,
        input_units: int | None = None,
        output_units: int | None = None,
    ) -> T:
        """Execute an async Sarvam SDK call with HTTP 429 Retry-After backoff."""
        attempt = 0
        while True:
            attempt += 1
            start = time.perf_counter()
            try:
                result = await operation()
                latency_ms = (time.perf_counter() - start) * 1000.0
                await self._log_usage(
                    service=service,
                    model=model,
                    status_code=200,
                    latency_ms=latency_ms,
                    attempt=attempt,
                    input_units=input_units,
                    output_units=output_units,
                )
                return result
            except Exception as exc:
                latency_ms = (time.perf_counter() - start) * 1000.0
                status_code = _extract_status_code(exc)
                await self._log_usage(
                    service=service,
                    model=model,
                    status_code=status_code,
                    latency_ms=latency_ms,
                    attempt=attempt,
                    input_units=input_units,
                    output_units=output_units,
                    error_message=type(exc).__name__,
                )

                if status_code == 402:
                    raise SarvamCreditsExhaustedError(
                        "Sarvam API credits exhausted — please check your Sarvam dashboard."
                    ) from exc

                # WHY: Retry rate limits (429), transient server errors (5xx), and network blips.
                is_transient_network = isinstance(exc, (httpx.ConnectError, httpx.ReadTimeout, httpx.TimeoutException))
                is_retryable_status = status_code == 429 or (status_code is not None and 500 <= status_code < 600)
                should_retry = (is_retryable_status or is_transient_network) and attempt <= self._max_retries
                if not should_retry:
                    raise

                retry_after = _extract_retry_after(exc) if status_code == 429 else None
                # WHY: Honor server-requested Retry-After on 429; otherwise fall back
                # to exponential backoff (base * 2^(attempt-1)).
                delay = (
                    retry_after
                    if retry_after is not None
                    else self._base_backoff * (2 ** (attempt - 1))
                )
                logger.info(
                    "Sarvam transient failure (%s) on service=%s attempt=%d; sleeping %.2fs before retry.",
                    status_code or type(exc).__name__,
                    service,
                    attempt,
                    delay,
                )
                await self._sleep(delay)

    # -----------------------------------------------------------------------
    # Feature 2: Document AI Parse, 105B Keyterms, and EmbeddingGemma 2
    # -----------------------------------------------------------------------

    async def parse_document_to_markdown(
        self,
        *,
        files: list[tuple[str, bytes, str]],
        language: str,
        poll_interval_seconds: float = 2.0,
        max_poll_attempts: int = 45,
    ) -> tuple[str, int]:
        """Submit files to Document AI Parse, poll to completion, and extract Markdown.

        Guardrails verified via sarvam-docs:
        - `file` MUST be passed as a list of (filename, bytes, content_type) tuples.
        - `output_format` MUST be `"md"` (not `"markdown"`).
        - Parameter name is `language` (not `language_code`).
        """
        job = await self.execute_with_retry(
            service="doc_ai.parse",
            model="sarvam-doc-ai",
            input_units=len(files),
            operation=lambda: self.client.doc_ai.parse(
                file=files,
                language=language,
                output_format="md",
            ),
        )

        job_id = job.job_id
        status_value = str(getattr(job, "status", "pending")).lower()

        polls = 0
        while status_value not in TERMINAL_DOC_AI_STATES:
            polls += 1
            if polls > max_poll_attempts:
                raise TimeoutError(f"Document AI job {job_id} timed out.")
            await self._sleep(poll_interval_seconds)
            status_resp = await self.execute_with_retry(
                service="doc_ai.get_status",
                model="sarvam-doc-ai",
                operation=lambda: self.client.doc_ai.get_status(job_id),
            )
            status_value = str(getattr(status_resp, "status", "")).lower()

        if status_value in {"failed", "rejected"}:
            raise RuntimeError(f"Document AI job {job_id} ended with status '{status_value}'.")

        dl_resp = await self.execute_with_retry(
            service="doc_ai.get_download_url",
            model="sarvam-doc-ai",
            operation=lambda: self.client.doc_ai.get_download_url(job_id),
        )
        download_url = getattr(dl_resp, "download_url", None) or getattr(dl_resp, "url", None)
        if not download_url:
            raise RuntimeError(f"Document AI job {job_id} returned no download URL.")

        async with httpx.AsyncClient(timeout=60.0) as http_client:
            zip_res = await http_client.get(download_url)
            zip_res.raise_for_status()
            zip_bytes = zip_res.content

        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
            md_names = sorted(n for n in archive.namelist() if n.endswith(".md"))
            if not md_names:
                raise RuntimeError(f"No Markdown file found in Document AI ZIP for job {job_id}.")
            markdown = "\n\n".join(archive.read(n).decode("utf-8", errors="replace") for n in md_names)

            # Best-effort page count from per-page metadata files or manifest.
            page_meta = [n for n in archive.namelist() if n.endswith(".json") and "page_" in n]
            page_count = len(page_meta) if page_meta else max(1, len(files))

        return markdown.strip(), page_count

    async def extract_keyterms_and_idioms(
        self,
        *,
        markdown_text: str,
        language: str,
    ) -> tuple[list[str], list[str]]:
        """Extract up to 25 keyterms and 3–5 tricky idioms using sarvam-105b.

        Guardrail verified via sarvam-docs:
        - Pass `reasoning_effort="none"` on /v2 so thinking mode stays off and
          does not consume `max_tokens` or add seconds of latency.
        """
        api_key = self._require_api_key()
        sample = markdown_text[:8000]
        prompt = (
            f"Analyze this book chapter excerpt (reader preferred language: {language}).\n"
            "Return ONLY valid JSON with two keys:\n"
            '  "keyterms": up to 25 short important names, terms, or jargon (each <= 64 chars),\n'
            '  "idioms": 3 to 5 tricky idioms or phrases worth explaining simply.\n\n'
            f"Excerpt:\n{sample}"
        )

        async def _call_chat() -> dict[str, Any]:
            async with httpx.AsyncClient(timeout=45.0) as http_client:
                resp = await http_client.post(
                    f"{SARVAM_API_BASE}/v2/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "api-subscription-key": api_key,
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": "sarvam-105b",
                        "reasoning_effort": "none",
                        "max_tokens": 600,
                        "temperature": 0.2,
                        "messages": [
                            {
                                "role": "system",
                                "content": "You output strict JSON only with keys 'keyterms' and 'idioms'.",
                            },
                            {"role": "user", "content": prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                return resp.json()

        data = await self.execute_with_retry(
            service="chat.keyterms",
            model="sarvam-105b",
            input_units=len(sample),
            operation=_call_chat,
        )

        content = (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content")
            or "{}"
        )
        cleaned = _strip_code_fences(content)
        # WHY: Extract outermost JSON object in case the model wraps JSON in brief prose.
        start_idx = cleaned.find("{")
        end_idx = cleaned.rfind("}")
        if start_idx != -1 and end_idx > start_idx:
            cleaned = cleaned[start_idx : end_idx + 1]
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            logger.warning("sarvam-105b returned non-JSON keyterms payload: %r", cleaned[:200])
            return [], []

        keyterms = [
            str(t).strip()[:64]
            for t in parsed.get("keyterms", [])
            if str(t).strip()
        ][:25]
        idioms = [
            str(i).strip()
            for i in parsed.get("idioms", [])
            if str(i).strip()
        ][:5]
        return keyterms, idioms

    async def embed_texts(
        self,
        *,
        texts: list[str],
        is_query: bool = False,
    ) -> list[list[float]]:
        """Generate 768-dim unit vectors via EmbeddingGemma 2 (`POST /v2/embeddings`).

        Guardrails verified via sarvam-docs:
        - The API does NOT prepend task prefixes automatically.
          - Documents: `"title: none | text: " + text`
          - Queries:   `"task: search result | query: " + text`
        - Do NOT pass `dimensions` (returns HTTP 400).
        """
        if not texts:
            return []

        api_key = self._require_api_key()
        prefix = (
            "task: search result | query: "
            if is_query
            else "title: none | text: "
        )
        # WHY: Keep each string safely below embeddinggemma-2's 8,192-token window
        # even for dense Indic scripts or HTML tables.
        prefixed_inputs = [f"{prefix}{t[:6000]}" for t in texts]

        async def _call_embeddings() -> dict[str, Any]:
            async with httpx.AsyncClient(timeout=45.0) as http_client:
                resp = await http_client.post(
                    f"{SARVAM_API_BASE}/v2/embeddings",
                    headers={
                        "api-subscription-key": api_key,
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": "embeddinggemma-2",
                        "input": prefixed_inputs,
                    },
                )
                if resp.status_code >= 400:
                    detail = resp.text[:400]
                    logger.warning(
                        "Embeddings API returned %s: %s", resp.status_code, detail
                    )
                    raise RuntimeError(
                        f"Embeddings API returned {resp.status_code}: {detail}"
                    )
                return resp.json()

        data = await self.execute_with_retry(
            service="embeddings.embed",
            model="embeddinggemma-2",
            input_units=len(prefixed_inputs),
            operation=_call_embeddings,
        )

        items = sorted(data.get("data", []), key=lambda x: x.get("index", 0))
        return [item["embedding"] for item in items]

    # -----------------------------------------------------------------------
    # Feature 3: Saaras v4 Speech-to-Text (REST & >28s streaming route)
    # -----------------------------------------------------------------------

    async def transcribe_audio_rest(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        keyterms: list[str] | None = None,
    ) -> str:
        """Transcribe short audio (<= 28s) via Saaras v4 REST in codemix mode.

        Guardrails verified via sarvam-docs:
        - Use `model="saaras:v4"` and `mode="codemix"`.
        - Send `keyterms` as a JSON-encoded array string in multipart form data.
        """
        api_key = self._require_api_key()
        form_data: dict[str, str] = {
            "model": "saaras:v4",
            "mode": "codemix",
        }
        if keyterms:
            form_data["keyterms"] = json.dumps(keyterms, ensure_ascii=False)

        async def _call_stt() -> dict[str, Any]:
            async with httpx.AsyncClient(timeout=60.0) as http_client:
                resp = await http_client.post(
                    f"{SARVAM_API_BASE}/speech-to-text",
                    headers={"api-subscription-key": api_key},
                    data=form_data,
                    files={"file": (filename, file_bytes, content_type)},
                )
                resp.raise_for_status()
                return resp.json()

        data = await self.execute_with_retry(
            service="stt.saaras",
            model="saaras:v4",
            input_units=len(file_bytes),
            operation=_call_stt,
        )
        return str(data.get("transcript", "")).strip()

    async def transcribe_audio_stream(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        keyterms: list[str] | None = None,
    ) -> str:
        """Placeholder/realtime wrapper for audio > 28s (WebSocket streaming route).

        WHY: Sarvam REST STT enforces ~30s max duration; longer 60s spoken recalls
        route to the streaming WebSocket endpoint (`/speech-to-text-realtime/ws`).
        Until the full bidirectional WS transport is wired for browser chunks, this
        wrapper logs telemetry under `stt.saaras_stream` and raises a clear error
        if invoked against a live API key.
        """
        async def _not_implemented_ws() -> str:
            raise RuntimeError(
                "Saaras v4 WebSocket streaming (>28s audio) is not yet wired to a live socket; "
                "chunk audio into <=28s segments for REST or connect /speech-to-text-realtime/ws."
            )

        return await self.execute_with_retry(
            service="stt.saaras_stream",
            model="saaras:v4",
            input_units=len(file_bytes),
            operation=_not_implemented_ws,
        )

    # -----------------------------------------------------------------------
    # Feature 4: Sarvam Prism Decisions API (`POST /v2/systemone`)
    # -----------------------------------------------------------------------

    async def evaluate_mastery_prism(
        self,
        *,
        state: dict[str, Any],
        questions: dict[str, Any],
    ) -> dict[str, Any]:
        """Evaluate typed comprehension questions via Sarvam Prism (`POST /v2/systemone`).

        CRITICAL GUARDRAIL verified via sarvam-docs:
        - NEVER include `temperature`, `max_tokens`, or `stream` in the payload.
        """
        api_key = self._require_api_key()
        payload = {
            "model": "sarvam-prism",
            "state": state,
            "questions": questions,
        }

        async def _call_prism() -> dict[str, Any]:
            async with httpx.AsyncClient(timeout=45.0) as http_client:
                resp = await http_client.post(
                    f"{SARVAM_API_BASE}/v2/systemone",
                    headers={
                        "api-subscription-key": api_key,
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                resp.raise_for_status()
                return resp.json()

        return await self.execute_with_retry(
            service="decisions.prism",
            model="sarvam-prism",
            input_units=len(json.dumps(state, ensure_ascii=False)),
            operation=_call_prism,
        )

    # -----------------------------------------------------------------------
    # Feature 9: Clef Blurry-Photo Legibility Pre-Check (`POST /v2/systemone`)
    # -----------------------------------------------------------------------

    async def check_image_legibility_clef(
        self,
        *,
        image_bytes: bytes,
        content_type: str,
    ) -> float:
        """Check whether a book page photo is legible using Sarvam Clef.

        CRITICAL GUARDRAILS verified via sarvam-docs:
        - Served ONLY on `POST /v2/systemone`.
        - Pass image as base64 data URI in `"images": [data_uri]`.
        - NEVER pass `temperature`, `max_tokens`, or `stream`.
        """
        api_key = self._require_api_key()
        b64 = base64.b64encode(image_bytes).decode("ascii")
        data_uri = f"data:{content_type};base64,{b64}"
        payload = {
            "model": "clef",
            "images": [data_uri],
            "questions": {
                "legible": {
                    "type": "noul",
                    "instructions": (
                        "Is the printed text on this book page sharp, well-lit, "
                        "and clearly legible for OCR?"
                    ),
                }
            },
        }

        async def _call_clef() -> dict[str, Any]:
            async with httpx.AsyncClient(timeout=45.0) as http_client:
                resp = await http_client.post(
                    f"{SARVAM_API_BASE}/v2/systemone",
                    headers={
                        "api-subscription-key": api_key,
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                resp.raise_for_status()
                return resp.json()

        data = await self.execute_with_retry(
            service="decisions.clef",
            model="clef",
            input_units=len(image_bytes),
            operation=_call_clef,
        )
        answers = data.get("answers", {})
        legible_answer = answers.get("legible", {}) if isinstance(answers, dict) else {}
        probs = legible_answer.get("probabilities", {}) if isinstance(legible_answer, dict) else {}
        if isinstance(probs, dict):
            lowered = {str(k).lower(): float(v) for k, v in probs.items()}
            if "true" in lowered:
                return max(0.0, min(1.0, lowered["true"]))
            if "yes" in lowered:
                return max(0.0, min(1.0, lowered["yes"]))
        return 0.0

    # -----------------------------------------------------------------------
    # Features 5, 6, 7: Chat (105B), Mayura Translate & Bulbul Streaming TTS
    # -----------------------------------------------------------------------

    async def generate_chat_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 250,
        temperature: float = 0.4,
        service: str = "chat.coach",
    ) -> str:
        """Generate concise text via sarvam-105b with reasoning disabled for low latency.

        Guardrail verified via sarvam-docs:
        - Pass `reasoning_effort="none"` so thinking tokens never eat `max_tokens`.
        """
        api_key = self._require_api_key()

        async def _call_chat() -> dict[str, Any]:
            async with httpx.AsyncClient(timeout=45.0) as http_client:
                resp = await http_client.post(
                    f"{SARVAM_API_BASE}/v2/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "api-subscription-key": api_key,
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": "sarvam-105b",
                        "reasoning_effort": "none",
                        "max_tokens": max_tokens,
                        "temperature": temperature,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                return resp.json()

        data = await self.execute_with_retry(
            service=service,
            model="sarvam-105b",
            input_units=len(system_prompt) + len(user_prompt),
            operation=_call_chat,
        )
        content = (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
        )
        return str(content).strip()

    async def translate_text_mayura(
        self,
        *,
        text: str,
        target_language_code: str,
        source_language_code: str = "en-IN",
        mode: str = "code-mixed",
    ) -> str:
        """Translate a short phrase (<= 1000 chars) via Mayura v1 (`POST /translate`).

        Guardrail verified via sarvam-docs:
        - `mayura:v1` enforces a hard 1000-character limit on `input`.
        """
        if len(text) > 1000:
            raise ValueError(
                f"Mayura v1 input exceeds 1000 chars (got {len(text)})."
            )

        api_key = self._require_api_key()
        payload = {
            "model": "mayura:v1",
            "input": text,
            "source_language_code": source_language_code,
            "target_language_code": target_language_code,
            "mode": mode,
        }

        async def _call_translate() -> dict[str, Any]:
            async with httpx.AsyncClient(timeout=30.0) as http_client:
                resp = await http_client.post(
                    f"{SARVAM_API_BASE}/translate",
                    headers={
                        "api-subscription-key": api_key,
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                resp.raise_for_status()
                return resp.json()

        data = await self.execute_with_retry(
            service="translate.mayura",
            model="mayura:v1",
            input_units=len(text),
            operation=_call_translate,
        )
        return str(data.get("translated_text", "")).strip()

    async def stream_tts_mp3(
        self,
        *,
        text: str,
        target_language_code: str,
        pace: float = 0.9,
        speech_sample_rate: int = 24000,
    ) -> AsyncIterator[bytes]:
        """Stream raw MP3 audio bytes from Bulbul v4 Flash (`POST /text-to-speech/stream`).

        Guardrails verified via sarvam-docs:
        - Streaming endpoint accepts `language_code` (not `target_language_code`).
        - Streaming only accepts sample rates in {8000, 16000, 22050, 24000} Hz.
        - Max text length is 3,500 characters.
        """
        if len(text) > 3500:
            raise ValueError(
                f"Bulbul streaming TTS text exceeds 3500 chars (got {len(text)})."
            )

        allowed_rates = {8000, 16000, 22050, 24000}
        safe_rate = speech_sample_rate if speech_sample_rate in allowed_rates else 24000
        safe_pace = min(max(float(pace), 0.5), 2.0)

        api_key = self._require_api_key()
        payload = {
            "model": "bulbul:v4-flash",
            "text": text,
            "language_code": target_language_code,
            "output_audio_codec": "mp3",
            "speech_sample_rate": safe_rate,
            "pace": safe_pace,
        }

        start = time.perf_counter()
        status_code: int | None = None
        error_message: str | None = None
        bytes_sent = 0
        try:
            async with httpx.AsyncClient(timeout=60.0) as http_client:
                async with http_client.stream(
                    "POST",
                    f"{SARVAM_API_BASE}/text-to-speech/stream",
                    headers={
                        "api-subscription-key": api_key,
                        "Content-Type": "application/json",
                    },
                    json=payload,
                ) as resp:
                    status_code = resp.status_code
                    resp.raise_for_status()
                    async for chunk in resp.aiter_bytes():
                        if chunk:
                            bytes_sent += len(chunk)
                            yield chunk
        except Exception as exc:
            status_code = status_code or _extract_status_code(exc)
            error_message = type(exc).__name__
            raise
        finally:
            latency_ms = (time.perf_counter() - start) * 1000.0
            await self._log_usage(
                service="tts.bulbul_stream",
                model="bulbul:v4-flash",
                status_code=status_code,
                latency_ms=latency_ms,
                attempt=1,
                input_units=len(text),
                output_units=bytes_sent,
                error_message=error_message,
            )
