"""Document embeddings model — RAG knowledge base (pgvector)."""

import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class DocumentEmbedding(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """KB document chunks with 768-dim embeddings for RAG retrieval."""

    __tablename__ = "document_embeddings"

    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    document_type: Mapped[str] = mapped_column(
        Text, nullable=False
    )  # training, policy, template, faq
    chunk_index: Mapped[int] = mapped_column(nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list] = mapped_column(Vector(768), nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column(JSONB)
    fallback_embedding: Mapped[bool] = mapped_column(
        default=False
    )  # true when embed model unreachable
