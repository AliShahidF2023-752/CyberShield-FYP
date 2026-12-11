"""RAG tenant isolation security test (M14, spec rule 1).

Dedicated isolation test: company A's question NEVER retrieves company B's
chunks, even with identical text and identical embeddings.
"""

import uuid
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models.company import Company
from app.models.department import Department
from app.models.document_embedding import DocumentEmbedding
from app.models.employee import Employee
from app.models.user_account import UserAccount
from app.rag.embeddings import hashed_embedding
from app.rag.ingest import ingest_document
from app.rag.retriever import Retriever

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def isolated_companies(session: AsyncSession):
    """Two companies with IDENTICAL KB content — worst-case isolation test."""
    # Clear N3 assessment personal rows first (FK to user_accounts).
    from sqlalchemy import text

    await session.execute(
        text(
            "TRUNCATE reassessment_schedules, assessment_results, "
            "attempt_answers, assessment_attempts CASCADE"
        )
    )
    for model in (DocumentEmbedding, UserAccount, Employee, Department, Company):
        await session.execute(model.__table__.delete())
    await session.commit()

    companies = []
    for name, slug in [("Isolation Corp A", "iso-a"), ("Isolation Corp B", "iso-b")]:
        company = Company(name=name, slug=slug, country="PK", timezone="Asia/Karachi")
        session.add(company)
        await session.flush()

        dept = Department(company_id=company.id, name="Security", active=True)
        session.add(dept)
        await session.flush()

        companies.append((company, dept))

    await session.commit()
    return companies


class TestRAGIsolation:
    """Spec rule 1: every query goes through tenant-scoped paths."""

    @pytest.mark.asyncio
    async def test_identical_embeddings_never_cross_retrieved(self, isolated_companies, session):
        """
        Both companies ingest IDENTICAL text with IDENTICAL embeddings.
        Retrieval for A must return ONLY A's rows.
        """
        from pathlib import Path

        doc = Path("/tmp/isolation_shared.md")
        doc.write_text(
            "# Confidential Policy\n\n"
            "This document contains secret information unique to each org.\n"
            "Employee data must never be shared between organisations.\n"
        )

        # Ingest identical doc for both companies (same hashed embeddings)
        with patch("app.rag.embeddings.embed_text") as mock_embed:
            mock_embed.return_value = (hashed_embedding("identical"), True)

            for company, _ in isolated_companies:
                await ingest_document(session, company.id, doc, "policy")
            await session.commit()

        # Verify both have identical embeddings
        all_embeddings = (await session.execute(select(DocumentEmbedding))).scalars().all()
        assert len(all_embeddings) >= 2

        # Two distinct document_ids (uuid5 of company:path — different per company)
        doc_ids = {e.document_id for e in all_embeddings}
        assert len(doc_ids) == 2, "Each company should have its own document_id"

        # Retrieve for company A
        retriever = Retriever(session)
        chunks_a = await retriever.retrieve(isolated_companies[0][0].id, "secret information")

        # Every returned chunk must belong to company A
        for chunk in chunks_a:
            row = (
                await session.execute(
                    select(DocumentEmbedding).where(
                        DocumentEmbedding.content == chunk.content,
                        DocumentEmbedding.document_id == uuid.UUID(chunk.document_id),
                    )
                )
            ).fetchone()
            assert row is not None
            assert row.DocumentEmbedding.company_id == isolated_companies[0][0].id, (
                f"CROSS-TENANT LEAK: chunk from company "
                f"{row.DocumentEmbedding.company_id} retrieved for "
                f"{isolated_companies[0][0].id}"
            )

    @pytest.mark.asyncio
    async def test_company_b_retrieval_excludes_a(self, isolated_companies, session):
        """Reverse direction: B's retrieval never includes A's chunks."""
        from pathlib import Path

        doc = Path("/tmp/isolation_shared2.md")
        doc.write_text("# Shared Training\n\nCommon training content for both orgs.\n")

        with patch("app.rag.embeddings.embed_text") as mock_embed:
            mock_embed.return_value = (hashed_embedding("shared"), True)

            for company, _ in isolated_companies:
                await ingest_document(session, company.id, doc, "training")
            await session.commit()

        retriever = Retriever(session)
        chunks_b = await retriever.retrieve(isolated_companies[1][0].id, "training content")

        company_b_id = isolated_companies[1][0].id
        for chunk in chunks_b:
            row = (
                await session.execute(
                    select(DocumentEmbedding).where(
                        DocumentEmbedding.document_id == uuid.UUID(chunk.document_id),
                    )
                )
            ).fetchone()
            assert row is not None
            assert row.DocumentEmbedding.company_id == company_b_id

    @pytest.mark.asyncio
    async def test_deleted_company_data_invisible(self, isolated_companies, session):
        """After deleting A's embeddings, A retrieves nothing."""
        from pathlib import Path

        from sqlalchemy import delete

        company_a, _ = isolated_companies[0]
        doc = Path("/tmp/isolation_delete.md")
        doc.write_text("# Temp Doc\n\nTemporary content.\n")

        with patch("app.rag.embeddings.embed_text") as mock_embed:
            mock_embed.return_value = (hashed_embedding("temp"), True)
            await ingest_document(session, company_a.id, doc, "policy")
            await session.commit()

        # Delete A's data
        await session.execute(
            delete(DocumentEmbedding).where(DocumentEmbedding.company_id == company_a.id)
        )
        await session.commit()

        retriever = Retriever(session)
        chunks = await retriever.retrieve(company_a.id, "temporary content")
        assert len(chunks) == 0
