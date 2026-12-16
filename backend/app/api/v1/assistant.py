"""Assistant API routes (M14, W-23).

POST /assistant/chat — ask a question, get cited answer.
POST /assistant/ingest — admin: ingest KB documents.
"""

import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1.auth import limiter
from app.core.db import get_session
from app.models.user_account import UserAccount
from app.rag.assistant import Assistant
from app.rag.ingest import ingest_directory

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/assistant", tags=["assistant"])

KB_DIR = Path(__file__).parent.parent.parent.parent / "data" / "kb"


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class Citation(BaseModel):
    index: int
    source: str
    document_type: str
    similarity: float


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    refused: bool
    sources_used: int


class IngestRequest(BaseModel):
    pass  # Admin-triggered, ingests the whole KB directory


@router.post("/chat", response_model=ChatResponse)
@limiter.limit("30/hour")
async def chat(
    request: Request,  # noqa: ARG001 — required by slowapi decorator
    body: ChatRequest = Body(),
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ChatResponse:
    """Ask the assistant a question (W-23)."""
    assistant = Assistant(db)
    result = await assistant.answer(
        company_id=user.company_id or uuid.UUID(int=0),
        question=body.question,
    )

    return ChatResponse(
        answer=result.answer,
        citations=[Citation(**c) for c in result.citations],
        refused=result.refused,
        sources_used=result.sources_used,
    )


@router.post("/ingest")
async def ingest_kb(
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Admin: ingest KB documents for the user's company."""
    if user.role != "company_admin":
        raise HTTPException(status_code=403, detail="Admin only")

    if not KB_DIR.exists():
        raise HTTPException(status_code=404, detail="KB directory not found")

    results = await ingest_directory(db, user.company_id, KB_DIR)
    await db.commit()

    return {"status": "ingested", "results": results}
