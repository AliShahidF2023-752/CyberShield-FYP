"""Assessment API (direction update N3 — Part 5.2).

PERSONAL scope: a user starts an assessment, submits answers, and sees their own
results. The answer key never leaves the server (scoring is server-side). Item
statistics are platform-level aggregates only (no personal data).

Endpoints:
- GET  /assessments                        — list active assessment definitions
- GET  /assessments/{slug}                 — definition detail (no answers)
- POST /assessments/{slug}/start           — begin an attempt (frozen question set)
- POST /assessments/attempts/{id}/submit   — submit answers, get scored result
- GET  /assessments/me/results             — own results
- GET  /assessments/statistics             — platform item statistics (aggregates)
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.assessment import AssessmentDefinition, QuestionBank, QuestionForm
from app.models.user_account import UserAccount
from app.services import assessment as assessment_service
from app.services.assessment import AssessmentError

router = APIRouter(prefix="/assessments", tags=["assessments"])


# ── Schemas ────────────────────────────────────────────────────────────


class AssessmentSummary(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    type: str
    description: str
    time_limit_minutes: int | None
    pass_mark: int


class QuestionOut(BaseModel):
    """A question WITHOUT the correct answer."""

    id: uuid.UUID
    stem: str
    type: str
    options: list
    difficulty: int


class AttemptOut(BaseModel):
    attempt_id: uuid.UUID
    assessment_slug: str
    questions: list[QuestionOut]
    time_limit_minutes: int | None


class SubmitRequest(BaseModel):
    """question_id -> chosen index (int) or indices (list for multi)."""

    answers: dict[str, object] = Field(default_factory=dict)


class StartRequest(BaseModel):
    """Optional study-mode form selection (A or B); defaults to unscoped."""

    form: QuestionForm = QuestionForm.NONE


class ResultOut(BaseModel):
    attempt_id: uuid.UUID
    assessment_slug: str
    score: int
    passed: bool
    correct_count: int
    total_count: int
    per_dimension: dict
    is_best: bool


class ItemStatOut(BaseModel):
    question_id: str
    stem: str
    dimension: str | None
    times_used: int
    times_correct: int
    accuracy: float | None


# ── Helpers ────────────────────────────────────────────────────────────


def _summary(d: AssessmentDefinition) -> AssessmentSummary:
    return AssessmentSummary(
        id=d.id,
        name=d.name,
        slug=d.slug,
        type=d.type.value,
        description=d.description,
        time_limit_minutes=d.time_limit_minutes,
        pass_mark=d.pass_mark,
    )


# ── Catalogue ──────────────────────────────────────────────────────────


@router.get("", response_model=list[AssessmentSummary])
async def list_assessments(
    session: AsyncSession = Depends(get_session),
    _user: UserAccount = Depends(get_current_user),
) -> list[AssessmentSummary]:
    result = await session.execute(
        select(AssessmentDefinition)
        .where(AssessmentDefinition.active.is_(True))
        .order_by(AssessmentDefinition.name)
    )
    return [_summary(d) for d in result.scalars()]


# NOTE: static routes (/me/results, /statistics) are declared BEFORE /{slug}
# below so FastAPI does not capture "statistics"/"me" as a slug.


# ── Take an assessment ─────────────────────────────────────────────────


@router.post("/{slug}/start", response_model=AttemptOut)
async def start_assessment(
    slug: str,
    body: StartRequest | None = Body(default=None),
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> AttemptOut:
    try:
        definition = await assessment_service.get_assessment(session, slug)
        form = body.form if body is not None else QuestionForm.NONE
        attempt = await assessment_service.start_attempt(session, user.id, definition, form)
        # Load the frozen questions (without answers), preserving the frozen
        # randomised order chosen at attempt start.
        qids = [uuid.UUID(q) for q in attempt.question_ids_json]
        qresult = await session.execute(select(QuestionBank).where(QuestionBank.id.in_(qids)))
        by_id = {q.id: q for q in qresult.scalars()}
        questions = [by_id[qid] for qid in qids if qid in by_id]
        await session.commit()
    except AssessmentError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return AttemptOut(
        attempt_id=attempt.id,
        assessment_slug=slug,
        questions=[
            QuestionOut(
                id=q.id,
                stem=q.stem,
                type=q.type.value,
                options=q.options_json,
                difficulty=q.difficulty,
            )
            for q in questions
        ],
        time_limit_minutes=definition.time_limit_minutes,
    )


@router.post("/attempts/{attempt_id}/submit", response_model=ResultOut)
async def submit_assessment(
    attempt_id: str,
    body: SubmitRequest,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ResultOut:
    from app.models.assessment import AssessmentAttempt

    result = await session.execute(
        select(AssessmentAttempt).where(AssessmentAttempt.id == uuid.UUID(attempt_id))
    )
    attempt = result.scalar_one_or_none()
    if attempt is None or attempt.owner_user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attempt not found")
    if attempt.submitted_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already submitted")

    def_result = await session.execute(
        select(AssessmentDefinition).where(AssessmentDefinition.id == attempt.assessment_id)
    )
    definition = def_result.scalar_one()

    try:
        scored = await assessment_service.submit_attempt(session, attempt, definition, body.answers)
    except AssessmentError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return ResultOut(
        attempt_id=scored.attempt_id,
        assessment_slug=definition.slug,
        score=scored.score,
        passed=scored.passed,
        correct_count=scored.correct_count,
        total_count=scored.total_count,
        per_dimension=scored.per_dimension_json,
        is_best=scored.is_best,
    )


# ── Personal results + platform statistics ─────────────────────────────


@router.get("/me/results", response_model=list[ResultOut])
async def my_results(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[ResultOut]:
    results = await assessment_service.get_results(session, user.id)
    slug_by_id: dict[uuid.UUID, str] = {}
    dr = await session.execute(select(AssessmentDefinition))
    for d in dr.scalars():
        slug_by_id[d.id] = d.slug
    return [
        ResultOut(
            attempt_id=r.attempt_id,
            assessment_slug=slug_by_id.get(r.assessment_id, ""),
            score=r.score,
            passed=r.passed,
            correct_count=r.correct_count,
            total_count=r.total_count,
            per_dimension=r.per_dimension_json,
            is_best=r.is_best,
        )
        for r in results
    ]


@router.get("/statistics", response_model=list[ItemStatOut])
async def statistics(
    _user: UserAccount = Depends(get_current_user),
) -> list[ItemStatOut]:
    # Platform-level aggregates only; no session needed for the aggregate query
    # beyond reading the bank. Use a dedicated session.
    from app.core.db import async_session_factory

    async with async_session_factory() as session:
        stats = await assessment_service.item_statistics(session)
    return [ItemStatOut(**s) for s in stats]


# ── Definition detail (declared LAST so static routes win) ─────────────


@router.get("/{slug}", response_model=AssessmentSummary)
async def get_assessment(
    slug: str,
    session: AsyncSession = Depends(get_session),
    _user: UserAccount = Depends(get_current_user),
) -> AssessmentSummary:
    try:
        definition = await assessment_service.get_assessment(session, slug)
    except AssessmentError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _summary(definition)
