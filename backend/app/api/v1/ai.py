"""AI generation endpoint (M7, UC-14)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.llm.generator import EmailGenerator

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/generate-email")
async def generate_email(
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(
        lambda: {"company_id": str(uuid.uuid4()), "sub": str(uuid.uuid4()), "role": "team_manager"}
    ),
) -> dict:
    """
    UC-14: Generate a simulation email via local LLM.

    Body: {scenario_type, difficulty, department_name, extra_instructions}
    Returns: {success, subject, body_html, ..., fallback_used}
    """
    company_id = uuid.UUID(user["company_id"])
    generator = EmailGenerator(session, company_id)

    scenario_type = body.get("scenario_type", "malicious_link")
    difficulty = body.get("difficulty", 3)
    department_name = body.get("department_name", "All Departments")
    extra_instructions = body.get("extra_instructions", "")

    result = await generator.generate(
        scenario_type=scenario_type,
        difficulty=difficulty,
        department_name=department_name,
        extra_instructions=extra_instructions,
    )

    await session.commit()

    return {
        "success": result.success,
        "subject": result.subject,
        "body_html": result.body_html,
        "body_text": result.body_text,
        "display_link_text": result.display_link_text,
        "red_flags": result.red_flags,
        "educational_summary": result.educational_summary,
        "weakness_tags": result.weakness_tags,
        "fallback_used": result.fallback_used,
        "fallback_template_id": result.fallback_template_id,
        "error": result.error,
    }
