-- VachanLoop Multi-Tenant Schema (SQLite baseline; mirrored in Alembic for Postgres)
-- WHY: Foreign keys are enabled per-connection in database.py to keep relational data intact.

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supabase_uid TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL DEFAULT '',
    plan_tier TEXT NOT NULL DEFAULT 'free_beta',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users (id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    -- WHY: Standardized BCP-47 code (e.g. ta-IN, hi-IN) matches Sarvam Bulbul TTS directly.
    preferred_language TEXT NOT NULL DEFAULT 'en-IN',
    -- WHY: Whole-book memory updated after each spoken reflection so skipped pages keep context.
    rolling_summary TEXT NOT NULL DEFAULT '',
    mastery_pct REAL NOT NULL DEFAULT 0.0,
    recap_cache_hash TEXT NOT NULL DEFAULT '',
    recap_cache_text TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS chapters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users (id) ON DELETE CASCADE,
    book_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    chapter_index INTEGER NOT NULL DEFAULT 0,
    -- WHY: UNIQUE hash guarantees uploading the exact same PDF/pages twice
    -- reuses existing parsed markdown instead of paying for duplicate Doc AI calls.
    source_sha256 TEXT NOT NULL UNIQUE,
    markdown_content TEXT,
    status TEXT NOT NULL DEFAULT 'completed',
    page_count INTEGER NOT NULL DEFAULT 0,
    keyterms_json TEXT NOT NULL DEFAULT '[]',
    idioms_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter_id INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    token_estimate INTEGER,
    -- WHY: Stores 768-dim float32 unit vector bytes from embeddinggemma-2
    -- for fast local cosine similarity without a separate vector DB.
    embedding_blob BLOB,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (chapter_id) REFERENCES chapters (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reading_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users (id) ON DELETE CASCADE,
    book_id INTEGER NOT NULL,
    chapter_id INTEGER,
    current_chunk_index INTEGER NOT NULL DEFAULT 0,
    mastery_score REAL,
    transcript TEXT NOT NULL DEFAULT '',
    matched_keyterms_json TEXT NOT NULL DEFAULT '[]',
    prism_raw_json TEXT NOT NULL DEFAULT '{}',
    routed_action TEXT NOT NULL DEFAULT '',
    top_probability REAL,
    comprehension_score REAL,
    factual_misconception_prob REAL,
    missed_causal_link_prob REAL,
    started_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE CASCADE,
    FOREIGN KEY (chapter_id) REFERENCES chapters (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS glossary_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users (id) ON DELETE CASCADE,
    chapter_id INTEGER NOT NULL,
    target_language TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'code-mixed',
    phrase TEXT NOT NULL,
    translation TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(chapter_id, target_language, mode, phrase),
    FOREIGN KEY (chapter_id) REFERENCES chapters (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS usage_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    usage_date TEXT NOT NULL,
    resource TEXT NOT NULL,
    units INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS audio_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cache_key TEXT NOT NULL UNIQUE,
    language_code TEXT NOT NULL,
    voice_id TEXT NOT NULL DEFAULT '',
    storage_key TEXT NOT NULL,
    byte_size INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ingestion_jobs (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    book_id INTEGER NOT NULL REFERENCES books (id) ON DELETE CASCADE,
    chapter_id INTEGER REFERENCES chapters (id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    error_message TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS api_usage_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users (id) ON DELETE SET NULL,
    service TEXT NOT NULL,
    model TEXT,
    status_code INTEGER,
    latency_ms REAL NOT NULL DEFAULT 0.0,
    input_units INTEGER,
    output_units INTEGER,
    attempt INTEGER NOT NULL DEFAULT 1,
    error_message TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_books_user_id ON books (user_id);
CREATE INDEX IF NOT EXISTS idx_chapters_book_id ON chapters (book_id);
CREATE INDEX IF NOT EXISTS idx_chapters_user_id ON chapters (user_id);
CREATE INDEX IF NOT EXISTS idx_chunks_chapter_id ON chunks (chapter_id);
CREATE INDEX IF NOT EXISTS idx_reading_sessions_book_id ON reading_sessions (book_id);
CREATE INDEX IF NOT EXISTS idx_reading_sessions_user_id ON reading_sessions (user_id);
CREATE INDEX IF NOT EXISTS idx_glossary_cache_chapter_lang ON glossary_cache (chapter_id, target_language);
CREATE INDEX IF NOT EXISTS idx_usage_ledger_user_date ON usage_ledger (user_id, usage_date, resource);
CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_user_book ON ingestion_jobs (user_id, book_id);
CREATE INDEX IF NOT EXISTS idx_api_usage_log_created_at ON api_usage_log (created_at);
