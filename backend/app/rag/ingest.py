"""KB ingestion (M14) — chunk → embed → store with company_id.

Chunks ~800 tokens with 100 overlap. Idempotent: re-ingesting the same
document replaces its chunks (no duplicates).
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_embedding import DocumentEmbedding
from app.rag.embeddings import embed_text

logger = logging.getLogger(__name__)

# Chunking constants (spec M14 contract)
CHUNK_TOKENS = 800
CHUNK_OVERLAP = 100
# Approximate: 1 token ≈ 4 chars
CHUNK_CHARS = CHUNK_TOKENS * 4
OVERLAP_CHARS = CHUNK_OVERLAP * 4


def chunk_text(text: str) -> list[str]:
    """
    Split text into ~800-token chunks with 100-token overlap.

    Splits on paragraph boundaries where possible.
    """
    if not text.strip():
        return []

    chunks: list[str] = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + CHUNK_CHARS, text_len)

        # Try to break at a paragraph boundary near the end
        if end < text_len:
            # Look for double-newline near the end (within last 20%)
            search_start = end - CHUNK_CHARS // 5
            paragraph_break = text.rfind("\n\n", search_start, end)
            if paragraph_break != -1:
                end = paragraph_break + 2

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= text_len:
            break

        # Next chunk starts overlap_chars before this chunk's end
        start = end - OVERLAP_CHARS

    return chunks


async def ingest_document(
    session: AsyncSession,
    company_id: uuid.UUID,
    document_path: Path,
    document_type: str = "training",
) -> int:
    """
    Ingest a KB document: chunk → embed → store.

    Idempotent: existing chunks for this document_id are deleted first.
    Returns the number of chunks stored.
    """
    text = document_path.read_text(encoding="utf-8")
    chunks = chunk_text(text)

    if not chunks:
        logger.warning("Empty document: %s", document_path)
        return 0

    # Use a stable document_id derived from the path (idempotency)
    document_id = uuid.uuid5(uuid.NAMESPACE_URL, f"{company_id}:{document_path.name}")

    # Delete existing chunks (idempotent re-ingest)
    await session.execute(
        delete(DocumentEmbedding).where(
            DocumentEmbedding.document_id == document_id,
            DocumentEmbedding.company_id == company_id,
        )
    )

    stored = 0
    for i, chunk in enumerate(chunks):
        vector, fallback = await embed_text(chunk)

        embedding = DocumentEmbedding(
            company_id=company_id,
            document_id=document_id,
            document_type=document_type,
            chunk_index=i,
            content=chunk,
            embedding=vector,
            metadata_json={
                "source": str(document_path),
                "filename": document_path.name,
            },
            fallback_embedding=fallback,
        )
        session.add(embedding)
        stored += 1

    await session.flush()
    logger.info(
        "Ingested %s: %d chunks (company %s)",
        document_path.name,
        stored,
        company_id,
    )
    return stored


async def ingest_directory(
    session: AsyncSession,
    company_id: uuid.UUID,
    kb_dir: Path,
) -> dict[str, int]:
    """
    Ingest all .md files in a KB directory tree.

    Subdirectories map to document_type: policies/ → policy,
    training/ → training, faq/ → faq.
    """
    results: dict[str, int] = {}

    type_map = {"policies": "policy", "training": "training", "faq": "faq"}

    for subdir, doc_type in type_map.items():
        dir_path = kb_dir / subdir
        if not dir_path.exists():
            continue

        total = 0
        for md_file in sorted(dir_path.glob("*.md")):
            count = await ingest_document(session, company_id, md_file, doc_type)
            total += count

        results[doc_type] = total

    return results
