"""Token-link training routes (M11, UC-24; US-24 AC1).

Public routes — no sign-in required. Assignment token (hashed, like
tracking tokens) authorises access to lesson + quiz.
Routes: GET /t/{token} lesson, GET /t/{token}/quiz, POST /t/{token}/quiz.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC
from pathlib import Path
from typing import Any, cast

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.models.training import (
    AssignmentStatus,
    TrainingAssignment,
    TrainingModule,
    TrainingQuestion,
)
from app.services.training import QuizScoringService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["public-training"])

TEMPLATES_DIR = Path(__file__).parent.parent / "templates" / "public"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def render_template(name: str, context: dict[str, Any], **kwargs: Any) -> HTMLResponse:
    """Render a public training page using Starlette's current template API."""
    return cast(
        HTMLResponse,
        templates.TemplateResponse(
            request=cast(Request, context["request"]),
            name=name,
            context=context,
            **kwargs,
        ),
    )


def hash_assignment_token(raw_token: str) -> str:
    """SHA-256 hash of the raw assignment token."""
    return hashlib.sha256(raw_token.encode()).hexdigest()


async def validate_assignment_token(
    session: AsyncSession, token: str
) -> tuple[TrainingAssignment | None, TrainingModule | None, str | None]:
    """
    Validate an assignment token.

    Returns (assignment, module, error_reason).
    Token format: {prefix}.{raw} — prefix is first 8 chars of hash.
    """
    if "." not in token:
        return None, None, "invalid_format"

    prefix, raw = token.split(".", 1)
    token_hash = hash_assignment_token(raw)

    if len(prefix) != 8 or prefix != token_hash[:8]:
        return None, None, "invalid_prefix"

    # Lookup by prefix (stored in assignment_token_hash — first 8 chars)
    result = await session.execute(
        select(TrainingAssignment).where(TrainingAssignment.assignment_token_hash == token_hash)
    )
    assignment = result.scalar_one_or_none()

    if assignment is None:
        return None, None, "unknown_token"

    if assignment.status in (AssignmentStatus.COMPLETED, AssignmentStatus.QUEUED):
        return None, None, "already_completed"

    # Load module
    mod_result = await session.execute(
        select(TrainingModule).where(
            TrainingModule.id == assignment.module_id,
            TrainingModule.company_id == assignment.company_id,
        )
    )
    module = mod_result.scalar_one_or_none()

    return assignment, module, None


@router.get("/t/{token}", response_class=HTMLResponse)
async def lesson_page(
    token: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> HTMLResponse:
    """UC-24 AC1: token link works without sign-in."""
    assignment, module, error = await validate_assignment_token(session, token)

    if error or assignment is None or module is None:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    # Mark assignment as started
    if assignment.status == AssignmentStatus.ASSIGNED:
        assignment.status = AssignmentStatus.IN_PROGRESS
        from datetime import datetime

        assignment.started_at = datetime.now(UTC)
        await session.commit()

    # Load questions for the quiz preview (count only — no answers to client)
    q_result = await session.execute(
        select(TrainingQuestion).where(
            TrainingQuestion.module_id == module.id,
            TrainingQuestion.company_id == assignment.company_id,
        )
    )
    questions = list(q_result.scalars().all())

    return render_template(
        "lesson.html",
        {
            "request": request,
            "module": module,
            "assignment": assignment,
            "question_count": len(questions),
            "token": token,
        },
    )


@router.get("/t/{token}/quiz", response_class=HTMLResponse)
async def quiz_page(
    token: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> HTMLResponse:
    """Quiz page — questions WITHOUT correct answers (server scores)."""
    assignment, module, error = await validate_assignment_token(session, token)

    if error or assignment is None or module is None:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    # Users can open the quiz link directly without visiting the lesson page.
    # Persist the same started state for both entry paths.
    if assignment.status == AssignmentStatus.ASSIGNED:
        assignment.status = AssignmentStatus.IN_PROGRESS
        from datetime import datetime

        assignment.started_at = datetime.now(UTC)
        await session.commit()

    # Load questions — NEVER send correct answers to client
    q_result = await session.execute(
        select(TrainingQuestion)
        .where(
            TrainingQuestion.module_id == module.id,
            TrainingQuestion.company_id == assignment.company_id,
        )
        .order_by(TrainingQuestion.id.asc())
    )
    questions = list(q_result.scalars().all())

    # Build safe question payload (no correct_answer_json)
    safe_questions = [
        {
            "id": str(q.id),
            "type": q.question_type.value,
            "prompt": q.prompt,
            "options": q.options_json,
        }
        for q in questions
    ]

    return render_template(
        "quiz.html",
        {
            "request": request,
            "module": module,
            "assignment": assignment,
            "questions": safe_questions,
            "token": token,
            "passing_score": module.passing_score,
        },
    )


@router.post("/t/{token}/quiz")
async def quiz_submit(
    token: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> RedirectResponse:
    """
    UC-24: server scores answers. Client sends ONLY selected answers.

    SPEC: correct answers never leave the server.
    """
    assignment, module, error = await validate_assignment_token(session, token)

    if error or assignment is None or module is None:
        return RedirectResponse(url=f"/t/{token}", status_code=303)

    # Parse answers from form (only question_id → selected answer)
    form = await request.form()
    answers: dict[str, str | list[str]] = {}
    for key, value in form.items():
        if key.startswith("q_"):
            qid = key[2:]  # strip "q_" prefix
            answers[qid] = str(value)

    if not answers:
        return RedirectResponse(url=f"/t/{token}/quiz", status_code=303)

    # Score server-side
    service = QuizScoringService(session)
    result = await service.score_attempt(assignment.id, answers)

    # Record events (pass → training_completed + quiz_passed; fail → quiz_failed)
    from datetime import UTC, datetime

    from app.models.security_event import EventSource, EventType, SecurityEvent
    from app.services.risk_hook import on_event

    employee_id = assignment.employee_id
    now = datetime.now(UTC)

    # Get company_id from assignment
    if result["passed"]:
        for etype in (EventType.TRAINING_COMPLETED, EventType.QUIZ_PASSED):
            event = SecurityEvent(
                company_id=assignment.company_id,
                employee_id=employee_id,
                event_type=etype,
                event_source=EventSource.TRAINING_LINK,
                occurred_at=now,
            )
            session.add(event)
    else:
        event = SecurityEvent(
            company_id=assignment.company_id,
            employee_id=employee_id,
            event_type=EventType.QUIZ_FAILED,
            event_source=EventSource.TRAINING_LINK,
            occurred_at=now,
        )
        session.add(event)

    # Commit FIRST so the recalc task (which opens its own session) can see
    # the new events, then dispatch the risk hook.
    await session.commit()

    if result["passed"]:
        on_event(event)  # last event (QUIZ_PASSED)
    else:
        on_event(event)

    # Redirect to result page
    return RedirectResponse(
        url=f"/t/{token}/quiz/result?score={result['score']}&passed={str(result['passed']).lower()}",
        status_code=303,
    )


@router.get("/t/{token}/quiz/result", response_class=HTMLResponse)
async def quiz_result(
    token: str,
    request: Request,
    score: int = 0,
    passed: bool = False,
    session: AsyncSession = Depends(get_session),
) -> HTMLResponse:
    """Quiz result page with per-question explanations.

    Unlike the lesson/quiz pages, this page tolerates an already-completed
    assignment: scoring marks the assignment COMPLETED, so the success page
    reached immediately afterwards must still render (it is a read-only view
    of the attempt just made, not a re-attempt).
    """
    assignment, module, error = await _validate_token_allowing_completed(session, token)

    if error or assignment is None or module is None:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    return render_template(
        "quiz_result.html",
        {
            "request": request,
            "module": module,
            "assignment": assignment,
            "score": score,
            "passed": passed,
            "passing_score": module.passing_score,
            "token": token,
        },
    )


async def _validate_token_allowing_completed(
    session: AsyncSession, token: str
) -> tuple[TrainingAssignment | None, TrainingModule | None, str | None]:
    """Validate an assignment token, but allow COMPLETED status (result page)."""
    if "." not in token:
        return None, None, "invalid_format"

    prefix, raw = token.split(".", 1)
    token_hash = hash_assignment_token(raw)

    result = await session.execute(
        select(TrainingAssignment).where(TrainingAssignment.assignment_token_hash == token_hash)
    )
    assignment = result.scalar_one_or_none()

    if assignment is None:
        return None, None, "unknown_token"

    mod_result = await session.execute(
        select(TrainingModule).where(
            TrainingModule.id == assignment.module_id,
            TrainingModule.company_id == assignment.company_id,
        )
    )
    module = mod_result.scalar_one_or_none()

    return assignment, module, None
