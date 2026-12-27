"""Initial multi-tenant schema: users, books, chapters, chunks, sessions, caches, quotas, jobs.

Revision ID: 0001_initial_multitenant
Revises:
Create Date: 2026-12-27
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_multitenant"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("supabase_uid", sa.Text(), nullable=False, unique=True),
        sa.Column("email", sa.Text(), nullable=False, server_default=""),
        sa.Column("plan_tier", sa.Text(), nullable=False, server_default="free_beta"),
        sa.Column("created_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )

    op.create_table(
        "books",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("author", sa.Text(), nullable=False, server_default=""),
        sa.Column("preferred_language", sa.Text(), nullable=False, server_default="en-IN"),
        sa.Column("rolling_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("mastery_pct", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("created_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("idx_books_user_id", "books", ["user_id"])

    op.create_table(
        "chapters",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("book_id", sa.Integer(), sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("chapter_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source_sha256", sa.Text(), nullable=False, unique=True),
        sa.Column("markdown_content", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="completed"),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("keyterms_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("idioms_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("idx_chapters_book_id", "chapters", ["book_id"])
    op.create_index("idx_chapters_user_id", "chapters", ["user_id"])

    op.create_table(
        "chunks",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("chapters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_estimate", sa.Integer(), nullable=True),
        sa.Column("embedding_blob", sa.LargeBinary(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("idx_chunks_chapter_id", "chunks", ["chapter_id"])

    op.create_table(
        "reading_sessions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("book_id", sa.Integer(), sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("chapters.id", ondelete="SET NULL"), nullable=True),
        sa.Column("current_chunk_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("mastery_score", sa.Float(), nullable=True),
        sa.Column("transcript", sa.Text(), nullable=False, server_default=""),
        sa.Column("matched_keyterms_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("prism_raw_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("routed_action", sa.Text(), nullable=False, server_default=""),
        sa.Column("top_probability", sa.Float(), nullable=True),
        sa.Column("comprehension_score", sa.Float(), nullable=True),
        sa.Column("factual_misconception_prob", sa.Float(), nullable=True),
        sa.Column("missed_causal_link_prob", sa.Float(), nullable=True),
        sa.Column("started_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("idx_reading_sessions_book_id", "reading_sessions", ["book_id"])
    op.create_index("idx_reading_sessions_user_id", "reading_sessions", ["user_id"])

    op.create_table(
        "glossary_cache",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("chapters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_language", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False, server_default="code-mixed"),
        sa.Column("phrase", sa.Text(), nullable=False),
        sa.Column("translation", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("chapter_id", "target_language", "mode", "phrase", name="uq_glossary_cache_key"),
    )
    op.create_index("idx_glossary_cache_chapter_lang", "glossary_cache", ["chapter_id", "target_language"])

    op.create_table(
        "usage_ledger",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("usage_date", sa.Text(), nullable=False),
        sa.Column("resource", sa.Text(), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("idx_usage_ledger_user_date", "usage_ledger", ["user_id", "usage_date", "resource"])

    op.create_table(
        "audio_cache",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("cache_key", sa.Text(), nullable=False, unique=True),
        sa.Column("language_code", sa.Text(), nullable=False),
        sa.Column("voice_id", sa.Text(), nullable=False, server_default=""),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("book_id", sa.Integer(), sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("chapters.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="queued"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("idx_ingestion_jobs_user_book", "ingestion_jobs", ["user_id", "book_id"])

    op.create_table(
        "api_usage_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("service", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("input_units", sa.Integer(), nullable=True),
        sa.Column("output_units", sa.Integer(), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("idx_api_usage_log_created_at", "api_usage_log", ["created_at"])


def downgrade() -> None:
    op.drop_table("api_usage_log")
    op.drop_table("ingestion_jobs")
    op.drop_table("audio_cache")
    op.drop_table("usage_ledger")
    op.drop_table("glossary_cache")
    op.drop_table("reading_sessions")
    op.drop_table("chunks")
    op.drop_table("chapters")
    op.drop_table("books")
    op.drop_table("users")
