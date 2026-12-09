"""RAG retriever (M14) — top-k cosine similarity, company_id filtered.

pgvector <=> operator + WHERE company_id = :cid.
Cross-tenant test: company A question never retrieves B chunks.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.embeddings import embed_text

logger = logging.getLogger(__name__)

TOP_K = 5


@dataclass
class RetrievedChunk:
    """A retrieved KB chunk with its source metadata."""

    content: str
    document_id: str
    document_type: str
    chunk_index: int
    source: str
    similarity: float


class Retriever:
    """Tenant-scoped RAG retrieval."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def retrieve(
        self,
        company_id: uuid.UUID,
        query: str,
        top_k: int = TOP_K,
    ) -> list[RetrievedChunk]:
        """
        Retrieve the top-k most similar chunks for a query.

        STRICTLY filtered by company_id — cross-tenant isolation.
        """
        # Embed the query
        query_vector, fallback = await embed_text(query)
        if fallback:
            logger.debug("Query embedding used fallback path")

        # Cosine similarity search via pgvector <=> operator
        # Using the raw SQL operator through SQLAlchemy
        from sqlalchemy import text

        sql = text(
            """
            SELECT id, document_id, document_type, chunk_index, content,
                   metadata_json,
                   1 - (embedding <=> CAST(:query_vector AS vector)) AS similarity
            FROM document_embeddings
            WHERE company_id = :company_id
            ORDER BY embedding <=> CAST(:query_vector AS vector)
            LIMIT :top_k
            """
        )

        result = await self.session.execute(
            sql,
            {
                "query_vector": str(query_vector),
                "company_id": str(company_id),
                "top_k": top_k,
            },
        )
        rows = result.fetchall()

        chunks: list[RetrievedChunk] = []
        for row in rows:
            metadata = row.metadata_json or {}
            chunks.append(
                RetrievedChunk(
                    content=row.content,
                    document_id=str(row.document_id),
                    document_type=row.document_type,
                    chunk_index=row.chunk_index,
                    source=metadata.get("filename", "unknown"),
                    similarity=float(row.similarity),
                )
            )

        logger.debug(
            "Retrieved %d chunks for company %s (query: %.50s...)",
            len(chunks),
            company_id,
            query,
        )
        return chunks
