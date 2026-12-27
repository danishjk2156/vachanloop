# VachanLoop — Agent Rules & Sarvam API Guardrails

VachanLoop is a bilingual print-to-voice active reading companion built for the Sarvam AI Year-End Hackathon ("Read More Books" track).

## 1. Architecture & Coding Rules
- **Backend (`backend/`)**: Python 3.11+, FastAPI, Pydantic v2, `aiosqlite`, official `sarvamai` SDK.
  - Keep `routes/` thin (HTTP parsing, validation, response shaping only).
  - Put all business logic in `services/` and funnel **every** Sarvam AI API call through `services/sarvam_client.py` (centralized retry + `api_usage_log` tracking).
  - Keep all SQLite schema and queries in `db/`.
  - Never log, print, or return `SARVAM_API_KEY` or raw authorization headers.
  - Add short `# WHY:` comments on non-obvious design decisions.
- **Frontend (`frontend/`)**: Next.js App Router, TypeScript strict mode, Tailwind CSS.
  - Follow the editorial **Paper & Ink** theme (`#FAF7F2` background, `#1C1917` ink, `#C2593F` terracotta accent; `Newsreader` serif, `Inter` sans, `JetBrains Mono` mono).
  - Always talk to the backend through `src/lib/api.ts` using `NEXT_PUBLIC_API_URL`.

## 2. Sarvam AI API Guardrails
Before calling any Sarvam AI endpoint, verify the live contract via the `sarvam-docs` MCP server (`https://docs.sarvam.ai/_mcp/server`). Guard against these known constraints:
- **Document AI**: Use `doc_ai.parse` with `output_format="md"` and pass `file` as a **list**.
- **Saaras (STT)**: Use `saaras:v4` with `codemix` mode and `keyterms`.
- **Prism**: Use `sarvam-prism` **without** `temperature`, `max_tokens`, or `stream` parameters.
- **Chat**: Use `sarvam-105b` with `reasoning_effort="none"` for fast interactive turns.
- **TTS**: Use `bulbul:v4-flash` via HTTP streaming at `<= 24000` Hz with native script text.
- **Embeddings**: Use `embeddinggemma-2` producing 768-dim unit vectors (stored as float32 bytes in `chunks.embedding_blob`).
- **Mayura (Translation)**: Use `mayura:v1` with input length `<= 1000` chars per request.
- **Rate Limits**: Always honor HTTP `429` `Retry-After` headers with exponential backoff fallback inside `backend/services/sarvam_client.py`.

## 3. Senior Software Engineer Mentor Protocol (4-Step Teaching Loop)
For **every** feature/task worked on in this repository, follow these 4 steps:
1. **Concept First (Before Writing Code)**:
   - Explain the core engineering concept in plain, beginner-friendly English (3–5 sentences, using a real-world analogy where helpful).
   - Explain **one** real engineering trade-off being made and when to switch in a larger production app.
2. **Small, Readable Steps**:
   - Build one vertical slice at a time with small functions and `# WHY:` comments on non-obvious lines.
   - Check the `sarvam-docs` MCP server before calling any Sarvam endpoint and flag traps (rate limits, payload caps, silent parameter errors).
3. **Mental-Model Walkthrough (After Writing Code)**:
   - Trace one real request step-by-step: button click -> frontend -> FastAPI route -> service -> Sarvam API -> SQLite -> back to UI.
4. **Check My Understanding (Mandatory Quiz)**:
   - End every completed task with **2 short Code Review Questions**.
   - Wait for the user's answer and give honest, supportive feedback before moving to the next feature.
