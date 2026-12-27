# VachanLoop — Production Free Public Beta Plan

> **Goal:** Turn the working VachanLoop hackathon app (all 9 features, 25/25 tests green) into a secure, multi-user, cost-protected, mobile-first **free public beta** deployed on zero-cost cloud tiers—with **no payment gateways**.

---

## Step 0: Codebase Audit Summary (Baseline)

- **Backend tests:** `pytest backend\tests -v` → **25 passed, 0 failed** (`4.28s`) across 8 suites (`test_books`, `test_companion`, `test_ingestion`, `test_legibility`, `test_mastery`, `test_recall`, `test_scaffold`, `test_telemetry`).
- **Frontend build:** `npm run build` → **Exited 0** (`5.5s`, zero TypeScript or lint/build errors).
- **Key gaps identified for real-world public beta:**
  1. **Single-tenant SQLite only:** `backend/db/schema.sql` and `backend/db/database.py` have no `users` table, no `user_id` ownership column on user-owned tables, and no connection-pooled PostgreSQL support.
  2. **No authentication / IDOR protection:** All routes (`books.py`, `chapters.py`, `recall.py`, `companion.py`, `telemetry.py`) are currently open to any caller.
  3. **No durable object storage / TTS audio cache:** `POST /api/tts/stream` calls `bulbul:v4-flash` fresh on every replay; `recap.py` calls `sarvam-105b` fresh on every click; no `audio_cache` table or S3/R2 abstraction.
  4. **No fair-use daily quotas:** Any visitor could exhaust Sarvam API credits via repeated uploads, STT, or TTS calls.
  5. **Synchronous ingestion:** `POST /api/books/{book_id}/chapters/upload` blocks the HTTP request while Doc AI polls (`<= 90s`), risking serverless/edge timeouts on Render/Koyeb.
  6. **No public landing page or demo flow:** `frontend/src/app/page.tsx` renders the bookshelf directly with no logged-out value proposition or zero-cost interactive demo chapter.
  7. **Dev telemetry exposed to all users:** `TelemetryDrawer.tsx` is visible in the main header without an env flag gate.
  8. **Upload & runtime hardening:** Needs magic-byte MIME validation (5 MB cap for free beta), `slowapi` rate limiting, strict `CORS_ORIGINS` parsing, structured JSON logs, `/ready` DB probe, CI workflow, Dockerfile, and free-tier deployment manifests.

---

## Required Environment Variables (`.env.example` target)

| Variable | Side | Required | Purpose |
| :--- | :---: | :---: | :--- |
| `SARVAM_API_KEY` | Backend | Yes | Sarvam AI API key (never exposed to browser) |
| `DATABASE_URL` | Backend | Prod | PostgreSQL DSN (Supabase pooled URL); falls back to SQLite `DATABASE_PATH` in tests/local |
| `DATABASE_PATH` | Backend | Local/Test | SQLite file path for isolated `pytest` runs |
| `SUPABASE_URL` | Backend | Prod | Supabase project URL for Auth/Storage |
| `SUPABASE_JWT_SECRET` | Backend | Prod | HS256 secret (or JWKS URL) to verify Supabase Bearer JWTs in `get_current_user` |
| `STORAGE_BACKEND` | Backend | Optional | `local` (default/tests) or `s3` (Cloudflare R2 / Supabase Storage) |
| `S3_ENDPOINT_URL` | Backend | Prod (if `s3`) | R2 / Supabase S3-compatible endpoint |
| `S3_BUCKET` | Backend | Prod (if `s3`) | Bucket for page uploads & cached TTS audio |
| `S3_ACCESS_KEY_ID` | Backend | Prod (if `s3`) | S3/R2 access key |
| `S3_SECRET_ACCESS_KEY` | Backend | Prod (if `s3`) | S3/R2 secret key |
| `CORS_ORIGINS` | Backend | Prod | Comma-separated allowed origins (e.g. `https://vachanloop.vercel.app,http://localhost:3000`) |
| `DAILY_MAX_PAGES` | Backend | Optional | Default `10` pages/day/user for `free_beta` |
| `DAILY_MAX_STT_SECONDS` | Backend | Optional | Default `300` seconds/day/user for `free_beta` |
| `DAILY_MAX_TTS_CHARS` | Backend | Optional | Default `4000` chars/day/user for `free_beta` |
| `SENTRY_DSN` | Backend | Optional | Optional error tracking DSN |
| `NEXT_PUBLIC_API_URL` | Frontend | Yes | FastAPI base URL |
| `NEXT_PUBLIC_SUPABASE_URL` | Frontend | Prod | Supabase project URL for browser auth |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Frontend | Prod | Supabase public anon key for browser auth |
| `NEXT_PUBLIC_ENABLE_DEV_TELEMETRY` | Frontend | Optional | `true` to show `TelemetryDrawer` Stats button (defaults to hidden in prod) |

---

## Phase-by-Phase File Map

### Phase 1: Multi-Tenant Cloud Postgres & Supabase Auth
**New files:**
- `backend/alembic.ini` & `backend/alembic/env.py` & `backend/alembic/versions/0001_initial_multitenant.py`
  - Schema covering existing tables + `users` (`id`, `supabase_uid UNIQUE`, `email`, `plan_tier DEFAULT 'free_beta'`, `created_at`), `usage_ledger`, `audio_cache`, `ingestion_jobs`.
  - Adds `user_id` foreign keys and indexes on `books`, `chapters`, `reading_sessions`, `glossary_cache`, `ingestion_jobs`.
- `backend/auth.py` — `get_current_user` FastAPI dependency verifying Supabase Bearer JWTs (with clean local/test override hook + auto-upsert into `users`).
- `backend/tests/test_auth_isolation.py` — proves User A cannot read, upload to, transcribe, evaluate, coach, or delete User B's books/chapters/sessions (IDOR prevention: `404`/`403`).
- `frontend/src/lib/supabase.ts` — Supabase browser client wrapper.
- `frontend/src/app/login/page.tsx` & `frontend/src/app/signup/page.tsx` — Paper & Ink auth pages.

**Modified files:**
- `backend/config.py` — add `database_url`, `supabase_url`, `supabase_jwt_secret`.
- `backend/db/schema.sql` — add `users`, `usage_ledger`, `audio_cache`, `ingestion_jobs`, and `user_id` columns/indexes.
- `backend/db/database.py` — dual-driver layer supporting PostgreSQL via `asyncpg` pool when `DATABASE_URL` starts with `postgres://` / `postgresql://`, preserving `aiosqlite` for fast isolated `pytest` runs; scope every query by `user_id`.
- `backend/routes/books.py`, `backend/routes/chapters.py`, `backend/routes/recall.py`, `backend/routes/companion.py`, `backend/routes/telemetry.py` — inject `Depends(get_current_user)` and enforce `user_id` ownership on every operation.
- `backend/requirements.txt` — add `asyncpg`, `alembic`, `sqlalchemy[asyncio]`, `pyjwt[crypto]`.
- `frontend/src/lib/api.ts` — automatically attach `Authorization: Bearer <token>` header from active Supabase session; handle `401` redirects to `/login`.
- `frontend/src/app/page.tsx` & `frontend/src/app/books/[id]/page.tsx` — require auth session on protected bookshelf/workspace routes.

**Phase 1 Exit Gate:** All 8 existing test suites + `test_auth_isolation.py` pass; `npm run build` passes; Alembic upgrade runs cleanly.

---

### Phase 2: AI Cost Protection, Caching & Async Ingestion
**New files:**
- `backend/services/storage.py` — Object storage abstraction (`StorageBackend`: `LocalTempStorage` for tests/local, `S3CompatibleStorage` via `boto3` for Cloudflare R2 / Supabase Storage).
- `backend/services/quota.py` — Fair-use daily quota checker & atomic `usage_ledger` recorder (`DAILY_MAX_PAGES`, `DAILY_MAX_STT_SECONDS`, `DAILY_MAX_TTS_CHARS`); raises `QuotaExceededError` → HTTP `429` JSON with `limit`, `used`, and UTC `resets_at`.
- `backend/tests/test_cost_and_jobs.py` — tests TTS `audio_cache` hit (0 API calls on replay), recap DB caching (0 LLM calls on replay), daily quota enforcement (`429` + `resets_at`), and async ingestion job lifecycle (`202` → `queued` → `processing` → `completed` / `failed`).

**Modified files:**
- `backend/config.py` — add storage and daily quota env settings.
- `backend/db/schema.sql` & `backend/db/database.py` — add `audio_cache` helpers, `recap_cache` columns on `books`, `usage_ledger` daily sum/insert helpers, and `ingestion_jobs` CRUD helpers.
- `backend/services/sarvam_client.py` — SHA-256 content-addressed TTS cache (`sha256(text + voice_id + lang)`) backed by `audio_cache` + `storage.py`; explicit timeouts and exponential backoff retries on transient `5xx`/network errors.
- `backend/services/recap.py` — cache generated recap script against `(book_id, rolling_summary_sha256)` so repeat clicks cost ₹0.
- `backend/services/glossary.py` — enforce quota accounting and keep existing `glossary_cache` ₹0 hits.
- `backend/services/ingestion.py` & `backend/routes/chapters.py` — refactor upload to store raw bytes via `storage.py`, create `ingestion_jobs` row, launch FastAPI `BackgroundTasks` worker, return **`HTTP 202 Accepted`** with `{ job_id, status }`, and add **`GET /api/books/{book_id}/jobs/{job_id}`** polling endpoint (plus quota enforcement on pages/STT/TTS).
- `backend/routes/recall.py` & `backend/routes/companion.py` — enforce daily STT/TTS quotas and return clean `429` with `resets_at`.

**Phase 2 Exit Gate:** All existing + Phase 1 + `test_cost_and_jobs.py` tests pass; `npm run build` passes.

---

### Phase 3: Real-World Consumer UX & Mobile PWA
**New files:**
- `frontend/src/app/library/page.tsx` — authenticated bookshelf (moved from `/`).
- `frontend/src/components/DemoPreview.tsx` — pre-cached, zero-cost interactive *1984* Micro-Bridges & Mastery preview on the public landing page (no login or API call required!).
- `frontend/src/components/QuotaBanner.tsx` — friendly Paper & Forest banner for HTTP `429` daily limits displaying `resets_at` countdown.
- `frontend/src/components/ColdStartBanner.tsx` — calm `"Waking up server..."` status indicator when initial `/api/health` takes > 2s (Render/Koyeb free-tier wake-up).
- `frontend/src/lib/imageCompression.ts` — client-side canvas compression resizing camera photos to `< 800 KB` WebP/JPEG before upload.
- `frontend/src/lib/exportMarkdown.ts` — client-side **"Export Notes to Markdown"** generator downloading chapter keyterms, idioms, rolling summary, and session scores as `.md`.
- `frontend/public/manifest.json` & PWA icons (`icon-192.png`, `icon-512.png`).

**Modified files:**
- `frontend/src/app/page.tsx` — polished public Landing Page (value proposition, 3-step visual guide, `"Start Reading Free"` CTA → `/signup`, plus embedded zero-cost `DemoPreview`).
- `frontend/src/app/books/[id]/page.tsx` — refactor into clean mobile-first tabs, wire async job polling (`202` → `GET /jobs/{job_id}`), client-side image compression before upload, `QuotaBanner` on `429`, **Daily Reading Streak** & Mastery summary, and **"Export Notes to Markdown"** button.
- `frontend/src/components/TelemetryDrawer.tsx` — gate visibility behind `process.env.NEXT_PUBLIC_ENABLE_DEV_TELEMETRY === "true"`.
- `frontend/src/app/layout.tsx` — wire PWA `manifest.json` and mobile viewport/theme metadata (`#1E3F35`).

**Phase 3 Exit Gate:** `npm run lint && npm run build` pass cleanly; all backend tests remain green.

---

### Phase 4: Production Hardening, CI/CD & Free-Tier Deployment
**New files:**
- `.github/workflows/ci.yml` — runs `pytest` + `ruff` on `backend/` and `npm run lint && npm run build` on `frontend/` on every push/PR.
- `backend/Dockerfile` — slim multi-stage Python 3.11 production container running `uvicorn` on `$PORT`.
- `render.yaml` & `fly.toml` — ready-to-deploy free-tier service definitions.
- `backend/tests/test_hardening.py` — tests magic-byte MIME rejection, 5 MB upload cap, `/ready` DB probe, and rate-limit response headers.

**Modified files:**
- `backend/main.py` — add `slowapi` rate limiter, strict `CORS_ORIGINS` env parsing, structured JSON logging, optional `sentry_sdk.init(dsn=...)`, and `/health` + `/ready` (DB connectivity check) endpoints.
- `backend/routes/chapters.py` — add magic-byte MIME header validation (`%PDF`, JPEG/PNG/WEBP signatures) and enforce 5 MB upload cap per file on free beta.
- `backend/requirements.txt` — add `slowapi`, `sentry-sdk[fastapi]`, `ruff`.
- `.env.example` — document every production variable cleanly.
- `README.md` — add exact step-by-step free-tier deployment guide for **Vercel + Render/Koyeb + Supabase (+ optional Cloudflare R2)**.

**Phase 4 Exit Gate:** Full `pytest`, `ruff`, `npm run lint`, `npm run build`, and Docker build check green.

---

## Execution Protocol
- **One phase at a time.** After completing each phase, I will run tests + build, summarize exact changes, and **pause for your approval** before starting the next phase.
- **No payment gateways, Razorpay, Stripe, or checkout flows** will be added.
