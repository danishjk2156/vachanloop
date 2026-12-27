"""Markdown chunking and float32 embedding helpers.

WHY: Uses Python's stdlib `struct` for packing/unpacking 768-dim float32 vectors
so chunk storage stays compact (~3 KB/chunk) without requiring extra heavy deps.
"""

from __future__ import annotations

import math
import re
import struct
from typing import Sequence

EMBEDDING_DIM = 768
HEADING_PATTERN = re.compile(r"(?m)^(?=#{1,6}\s+)")
DATA_URI_PATTERN = re.compile(r"!\[[^\]]*\]\(data:image/[^)]+\)", re.IGNORECASE)
HTML_DATA_URI_PATTERN = re.compile(r"<img[^>]+src=[\"']data:image/[^\"']+[\"'][^>]*>", re.IGNORECASE)
MAX_CHUNK_CHARS = 3500


def sanitize_markdown(markdown: str) -> str:
    """Remove embedded base64 data URIs that inflate token counts without text meaning."""
    cleaned = DATA_URI_PATTERN.sub("", markdown)
    cleaned = HTML_DATA_URI_PATTERN.sub("", cleaned)
    return cleaned.strip()


def _sanitize_markdown(markdown: str) -> str:
    return sanitize_markdown(markdown)


def _split_by_chars(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """Guarantee no chunk exceeds embedding token limits even with dense HTML/Indic text."""
    if len(text) <= max_chars:
        return [text]
    return [text[i : i + max_chars].strip() for i in range(0, len(text), max_chars) if text[i : i + max_chars].strip()]


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~1.3 tokens per whitespace-delimited word)."""
    return max(1, int(round(len(text.split()) * 1.3)))


def _split_long_block(text: str, target_words: int, max_words: int) -> list[str]:
    """Split an oversized section along paragraph boundaries into target-sized chunks."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current_parts: list[str] = []
    current_words = 0

    for para in paragraphs:
        para_words = len(para.split())
        if current_parts and current_words + para_words > max_words:
            chunks.append("\n\n".join(current_parts))
            current_parts = []
            current_words = 0

        if para_words > max_words:
            # Hard-split a single giant paragraph by words so embeddings stay well under limits.
            words = para.split()
            for i in range(0, len(words), target_words):
                chunks.append(" ".join(words[i : i + target_words]))
            continue

        current_parts.append(para)
        current_words += para_words
        if current_words >= target_words:
            chunks.append("\n\n".join(current_parts))
            current_parts = []
            current_words = 0

    if current_parts:
        chunks.append("\n\n".join(current_parts))
    return chunks


def chunk_markdown(
    markdown: str,
    *,
    target_words: int = 350,
    max_words: int = 500,
) -> list[str]:
    """Split chapter Markdown along headings into readable ~300–500 word chunks."""
    cleaned = _sanitize_markdown(markdown)
    if not cleaned:
        return []

    raw_sections = [s.strip() for s in HEADING_PATTERN.split(cleaned) if s.strip()]
    chunks: list[str] = []
    buffer_parts: list[str] = []
    buffer_words = 0

    for section in raw_sections:
        sec_words = len(section.split())

        if sec_words > max_words:
            if buffer_parts:
                chunks.append("\n\n".join(buffer_parts))
                buffer_parts = []
                buffer_words = 0
            chunks.extend(_split_long_block(section, target_words, max_words))
            continue

        if buffer_parts and buffer_words + sec_words > max_words:
            chunks.append("\n\n".join(buffer_parts))
            buffer_parts = [section]
            buffer_words = sec_words
            continue

        buffer_parts.append(section)
        buffer_words += sec_words
        if buffer_words >= target_words:
            chunks.append("\n\n".join(buffer_parts))
            buffer_parts = []
            buffer_words = 0

    if buffer_parts:
        chunks.append("\n\n".join(buffer_parts))

    # WHY: Dense HTML tables or Indic Unicode text can exceed 8,192 embedding tokens
    # even under 500 whitespace words, so enforce a hard character cap per chunk.
    bounded_chunks: list[str] = []
    for chunk in chunks:
        bounded_chunks.extend(_split_by_chars(chunk, MAX_CHUNK_CHARS))
    return bounded_chunks


def pack_embedding(vector: Sequence[float]) -> bytes:
    """Pack a sequence of floats into compact little-endian float32 bytes."""
    return struct.pack(f"<{len(vector)}f", *vector)


def unpack_embedding(blob: bytes) -> list[float]:
    """Unpack little-endian float32 bytes back into a Python list of floats."""
    if not blob:
        return []
    count = len(blob) // 4
    return list(struct.unpack(f"<{count}f", blob))


def dot_product(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute dot product (equal to cosine similarity for unit-length vectors)."""
    return sum(a * b for a, b in zip(vec_a, vec_b))


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute safe cosine similarity between two equal-length vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot_product(vec_a, vec_b) / (norm_a * norm_b)
