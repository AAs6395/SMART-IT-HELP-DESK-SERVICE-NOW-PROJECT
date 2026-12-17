"""
rag/chunker.py
--------------
Text chunking utilities with overlap and metadata preservation for KB ingestion.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TextChunk:
    chunk_index: int
    text: str
    token_count: int
    metadata: dict[str, Any] = field(default_factory=dict)


def chunk_document(
    text: str,
    chunk_size_words: int = 110,
    overlap_words: int = 25,
    base_metadata: dict[str, Any] | None = None,
) -> list[TextChunk]:
    """Split a document into overlapping word-bounded chunks while preserving metadata."""
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return []

    words = cleaned.split(" ")
    if len(words) <= chunk_size_words:
        return [
            TextChunk(
                chunk_index=0,
                text=cleaned,
                token_count=len(words),
                metadata=dict(base_metadata or {}),
            )
        ]

    chunks: list[TextChunk] = []
    step = max(1, chunk_size_words - overlap_words)
    idx = 0
    chunk_num = 0
    while idx < len(words):
        window = words[idx : idx + chunk_size_words]
        chunk_text = " ".join(window)
        chunks.append(
            TextChunk(
                chunk_index=chunk_num,
                text=chunk_text,
                token_count=len(window),
                metadata={**(base_metadata or {}), "chunk_index": chunk_num},
            )
        )
        if idx + chunk_size_words >= len(words):
            break
        idx += step
        chunk_num += 1

    return chunks
