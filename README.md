# VachanLoop

> **A bilingual print-to-voice active reading companion** built for the Sarvam AI Year-End Hackathon (*"Read More Books"* track).  
> Stay on paper. Speak what you understood in Hinglish, Tanglish, or any mix of Indian languages. Get calibrated probability feedback and a warm voice coach—never a generic chatbot wall of text.

---

## How VachanLoop Works (Visual Tour for Everyone)

You don't need to be technical to use VachanLoop. Here is what the app looks like and how it helps you actually remember the physical books you read—in **5 simple steps**.

### 1. Welcome Page — Try It Before Signing Up
Open VachanLoop to see the simple 3-step promise: **keep reading real paper**, **speak what you remember out loud**, and **get honest feedback** instead of generic chatbot praise.

![VachanLoop Landing Page](docs/screenshots/01-landing.png)

### 2. Try Real Bilingual Examples (Zero Setup)
Right on the home page, you can preview real output from *1984* by George Orwell—without creating an account.

- **Micro-Bridges** explain only the tricky English phrases in everyday Tamil + English (Tanglish), so you keep reading your actual book instead of translating every page.
![Interactive Preview — Bilingual Micro-Bridges](docs/screenshots/02-demo-preview.png)

- **Mastery Gate** shows simple progress bars for how well you understood the chapter, whether you missed a detail, and what to do next.
![Interactive Preview — Mastery Gate](docs/screenshots/02b-demo-mastery.png)

### 3. Your Bilingual Bookshelf (`/library`)
Sign in to build your personal shelf of physical books. Pick the spoken language you think best in (Tamil + English, Hindi + English, Telugu + English, or 8 other Indian languages). Each book card tracks your **Mastery Progress**, lets you listen to a **45-second "Previously On..." audio recap** when you return days later, or opens your reading workspace.

![VachanLoop Bookshelf](docs/screenshots/03-library.png)

### 4. Book Workspace & 60-Second Voice Recall (`/books/[id]`)
Upload 1–3 photos of tricky book pages (or a chapter PDF), close the book, and **tap the microphone** to explain what you just read in your own words—English, your mother tongue, or a natural mix of both. Your speech is transcribed right below, ready to check against the actual pages.

![VachanLoop Book Workspace and Voice Recall Studio](docs/screenshots/04-workspace.png)

### 5. Bilingual Micro-Bridges Inside Your Chapter
Need help with tough idioms or phrases from a chapter? Switch to the **Micro-Bridges** tab to turn tricky English lines into natural, bite-sized equivalents in your preferred style (**code-mixed** or **modern-colloquial**).

![VachanLoop Micro-Bridges Tab](docs/screenshots/05-micro-bridges.png)

### 6. Simple, Private Sign-In (`/login`)
Your books, scanned chapters, and reading progress stay private to your own account.

![VachanLoop Sign-In Page](docs/screenshots/06-login.png)

> **In short:** *Read a physical page → Snap a photo if it's tricky → Close the book and explain it out loud in your own language → See what you nailed and what you missed → Come back days later to a 45-second voice recap.*

---

## Architecture Overview

```mermaid
flowchart LR
    U["Reader (Print Book + Voice)"] --> FE["Next.js Frontend (Paper & Ink UI)"]
    FE -->|"REST + MP3 Stream"| API["FastAPI Routes (backend/routes/)"]
    API --> SVC["Domain Services (backend/services/)"]
    SVC --> SC["SarvamClientWrapper (429 Retry + Logging)"]
    SC --> DOC["Document AI Parse"]
    SC --> EMB["EmbeddingGemma 2"]
    SC --> STT["Saaras v4 STT"]
    SC --> PRISM["Sarvam Prism (Probabilities)"]
    SC --> LLM["Sarvam 105B"]
    SC --> TTS["Bulbul v4 Flash (Stream)"]
    SC --> MAY["Mayura v1"]
    SC --> CLEF["Clef (Optional)"]
    SVC --> DB["SQLite (books, chapters, chunks, sessions, api_usage_log)"]
```

### Core Stack
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, `aiosqlite`, official `sarvamai` SDK
- **Frontend:** Next.js 15 App Router, TypeScript strict mode, Tailwind CSS
- **Design System (*Paper & Ink*):** `#FAF7F2` background, `#1C1917` ink, `#C2593F` terracotta accent · `Newsreader` serif, `Inter` sans, `JetBrains Mono` mono
- **Database:** Local SQLite (`*.db`) with SHA-256 deduplication, 768-dim float32 `embedding_blob` vectors, and structured `api_usage_log` telemetry

---

## Master Feature Scorecard (Build Order)

> **Engineering Principle:** The *highest-rated* feature is rarely the *first* feature you build. We build in **dependency order**—laying the database, caching, and vector memory foundation first so the "wow" features have clean data to run on.

| Build Order | Feature | Impact | Role | Target Day |
| :---: | :--- | :---: | :--- | :---: |
| **1st** | [Bilingual Bookshelf & Language Profile](#feature-1-bilingual-bookshelf--language-profile) | **7/10** | Required foundation (books & language settings) | Day 1 |
| **2nd** | [Physical Page Capture, SHA-256 Cache & Vector Memory](#feature-2-physical-page-capture-sha-256-cache--vector-memory) | **9/10** | Data backbone + protects 1,000 hackathon credits | Day 1 |
| **3rd** | [60-Second Spoken Recall Studio (`saaras:v4`)](#feature-3-60-second-spoken-recall-studio) | **9/10** | Core bilingual voice interaction | Day 2 |
| **4th** | [Glass-Box Mastery Gate (`sarvam-prism` + Dual Memory)](#feature-4-glass-box-mastery-gate) | **10/10** | #1 judge differentiator & technical centerpiece | Day 2–3 |
| **5th** | [Streaming Socratic Voice Coach (`105B` + `bulbul:v4-flash`)](#feature-5-streaming-socratic-voice-coach) | **9/10** | Closes the active-learning loop with fast voice | Day 3 |
| **6th** | [Bilingual Micro-Bridges (`mayura:v1`)](#feature-6-bilingual-micro-bridges) | **8/10** | Bite-sized vocabulary bridges for Indian readers | Day 3–4 |
| **7th** | ["Previously On..." 45s Re-Entry Audio Briefing](#feature-7-previously-on-45-second-re-entry-audio-briefing) | **8/10** | Solves multi-day book abandonment | Day 4 |
| **8th** | [Engineering Telemetry Drawer & Error Resilience](#feature-8-engineering-telemetry-drawer--error-resilience) | **7/10** | Proves Sarvam depth & prevents live-demo crashes *(final required)* | Day 5 |
| **9th** | [Blurry-Photo Legibility Pre-Check (`clef`)](#feature-9-blurry-photo-legibility-pre-check-optional) | **5/10** | Cost-saving bonus polish *(optional)* | Day 5 (if time) |

---

## 5-Day Build Roadmap

```mermaid
flowchart LR
    D1["Day 1: Features 1 & 2 (Bookshelf + Doc AI + SHA-256 + Vectors)"] --> D2["Day 2–3: Features 3, 4 & 5 (Recall -> Prism -> Voice Coach)"]
    D2 --> D3["Late Day 3–4: Features 6 & 7 (Micro-Bridges + 45s Recap + UI)"]
    D3 --> D4["Day 5: Feature 8 (Telemetry + Resilience) + Optional Feature 9 (Clef)"]
```

- **Milestone 1 (Day 1):** Bookshelf CRUD + credit-safe Document AI ingestion with SHA-256 cache and local vector storage.
- **Milestone 2 (Days 2–3):** End-to-end **core demo loop**: Spoken Recall → Glass-Box Mastery Gate → Streaming Socratic Voice Coach. *(Shippable winning demo at this point!)*
- **Milestone 3 (Late Day 3–4):** Mayura Micro-Bridges, "Previously On..." 45s audio recap, and polished Paper & Ink workspace UI.
- **Milestone 4 (Day 5):** Telemetry drawer with live latency stats, graceful error banners (`429`/`402`), and optional `clef` blurry-photo pre-check.

---

## Detailed Feature Implementation Plan

### Feature 1: Bilingual Bookshelf & Language Profile
**Impact:** `7/10` · **Build Order:** `1st` · **Status:** Planned

Foundation for every other feature—nothing else can attach until books and language profiles exist.

- **Input:** User clicks `+ Add Book` and enters `title`, `author`, and preferred spoken language (11 Bulbul-supported languages: Hindi, Tamil, Telugu, Bengali, Marathi, Kannada, Malayalam, Gujarati, Punjabi, Odia, or English).
- **Inside:**
  1. FastAPI validates fields with Pydantic (`BookCreate`).
  2. Inserts a new row into SQLite `books` (including a `rolling_summary` column to track whole-book memory across sessions — *schema migration to add when implementing Feature 1*).
- **Output:** Book card on the home shelf displaying title, language pill, mastery progress bar, open-workspace action, and recap button.
- **Implementation Files:**
  - `backend/db/schema.sql` · `backend/routes/books.py` · `backend/models/schemas.py`
  - `frontend/src/app/page.tsx` · `frontend/src/lib/api.ts`

---

### Feature 2: Physical Page Capture, SHA-256 Cache & Vector Memory
**Impact:** `9/10` · **Build Order:** `2nd` · **Status:** Planned

Lets readers stay on physical paper, unlocks exact fact-checking, and prevents burning Sarvam credits on repeat uploads during development and demos.

- **Input:** 1–3 photos of tricky book pages or a chapter PDF (up to 20 pages / 100 MiB) + chapter label.
- **Inside:**
  1. Compute **SHA-256 fingerprint** of uploaded bytes. If `chapters.source_sha256` already exists in SQLite, skip all API calls and return cached data for **₹0**.
  2. Otherwise call **Document AI Parse** (`doc_ai.parse`, `output_format="md"`, `file` passed as a **list**; ~₹0.50/page across 22 Indian languages + English).
  3. Poll job status (`pending → running → completed`), download ZIP, extract Markdown, and split into ~300–500 word chunks along headings.
  4. Use **Sarvam 105B** to extract up to 25 chapter-specific `keyterms` (names/jargon) and 3–5 tricky idioms as JSON.
  5. Use **EmbeddingGemma 2** (`embeddinggemma-2`) to encode each chunk into a 768-dim float32 unit vector stored in `chunks.embedding_blob`.
- **Output:** Live status badge (*Completed*), searchable local chapter memory, and extracted `keyterms` ready for STT.
- **Implementation Files:**
  - `backend/services/ingestion.py` · `backend/services/chunker.py` · `backend/services/sarvam_client.py`
  - `backend/routes/books.py` · `frontend/src/app/books/[id]/page.tsx`

---

### Feature 3: 60-Second Spoken Recall Studio
**Impact:** `9/10` · **Build Order:** `3rd` · **Status:** Planned

Core user interaction—speaking Hinglish/Tanglish feels natural and effortless compared to typing essays.

- **Input:** Browser `MediaRecorder` audio clip (15–60 seconds) explaining what was just read in English, an Indic language, or code-mixed speech.
- **Inside:**
  1. Browser uploads recorded audio to FastAPI.
  2. Backend checks duration: `<= 28s` routes to **Saaras v4** REST; `> 28s` routes to **Saaras v4 Realtime Streaming** WebSocket to avoid the 30-second REST cap.
  3. Calls `saaras:v4` with `mode="codemix"` (English terms in Latin script, Indic words in native script) and chapter `keyterms` (up to 50 terms, `<= 64` chars each).
- **Output:** Clean code-mixed transcript with matched book `keyterms` highlighted as green pills.
- **Implementation Files:**
  - `backend/services/speech_in.py` · `backend/services/sarvam_client.py`
  - `frontend/src/app/books/[id]/page.tsx`

---

### Feature 4: Glass-Box Mastery Gate
**Impact:** `10/10` · **Build Order:** `4th` · **Status:** Planned

The single strongest hackathon differentiator—replaces vague chatbot grading with calibrated probability math and dual memory.

- **Input:** `saaras:v4` transcript + book's `rolling_summary` + top 3 relevant chapter chunks retrieved from SQLite via NumPy dot-product search over `embeddinggemma-2` unit vectors.
- **Inside:**
  1. Pack into a compact JSON `state` (well within the 32,768-token limit) and send one synchronous call to **Sarvam Prism** (`sarvam-prism` — **no** `temperature`, `max_tokens`, or `stream` parameters; ₹4 per 1M input tokens, ₹0 output).
  2. Receive calibrated probabilities for 4 typed questions:
     - `comprehension_depth` (`0–4` score)
     - `factual_misconception` (`noul` yes/no)
     - `missed_key_causal_link` (`noul` yes/no)
     - `next_action` (`choice`: `advance_chapter` | `socratic_nudge` | `bilingual_analogy` | `revisit_page`)
  3. Route using the **raw top probability** (not rescaled confidence). Because Prism is more cautious in Indian languages (~38.4% clear a 0.9 threshold vs. ~68.5% in English), uncertain scores route safely to a gentle `clarifying_nudge` instead of falsely penalizing the reader.
  4. Update `books.rolling_summary` with what the user explained so skipped pages don't break continuity.
- **Output:** **Glass-Box Mastery Card** displaying live probability bars and a transparent confidence-routing badge.
- **Implementation Files:**
  - `backend/services/mastery_gate.py` · `backend/services/sarvam_client.py`
  - `frontend/src/app/books/[id]/page.tsx`

---

### Feature 5: Streaming Socratic Voice Coach
**Impact:** `9/10` · **Build Order:** `5th` · **Status:** Planned

Closes the active-learning loop—transforms the app from a passive grader into a warm bilingual tutor.

- **Input:** Prism diagnosis (`routed_action` + exact flagged gap), relevant book excerpt, and user's preferred language.
- **Inside:**
  1. **Sarvam 105B** (`reasoning_effort="none"` for speed and so hidden reasoning tokens don't eat `max_tokens`) drafts an encouraging 2-sentence Socratic question, outputting Indic words strictly in **native script**.
  2. FastAPI forwards the text to **Bulbul v4 Flash** HTTP streaming (`POST /text-to-speech/stream`, `output_audio_codec="mp3"`, `speech_sample_rate=24000`, `pace=0.9`) and streams raw MP3 chunks directly to the browser.
- **Output:** Low-latency auto-playing audio nudge paired with readable native-script text.
- **Implementation Files:**
  - `backend/services/coach.py` · `backend/services/sarvam_client.py`
  - `frontend/src/app/books/[id]/page.tsx`

---

### Feature 6: Bilingual Micro-Bridges
**Impact:** `8/10` · **Build Order:** `6th` · **Status:** Planned

High everyday value for Indian students reading dense English books without translating every page.

- **Input:** User clicks `"Bilingual Micro-Bridges"` inside a chapter workspace (or right after upload).
- **Inside:**
  1. Check SQLite gloss cache for `(chapter_id, target_language)` first (**₹0** on repeat views).
  2. Otherwise translate the 3–5 extracted idioms/terms via **Mayura v1** (`client.text.translate`, `mode="code-mixed"` or `"modern-colloquial"`), strictly capping each request at `<= 1,000` characters. *(Fallback to `sarvam-translate:v1` for languages outside Mayura's 11.)*
- **Output:** 3–5 bite-sized cards pairing tricky English phrases with natural Hinglish/Tanglish or native-script explanations.
- **Implementation Files:**
  - `backend/services/glossary.py` · `backend/services/sarvam_client.py`
  - `frontend/src/app/books/[id]/page.tsx`

---

### Feature 7: "Previously On..." 45-Second Re-Entry Audio Briefing
**Impact:** `8/10` · **Build Order:** `7th` · **Status:** Planned

Solves the multi-day reading gap (*"I forgot what happened 5 days ago, so I quit the book"*).

- **Input:** User clicks `▶ 45s Audio Recap` on a book card on the home shelf.
- **Inside:**
  1. Fetch `books.rolling_summary`, latest chapter chunks, and most recent `reading_sessions` record (including any misconception or missed link flagged by Prism).
  2. **Sarvam 105B** generates a warm ~600–800 character TV-style *"Previously on Chapter X..."* script in the user's preferred language (native script for Indic words).
  3. **Bulbul v4 Flash** streams the audio directly to the bookshelf card.
- **Output:** Instant 45-second audio briefing + short text preview right on the home screen.
- **Implementation Files:**
  - `backend/services/recap.py` · `backend/services/sarvam_client.py`
  - `frontend/src/app/page.tsx`

---

### Feature 8: Engineering Telemetry Drawer & Error Resilience
**Impact:** `7/10` · **Build Order:** `8th (Final Required)` · **Status:** Partially Scaffolded

Proves deep, real Sarvam usage to judges and keeps live demos resilient under rate limits or empty inputs.

- **Input:** Every call through `backend/services/sarvam_client.py` logs `service`, `model`, `latency_ms`, `status_code`, `attempt`, and error class to SQLite `api_usage_log`. User clicks `Stats` in the header.
- **Inside:**
  - `GET /api/telemetry/summary` aggregates totals, errors, average latency, and per-service call counts (planned upgrades: p95 latency + cache-hit metrics).
  - Centralized wrapper honors HTTP `429` `Retry-After` headers with exponential backoff fallback, and maps HTTP `402` (credits exhausted) or invalid audio clips to clean JSON errors.
- **Output:** Slide-out Paper & Ink Stats drawer showing live model usage and latencies + friendly UI error banners.
- **Implementation Files:**
  - `backend/services/sarvam_client.py` · `backend/routes/telemetry.py`
  - `frontend/src/components/TelemetryDrawer.tsx`

---

### Feature 9: Blurry-Photo Legibility Pre-Check *(Optional)*
**Impact:** `5/10` · **Build Order:** `9th (Final Optional)` · **Status:** Backlog

Smart cost-saving polish—only build on Day 5 if time remains after Feature 8 and demo recording.

- **Input:** Phone photo of a book page uploaded during Feature 2.
- **Inside:** Encode photo as a base64 data URI and call **Clef** (`model="clef"`, `additional_body_parameters={"images": [image]}`, ₹20 per 1M input tokens) with a single `noul` question: *"Is the text on this book page sharp and legible?"*.
- **Output:** If probability is low, warn *"Photo looks blurry—retake before scanning?"* before paying ₹0.50/page for Document AI Parse.

---

## Sarvam AI API Guardrails

Before calling any Sarvam endpoint, verify the live contract via the `sarvam-docs` MCP server (`https://docs.sarvam.ai/_mcp/server`):

| Capability | Model / Endpoint | Key Guardrail |
| :--- | :--- | :--- |
| Document AI | `doc_ai.parse` | Use `output_format="md"` and pass `file` as a **list** |
| Speech-to-Text | `saaras:v4` | `mode="codemix"` + `keyterms`; route `> 28s` audio to streaming WS |
| Mastery Gate | `sarvam-prism` | **Never** pass `temperature`, `max_tokens`, or `stream` |
| Fast Coach / JSON | `sarvam-105b` | Use `reasoning_effort="none"` for fast interactive turns |
| Speech Synthesis | `bulbul:v4-flash` | HTTP streaming, `<= 24000` Hz, native script text |
| Embeddings | `embeddinggemma-2` | 768-dim float32 unit vectors in `chunks.embedding_blob` |
| Translation | `mayura:v1` | Strictly `<= 1000` chars per request |
| Rate Limits | All endpoints | Funnel through `sarvam_client.py` (HTTP `429` `Retry-After` + backoff) |

---

## Repository Structure

```text
vachanloop/
├── .agents/mcp_config.json          # Live sarvam-docs MCP server config
├── .env.example                     # SARVAM_API_KEY & NEXT_PUBLIC_API_URL template
├── AGENTS.md                        # Coding rules, Sarvam guardrails & Mentor protocol
├── backend/
│   ├── main.py                      # FastAPI entry point, CORS, /api/health
│   ├── config.py                    # pydantic-settings (never logs keys)
│   ├── requirements.txt
│   ├── db/
│   │   ├── schema.sql               # books, chapters, chunks, reading_sessions, api_usage_log
│   │   └── database.py              # Async SQLite connection & idempotent init
│   ├── models/schemas.py            # Pydantic v2 models
│   ├── routes/
│   │   ├── books.py                 # Bookshelf routes
│   │   └── telemetry.py             # GET /api/telemetry/summary
│   ├── services/
│   │   ├── sarvam_client.py         # Centralized wrapper (429 Retry-After + usage log)
│   │   ├── ingestion.py             # Feature 2 stub
│   │   ├── chunker.py               # Feature 2 stub
│   │   ├── speech_in.py             # Feature 3 stub
│   │   ├── mastery_gate.py          # Feature 4 stub
│   │   ├── coach.py                 # Feature 5 stub
│   │   ├── glossary.py              # Feature 6 stub
│   │   └── recap.py                 # Feature 7 stub
│   └── tests/test_scaffold.py       # DB init, /api/health & 429 retry tests
└── frontend/
    └── src/
        ├── app/
        │   ├── layout.tsx           # Newsreader, Inter & JetBrains Mono fonts
        │   ├── globals.css          # Paper & Ink CSS tokens
        │   ├── page.tsx             # Bookshelf home shell
        │   └── books/[id]/page.tsx  # Book Workspace shell
        ├── components/
        │   └── TelemetryDrawer.tsx  # Slide-out Stats drawer
        └── lib/api.ts               # Typed fetch wrapper (NEXT_PUBLIC_API_URL)
```

---

## Local Setup & Verification

### 1. Environment Variables
Copy `.env.example` to `.env` and add your Sarvam key:
```bash
cp .env.example .env
# Edit .env and set SARVAM_API_KEY=<your-key>
```

### 2. Backend (FastAPI + SQLite)
```powershell
# PowerShell (Windows)
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m pytest backend\tests\test_scaffold.py -v
backend\.venv\Scripts\uvicorn.exe backend.main:app --reload --port 8000
```

### 3. Frontend (Next.js)
```powershell
cd frontend
npm install
npx tsc --noEmit
npm run dev
```

Open `http://localhost:3000` — the Bookshelf header checks `http://localhost:8000/api/health` and displays a live API status pill.

---

## Security & Secret Hygiene
- `.env` and `*.db` are strictly gitignored.
- `SARVAM_API_KEY` is read only on the backend via `backend/config.py` (never exposed to the browser, never logged, and masked in `Settings.__repr__`).

---

## Free-Tier Production Deployment Guide

VachanLoop deploys on **zero-cost cloud tiers** with **no payment gateways**:

### 1. Database & Auth — Supabase (Free Tier)
1. Create a free project at [supabase.com](https://supabase.com).
2. In **Settings → Database**, copy the **Transaction / Session Pooler** `DATABASE_URL` (`postgresql://...`).
3. In **Settings → API**, copy:
   - `SUPABASE_URL`
   - `SUPABASE_JWT_SECRET` (under JWT Settings)
   - `anon public` key (`NEXT_PUBLIC_SUPABASE_ANON_KEY`)
4. Run database migrations from your machine:
   ```bash
   DATABASE_URL="postgresql://..." alembic -c backend/alembic.ini upgrade head
   ```

### 2. Backend — Render Free Tier (or Fly.io / Koyeb)
1. Push this repo to GitHub.
2. On [render.com](https://render.com), click **New → Blueprint** and select this repo (it auto-reads `render.yaml` and `backend/Dockerfile`).
3. Set the secret env vars: `SARVAM_API_KEY`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_JWT_SECRET`, `CORS_ORIGINS=https://your-app.vercel.app`.
4. Confirm `AUTH_DISABLED=false` (default in `render.yaml`).
5. Verify health checks: `https://<your-api>/health` and `https://<your-api>/ready`.

*(Alternative: deploy to Fly.io using the included `fly.toml` with `fly launch` / `fly deploy`.)*

### 3. Frontend — Vercel (Free Tier)
1. Import the repo on [vercel.com](https://vercel.com) with **Root Directory: `frontend`**.
2. Set environment variables:
   - `NEXT_PUBLIC_API_URL=https://<your-api>`
   - `NEXT_PUBLIC_SUPABASE_URL=https://<project>.supabase.co`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY=<anon-key>`
   - `NEXT_PUBLIC_ENABLE_DEV_TELEMETRY=false`
3. Deploy! Update `CORS_ORIGINS` on Render/Fly to match your live Vercel URL.

### 4. Optional Object Storage — Cloudflare R2 (Free 10 GB/mo)
To persist cached Bulbul TTS MP3 files across container restarts:
1. Create a bucket in Cloudflare R2 and generate an S3 API token.
2. Set `STORAGE_BACKEND=s3`, `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, and `S3_SECRET_ACCESS_KEY` on your backend host.
