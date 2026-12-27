"""Document ingestion pipeline with SHA-256 caching and local vector memory."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from backend.db import database
from backend.services.chunker import (
    chunk_markdown,
    estimate_tokens,
    pack_embedding,
    sanitize_markdown,
)
from backend.services.sarvam_client import SarvamClientWrapper


def compute_source_sha256(files: list[tuple[str, bytes, str]]) -> str:
    """Compute a deterministic SHA-256 fingerprint across uploaded file(s).

    WHY: Hashing the raw bytes guarantees re-uploading the exact same PDF or
    photo set hits our SQLite cache and spends ₹0 on Sarvam APIs.
    """
    hasher = hashlib.sha256()
    for filename, content, _content_type in sorted(files, key=lambda f: f[0]):
        hasher.update(filename.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(content)
        hasher.update(b"\0")
    return hasher.hexdigest()


async def ingest_chapter_files(
    *,
    book_id: int,
    chapter_label: str,
    files: list[tuple[str, bytes, str]],
    language: str,
    sarvam_client: SarvamClientWrapper | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run the Feature 2 ingestion pipeline:

    1. SHA-256 check → instant ₹0 cache hit if already ingested.
    2. Document AI Parse (`output_format="md"`, `file` as list) → Markdown.
    3. Heading-aware Markdown chunking (~300–500 words).
    4. Sarvam 105B (`reasoning_effort="none"`) → keyterms + tricky idioms.
    5. EmbeddingGemma 2 (`POST /v2/embeddings`) → 768-dim float32 bytes.
    6. Persist chapter + chunks transactionally in SQLite.
    """
    source_sha256 = compute_source_sha256(files)

    existing = await database.get_chapter_by_sha256(source_sha256, db_path=db_path)
    if existing is not None:
        return {**existing, "cache_hit": True}

    client = sarvam_client if sarvam_client is not None else SarvamClientWrapper(db_path=str(db_path) if db_path else None)

    raw_markdown, page_count = await client.parse_document_to_markdown(
        files=files,
        language=language,
    )
    # WHY: Strip embedded base64 JPEG data URIs returned by Doc AI before storing,
    # extracting keyterms with sarvam-105b, or embedding with embeddinggemma-2.
    markdown = sanitize_markdown(raw_markdown)

    chunk_texts = chunk_markdown(markdown)
    if not chunk_texts:
        raise ValueError("Document AI returned empty text for the uploaded pages.")

    keyterms, idioms = await client.extract_keyterms_and_idioms(
        markdown_text=markdown,
        language=language,
    )

    embeddings = await client.embed_texts(texts=chunk_texts, is_query=False)
    if len(embeddings) != len(chunk_texts):
        raise RuntimeError(
            f"Embedding count mismatch: expected {len(chunk_texts)}, got {len(embeddings)}."
        )

    chunk_records = [
        {
            "chunk_index": idx,
            "content": text,
            "token_estimate": estimate_tokens(text),
            "embedding_blob": pack_embedding(vec),
        }
        for idx, (text, vec) in enumerate(zip(chunk_texts, embeddings))
    ]

    saved = await database.save_chapter_with_chunks(
        book_id=book_id,
        title=chapter_label.strip(),
        source_sha256=source_sha256,
        markdown_content=markdown,
        page_count=page_count,
        keyterms=keyterms,
        idioms=idioms,
        chunks=chunk_records,
        status="completed",
        db_path=db_path,
    )
    return {**saved, "cache_hit": False}
