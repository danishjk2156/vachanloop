"""Dual-driver async database layer (PostgreSQL pool via asyncpg + SQLite fallback for tests)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import aiosqlite

from backend.config import get_settings

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

_pg_pool: Any | None = None


def _resolve_db_path(db_path: str | Path | None) -> str:
    return str(db_path) if db_path is not None else get_settings().database_path


def _use_postgres(db_path: str | Path | None = None) -> bool:
    """Use Postgres only when DATABASE_URL is configured and no explicit SQLite path is passed."""
    if db_path is not None:
        return False
    return get_settings().is_postgres


async def init_pg_pool() -> None:
    """Initialize the asyncpg connection pool when DATABASE_URL points to PostgreSQL."""
    global _pg_pool
    settings = get_settings()
    if not settings.is_postgres or _pg_pool is not None:
        return
    import asyncpg

    dsn = settings.database_url
    if dsn.startswith("postgres://"):
        dsn = dsn.replace("postgres://", "postgresql://", 1)
    _pg_pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=10)


async def close_pg_pool() -> None:
    """Close the asyncpg connection pool cleanly on application shutdown."""
    global _pg_pool
    if _pg_pool is not None:
        await _pg_pool.close()
        _pg_pool = None


async def get_pg_pool() -> Any:
    if _pg_pool is None:
        await init_pg_pool()
    return _pg_pool


async def get_connection(db_path: str | Path | None = None) -> aiosqlite.Connection:
    """Open an async SQLite connection with foreign keys enabled."""
    target = _resolve_db_path(db_path)
    if target != ":memory:":
        Path(target).parent.mkdir(parents=True, exist_ok=True)
    conn = await aiosqlite.connect(target)
    conn.row_factory = aiosqlite.Row
    # WHY: SQLite disables foreign key enforcement by default on each new connection.
    await conn.execute("PRAGMA foreign_keys = ON;")
    return conn


async def _ensure_column(
    conn: aiosqlite.Connection,
    table: str,
    column: str,
    definition: str,
) -> None:
    """Add missing columns safely for pre-existing local SQLite databases."""
    cursor = await conn.execute(f"PRAGMA table_info({table})")
    existing = {row["name"] for row in await cursor.fetchall()}
    if column not in existing:
        await conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


async def init_db(db_path: str | Path | None = None) -> None:
    """Initialize database schema idempotently (Postgres pool or SQLite schema.sql)."""
    if _use_postgres(db_path):
        await init_pg_pool()
        return

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = await get_connection(db_path)
    try:
        # WHY: Ensure new multi-tenant tables exist, migrate older tables before indexes run.
        await _ensure_column_if_table_exists(conn, "books", "user_id", "INTEGER REFERENCES users (id) ON DELETE CASCADE")
        await _ensure_column_if_table_exists(conn, "books", "recap_cache_hash", "TEXT NOT NULL DEFAULT ''")
        await _ensure_column_if_table_exists(conn, "books", "recap_cache_text", "TEXT NOT NULL DEFAULT ''")
        await _ensure_column_if_table_exists(conn, "chapters", "user_id", "INTEGER REFERENCES users (id) ON DELETE CASCADE")
        await _ensure_column_if_table_exists(conn, "chapters", "status", "TEXT NOT NULL DEFAULT 'completed'")
        await _ensure_column_if_table_exists(conn, "chapters", "page_count", "INTEGER NOT NULL DEFAULT 0")
        await _ensure_column_if_table_exists(conn, "chapters", "keyterms_json", "TEXT NOT NULL DEFAULT '[]'")
        await _ensure_column_if_table_exists(conn, "chapters", "idioms_json", "TEXT NOT NULL DEFAULT '[]'")
        await _ensure_column_if_table_exists(conn, "reading_sessions", "user_id", "INTEGER REFERENCES users (id) ON DELETE CASCADE")
        await _ensure_column_if_table_exists(conn, "reading_sessions", "transcript", "TEXT NOT NULL DEFAULT ''")
        await _ensure_column_if_table_exists(conn, "reading_sessions", "matched_keyterms_json", "TEXT NOT NULL DEFAULT '[]'")
        await _ensure_column_if_table_exists(conn, "reading_sessions", "prism_raw_json", "TEXT NOT NULL DEFAULT '{}'")
        await _ensure_column_if_table_exists(conn, "reading_sessions", "routed_action", "TEXT NOT NULL DEFAULT ''")
        await _ensure_column_if_table_exists(conn, "reading_sessions", "top_probability", "REAL")
        await _ensure_column_if_table_exists(conn, "reading_sessions", "comprehension_score", "REAL")
        await _ensure_column_if_table_exists(conn, "reading_sessions", "factual_misconception_prob", "REAL")
        await _ensure_column_if_table_exists(conn, "reading_sessions", "missed_causal_link_prob", "REAL")
        await _ensure_column_if_table_exists(conn, "glossary_cache", "user_id", "INTEGER REFERENCES users (id) ON DELETE CASCADE")
        await _ensure_column_if_table_exists(conn, "api_usage_log", "user_id", "INTEGER REFERENCES users (id) ON DELETE SET NULL")
        await conn.executescript(schema_sql)
        await conn.commit()
    finally:
        await conn.close()


async def _ensure_column_if_table_exists(
    conn: aiosqlite.Connection,
    table: str,
    column: str,
    definition: str,
) -> None:
    cur = await conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    )
    if await cur.fetchone():
        await _ensure_column(conn, table, column, definition)


# ---------------------------------------------------------------------------
# Users helpers (Phase 1 multi-tenant auth)
# ---------------------------------------------------------------------------

async def get_or_create_user(
    supabase_uid: str,
    email: str = "",
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Return existing user row or create a new free_beta user keyed by supabase_uid."""
    if _use_postgres(db_path):
        pool = await get_pg_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO users (supabase_uid, email, plan_tier)
                VALUES ($1, $2, 'free_beta')
                ON CONFLICT (supabase_uid) DO UPDATE SET
                    email = CASE WHEN EXCLUDED.email <> '' THEN EXCLUDED.email ELSE users.email END
                RETURNING *
                """,
                supabase_uid,
                email,
            )
            return dict(row)

    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute("SELECT * FROM users WHERE supabase_uid = ?", (supabase_uid,))
        existing = await cursor.fetchone()
        if existing:
            return dict(existing)
        insert_cur = await conn.execute(
            "INSERT INTO users (supabase_uid, email, plan_tier) VALUES (?, ?, 'free_beta')",
            (supabase_uid, email),
        )
        await conn.commit()
        row_cur = await conn.execute("SELECT * FROM users WHERE id = ?", (insert_cur.lastrowid,))
        return dict(await row_cur.fetchone())
    finally:
        await conn.close()


# ---------------------------------------------------------------------------
# Books helpers (tenant-scoped when user_id is provided)
# ---------------------------------------------------------------------------

async def create_book(
    title: str,
    author: str,
    preferred_language: str,
    user_id: int | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Insert a new book scoped to user_id using parameterized SQL."""
    conn = await get_connection(db_path)
    try:
        # WHY: Always use `?` placeholders to prevent SQL injection.
        cursor = await conn.execute(
            """
            INSERT INTO books (user_id, title, author, preferred_language, rolling_summary, mastery_pct)
            VALUES (?, ?, ?, ?, '', 0.0)
            """,
            (user_id, title, author, preferred_language),
        )
        await conn.commit()
        row_cursor = await conn.execute(
            "SELECT * FROM books WHERE id = ?",
            (cursor.lastrowid,),
        )
        row = await row_cursor.fetchone()
        return dict(row)
    finally:
        await conn.close()


async def list_books(
    user_id: int | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return books owned by user_id ordered from newest to oldest."""
    conn = await get_connection(db_path)
    try:
        if user_id is not None:
            cursor = await conn.execute(
                "SELECT * FROM books WHERE user_id = ? ORDER BY created_at DESC, id DESC",
                (user_id,),
            )
        else:
            cursor = await conn.execute(
                "SELECT * FROM books ORDER BY created_at DESC, id DESC"
            )
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        await conn.close()


async def get_book_by_id(
    book_id: int,
    user_id: int | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Fetch a single book by primary key, optionally enforcing user_id ownership."""
    conn = await get_connection(db_path)
    try:
        if user_id is not None:
            cursor = await conn.execute(
                "SELECT * FROM books WHERE id = ? AND user_id = ?",
                (book_id, user_id),
            )
        else:
            cursor = await conn.execute("SELECT * FROM books WHERE id = ?", (book_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None
    finally:
        await conn.close()


# ---------------------------------------------------------------------------
# Chapters & chunks helpers (Feature 2)
# ---------------------------------------------------------------------------

def _deserialize_chapter(row: aiosqlite.Row, chunk_count: int = 0) -> dict[str, Any]:
    data = dict(row)
    try:
        keyterms = json.loads(data.get("keyterms_json") or "[]")
    except json.JSONDecodeError:
        keyterms = []
    try:
        idioms = json.loads(data.get("idioms_json") or "[]")
    except json.JSONDecodeError:
        idioms = []
    return {
        "id": data["id"],
        "book_id": data["book_id"],
        "title": data["title"],
        "chapter_index": data["chapter_index"],
        "source_sha256": data["source_sha256"],
        "status": data.get("status") or "completed",
        "page_count": int(data.get("page_count") or 0),
        "chunk_count": int(chunk_count),
        "keyterms": keyterms,
        "idioms": idioms,
        "created_at": data["created_at"],
    }


async def get_chapter_by_sha256(
    source_sha256: str,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Look up an already-ingested chapter by its file SHA-256 fingerprint."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            "SELECT * FROM chapters WHERE source_sha256 = ?",
            (source_sha256,),
        )
        row = await cursor.fetchone()
        if not row:
            return None
        count_cursor = await conn.execute(
            "SELECT COUNT(*) AS cnt FROM chunks WHERE chapter_id = ?",
            (row["id"],),
        )
        count_row = await count_cursor.fetchone()
        return _deserialize_chapter(row, chunk_count=int(count_row["cnt"]))
    finally:
        await conn.close()


async def save_chapter_with_chunks(
    *,
    book_id: int,
    title: str,
    source_sha256: str,
    markdown_content: str,
    page_count: int,
    keyterms: list[str],
    idioms: list[str],
    chunks: list[dict[str, Any]],
    status: str = "completed",
    user_id: int | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Persist a chapter and all its embedded chunks in one SQLite transaction."""
    conn = await get_connection(db_path)
    try:
        idx_cursor = await conn.execute(
            "SELECT COALESCE(MAX(chapter_index), -1) + 1 AS next_idx FROM chapters WHERE book_id = ?",
            (book_id,),
        )
        next_index = int((await idx_cursor.fetchone())["next_idx"])

        cursor = await conn.execute(
            """
            INSERT INTO chapters
                (user_id, book_id, title, chapter_index, source_sha256, markdown_content,
                 status, page_count, keyterms_json, idioms_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                book_id,
                title,
                next_index,
                source_sha256,
                markdown_content,
                status,
                page_count,
                json.dumps(keyterms, ensure_ascii=False),
                json.dumps(idioms, ensure_ascii=False),
            ),
        )
        chapter_id = cursor.lastrowid

        for chunk in chunks:
            await conn.execute(
                """
                INSERT INTO chunks
                    (chapter_id, chunk_index, content, token_estimate, embedding_blob)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    chapter_id,
                    chunk["chunk_index"],
                    chunk["content"],
                    chunk["token_estimate"],
                    chunk["embedding_blob"],
                ),
            )

        await conn.commit()
        row_cursor = await conn.execute(
            "SELECT * FROM chapters WHERE id = ?",
            (chapter_id,),
        )
        row = await row_cursor.fetchone()
        return _deserialize_chapter(row, chunk_count=len(chunks))
    finally:
        await conn.close()


async def list_chapters_for_book(
    book_id: int,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return all chapters for a book with their chunk counts."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            """
            SELECT c.*, COUNT(ch.id) AS chunk_count
            FROM chapters c
            LEFT JOIN chunks ch ON ch.chapter_id = c.id
            WHERE c.book_id = ?
            GROUP BY c.id
            ORDER BY c.chapter_index ASC, c.id ASC
            """,
            (book_id,),
        )
        rows = await cursor.fetchall()
        return [
            _deserialize_chapter(row, chunk_count=int(row["chunk_count"] or 0))
            for row in rows
        ]
    finally:
        await conn.close()


async def get_chapter_chunks(
    chapter_id: int,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return ordered chunks (including raw embedding_blob bytes) for a chapter."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            "SELECT * FROM chunks WHERE chapter_id = ? ORDER BY chunk_index ASC",
            (chapter_id,),
        )
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        await conn.close()


async def get_chapter_markdown(
    chapter_id: int,
    db_path: str | Path | None = None,
) -> str:
    """Return stored Markdown text for a chapter (used to backfill terms/idioms)."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            "SELECT markdown_content FROM chapters WHERE id = ?",
            (chapter_id,),
        )
        row = await cursor.fetchone()
        return str(row["markdown_content"] or "") if row else ""
    finally:
        await conn.close()


async def update_chapter_terms(
    chapter_id: int,
    keyterms: list[str],
    idioms: list[str],
    db_path: str | Path | None = None,
) -> None:
    """Persist extracted keyterms and idioms back onto an existing chapter."""
    conn = await get_connection(db_path)
    try:
        await conn.execute(
            "UPDATE chapters SET keyterms_json = ?, idioms_json = ? WHERE id = ?",
            (
                json.dumps(keyterms, ensure_ascii=False),
                json.dumps(idioms, ensure_ascii=False),
                chapter_id,
            ),
        )
        await conn.commit()
    finally:
        await conn.close()


async def get_chapter_by_id(
    chapter_id: int,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Fetch a single chapter by primary key with its chunk count."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            """
            SELECT c.*, COUNT(ch.id) AS chunk_count
            FROM chapters c
            LEFT JOIN chunks ch ON ch.chapter_id = c.id
            WHERE c.id = ?
            GROUP BY c.id
            """,
            (chapter_id,),
        )
        row = await cursor.fetchone()
        if not row:
            return None
        return _deserialize_chapter(row, chunk_count=int(row["chunk_count"] or 0))
    finally:
        await conn.close()


# ---------------------------------------------------------------------------
# Reading sessions & book memory helpers (Features 3 & 4)
# ---------------------------------------------------------------------------

def _deserialize_session(row: aiosqlite.Row) -> dict[str, Any]:
    data = dict(row)
    try:
        matched_keyterms = json.loads(data.get("matched_keyterms_json") or "[]")
    except json.JSONDecodeError:
        matched_keyterms = []
    return {
        "id": data["id"],
        "book_id": data["book_id"],
        "chapter_id": data.get("chapter_id"),
        "transcript": data.get("transcript") or "",
        "matched_keyterms": matched_keyterms,
        "routed_action": data.get("routed_action") or "",
        "top_probability": data.get("top_probability"),
        "comprehension_score": data.get("comprehension_score"),
        "factual_misconception_prob": data.get("factual_misconception_prob"),
        "missed_causal_link_prob": data.get("missed_causal_link_prob"),
        "created_at": data.get("started_at") or "",
    }


async def create_reading_session(
    *,
    book_id: int,
    chapter_id: int | None,
    transcript: str,
    matched_keyterms: list[str],
    prism_raw: dict[str, Any],
    routed_action: str,
    top_probability: float | None,
    comprehension_score: float | None,
    factual_misconception_prob: float | None,
    missed_causal_link_prob: float | None,
    mastery_score: float | None = None,
    user_id: int | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Persist one evaluated spoken recall session using parameterized SQL."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            """
            INSERT INTO reading_sessions
                (user_id, book_id, chapter_id, mastery_score, transcript, matched_keyterms_json,
                 prism_raw_json, routed_action, top_probability, comprehension_score,
                 factual_misconception_prob, missed_causal_link_prob)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                book_id,
                chapter_id,
                mastery_score,
                transcript,
                json.dumps(matched_keyterms, ensure_ascii=False),
                json.dumps(prism_raw, ensure_ascii=False),
                routed_action,
                top_probability,
                comprehension_score,
                factual_misconception_prob,
                missed_causal_link_prob,
            ),
        )
        await conn.commit()
        row_cursor = await conn.execute(
            "SELECT * FROM reading_sessions WHERE id = ?",
            (cursor.lastrowid,),
        )
        row = await row_cursor.fetchone()
        return _deserialize_session(row)
    finally:
        await conn.close()


async def list_sessions_for_book(
    book_id: int,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return recall sessions for a book ordered from newest to oldest."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            "SELECT * FROM reading_sessions WHERE book_id = ? ORDER BY id DESC",
            (book_id,),
        )
        rows = await cursor.fetchall()
        return [_deserialize_session(row) for row in rows]
    finally:
        await conn.close()


async def update_book_memory(
    book_id: int,
    rolling_summary: str,
    mastery_pct: float,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Update whole-book rolling summary and mastery percentage after recall."""
    conn = await get_connection(db_path)
    try:
        await conn.execute(
            """
            UPDATE books
            SET rolling_summary = ?, mastery_pct = ?
            WHERE id = ?
            """,
            (rolling_summary, round(float(mastery_pct), 2), book_id),
        )
        await conn.commit()
        cursor = await conn.execute("SELECT * FROM books WHERE id = ?", (book_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None
    finally:
        await conn.close()


async def get_latest_session_for_book(
    book_id: int,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Fetch the most recent spoken recall session for a book, or None."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            "SELECT * FROM reading_sessions WHERE book_id = ? ORDER BY id DESC LIMIT 1",
            (book_id,),
        )
        row = await cursor.fetchone()
        return _deserialize_session(row) if row else None
    finally:
        await conn.close()


# ---------------------------------------------------------------------------
# Glossary cache helpers (Feature 6)
# ---------------------------------------------------------------------------

async def get_cached_glossary(
    chapter_id: int,
    target_language: str,
    mode: str,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return cached Mayura micro-bridge translations for a chapter, language, and mode."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            """
            SELECT phrase, translation, mode
            FROM glossary_cache
            WHERE chapter_id = ? AND target_language = ? AND mode = ?
            ORDER BY id ASC
            """,
            (chapter_id, target_language, mode),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
    finally:
        await conn.close()


async def save_glossary_entries(
    chapter_id: int,
    target_language: str,
    mode: str,
    entries: list[dict[str, Any]],
    user_id: int | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Upsert glossary micro-bridge entries into SQLite cache and return them."""
    if not entries:
        return []
    conn = await get_connection(db_path)
    try:
        for entry in entries:
            await conn.execute(
                """
                INSERT INTO glossary_cache (user_id, chapter_id, target_language, mode, phrase, translation)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(chapter_id, target_language, mode, phrase)
                DO UPDATE SET translation = excluded.translation
                """,
                (
                    user_id,
                    chapter_id,
                    target_language,
                    mode,
                    entry["phrase"],
                    entry["translation"],
                ),
            )
        await conn.commit()
        cursor = await conn.execute(
            """
            SELECT phrase, translation, mode
            FROM glossary_cache
            WHERE chapter_id = ? AND target_language = ? AND mode = ?
            ORDER BY id ASC
            """,
            (chapter_id, target_language, mode),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
    finally:
        await conn.close()


# ---------------------------------------------------------------------------
# Telemetry snapshot helper (Feature 8)
# ---------------------------------------------------------------------------

async def get_telemetry_snapshot(
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Return all api_usage_log rows (newest first) plus SQLite cache row counts."""
    conn = await get_connection(db_path)
    try:
        log_cursor = await conn.execute(
            """
            SELECT id, service, model, status_code, latency_ms, error_message, created_at
            FROM api_usage_log
            ORDER BY id DESC
            """
        )
        logs = [dict(row) for row in await log_cursor.fetchall()]

        counts_cursor = await conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM books) AS books_count,
                (SELECT COUNT(*) FROM chapters) AS chapters_cached,
                (SELECT COUNT(*) FROM chunks) AS chunks_embedded,
                (SELECT COUNT(*) FROM glossary_cache) AS glossary_entries_cached,
                (SELECT COUNT(*) FROM reading_sessions) AS sessions_saved
            """
        )
        counts_row = await counts_cursor.fetchone()
        cache_stats = dict(counts_row) if counts_row else {
            "books_count": 0,
            "chapters_cached": 0,
            "chunks_embedded": 0,
            "glossary_entries_cached": 0,
            "sessions_saved": 0,
        }
        return {"logs": logs, "cache_stats": cache_stats}
    finally:
        await conn.close()


# ---------------------------------------------------------------------------
# Phase 2: Recap cache, audio cache, fair-use usage ledger & ingestion jobs
# ---------------------------------------------------------------------------

async def update_book_recap_cache(
    book_id: int,
    recap_hash: str,
    recap_text: str,
    db_path: str | Path | None = None,
) -> None:
    """Persist cached 45s recap script keyed by summary/session hash."""
    conn = await get_connection(db_path)
    try:
        await conn.execute(
            "UPDATE books SET recap_cache_hash = ?, recap_cache_text = ? WHERE id = ?",
            (recap_hash, recap_text, book_id),
        )
        await conn.commit()
    finally:
        await conn.close()


async def get_audio_cache(
    cache_key: str,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Look up a cached TTS audio record by content-addressed SHA-256 key."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            "SELECT * FROM audio_cache WHERE cache_key = ?",
            (cache_key,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None
    finally:
        await conn.close()


async def save_audio_cache(
    *,
    cache_key: str,
    language_code: str,
    voice_id: str,
    storage_key: str,
    byte_size: int,
    db_path: str | Path | None = None,
) -> None:
    """Record a cached TTS audio object idempotently."""
    conn = await get_connection(db_path)
    try:
        await conn.execute(
            """
            INSERT INTO audio_cache (cache_key, language_code, voice_id, storage_key, byte_size)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                storage_key = excluded.storage_key,
                byte_size = excluded.byte_size
            """,
            (cache_key, language_code, voice_id, storage_key, byte_size),
        )
        await conn.commit()
    finally:
        await conn.close()


async def get_daily_usage(
    *,
    user_id: int,
    usage_date: str,
    resource: str,
    db_path: str | Path | None = None,
) -> int:
    """Return total consumed quota units for a user on a given UTC day."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            """
            SELECT COALESCE(SUM(units), 0) AS total
            FROM usage_ledger
            WHERE user_id = ? AND usage_date = ? AND resource = ?
            """,
            (user_id, usage_date, resource),
        )
        row = await cursor.fetchone()
        return int(row["total"] or 0) if row else 0
    finally:
        await conn.close()


async def record_usage(
    *,
    user_id: int,
    usage_date: str,
    resource: str,
    units: int,
    db_path: str | Path | None = None,
) -> None:
    """Append one quota consumption entry to usage_ledger."""
    conn = await get_connection(db_path)
    try:
        await conn.execute(
            """
            INSERT INTO usage_ledger (user_id, usage_date, resource, units)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, usage_date, resource, int(units)),
        )
        await conn.commit()
    finally:
        await conn.close()


async def create_ingestion_job(
    *,
    job_id: str,
    user_id: int,
    book_id: int,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Create a queued async ingestion job record."""
    conn = await get_connection(db_path)
    try:
        await conn.execute(
            """
            INSERT INTO ingestion_jobs (id, user_id, book_id, status)
            VALUES (?, ?, ?, 'queued')
            """,
            (job_id, user_id, book_id),
        )
        await conn.commit()
        cursor = await conn.execute("SELECT * FROM ingestion_jobs WHERE id = ?", (job_id,))
        return dict(await cursor.fetchone())
    finally:
        await conn.close()


async def update_ingestion_job(
    *,
    job_id: str,
    status: str,
    chapter_id: int | None = None,
    error_message: str | None = None,
    db_path: str | Path | None = None,
) -> None:
    """Update status/result of an async ingestion job."""
    conn = await get_connection(db_path)
    try:
        await conn.execute(
            """
            UPDATE ingestion_jobs
            SET status = ?, chapter_id = COALESCE(?, chapter_id),
                error_message = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (status, chapter_id, error_message, job_id),
        )
        await conn.commit()
    finally:
        await conn.close()


async def get_ingestion_job(
    *,
    job_id: str,
    user_id: int,
    book_id: int,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Fetch a tenant-scoped ingestion job by ID."""
    conn = await get_connection(db_path)
    try:
        cursor = await conn.execute(
            """
            SELECT * FROM ingestion_jobs
            WHERE id = ? AND user_id = ? AND book_id = ?
            """,
            (job_id, user_id, book_id),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None
    finally:
        await conn.close()
