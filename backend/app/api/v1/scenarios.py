"""Simulation Laboratory API (direction update N5 — Part 5.3).

PERSONAL scope: a user plays scenarios and sees their own sessions. The sandbox
renders fictional mocks inside CyberShield — nothing is sent outside, no real
brands. Decisions are append-only and feed the Twin via EvidenceService.

Endpoints:
- GET  /scenarios/categories            — categories + counts
- GET  /scenarios                       — list (filter by category)
- GET  /scenarios/adaptive              — adaptive next scenario for this user
- GET  /scenarios/{slug}                — scenario detail (premise, steps, no key)
- POST /scenarios/{slug}/start          — begin a session
- POST /scenarios/sessions/{id}/decision — record a decision (append-only)
- POST /scenarios/sessions/{id}/complete — evaluate, write twin evidence, debrief
- GET  /scenarios/me/sessions           — own sessions
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.scenario import ScenarioDefinition, ScenarioSession
from app.models.user_account import UserAccount
from app.services import scenario as scenario_service
from app.services import twin as twin_service
from app.services.scenario import ScenarioError

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


class CategoryOut(BaseModel):
    category: str
    count: int


class ScenarioSummary(BaseModel):
    id: uuid.UUID
    category: str
    channel: str
    title: str
    slug: str
    difficulty: int
    twin_dimensions: list


class ScenarioDetail(ScenarioSummary):
    premise: str
    steps: list
    indicators: list
    correct_action: str | None
    explanation: str | None


class SessionOut(BaseModel):
    session_id: uuid.UUID
    scenario_slug: str
    scenario_title: str
    context: str
    started_at: str


class DecisionRequest(BaseModel):
    step_index: int = 0
    decision_id: str
    classification: str = Field(pattern="^(safe|unsafe|partial)$")
    latency_ms: int | None = None
    indicators_caught: list[str] = Field(default_factory=list)


class DebriefOut(BaseModel):
    session_id: str
    scenario_slug: str
    outcome: dict
    explanation: str | None
    correct_action: str | None
    recommended_dimensions: list


def _summary(s: ScenarioDefinition) -> ScenarioSummary:
    return ScenarioSummary(
        id=s.id,
        category=s.category,
        channel=s.channel,
        title=s.title,
        slug=s.slug,
        difficulty=s.difficulty,
        twin_dimensions=s.twin_dimensions_json or [],
    )


@router.get("/categories", response_model=list[CategoryOut])
async def categories(
    session: AsyncSession = Depends(get_session),
    _user: UserAccount = Depends(get_current_user),
) -> list[CategoryOut]:
    return [CategoryOut(**c) for c in await scenario_service.list_categories(session)]


@router.get("", response_model=list[ScenarioSummary])
async def list_scenarios(
    category: str | None = None,
    session: AsyncSession = Depends(get_session),
    _user: UserAccount = Depends(get_current_user),
) -> list[ScenarioSummary]:
    rows = await scenario_service.list_scenarios(session, category)
    return [_summary(s) for s in rows]


@router.get("/adaptive", response_model=ScenarioSummary)
async def adaptive(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ScenarioSummary:
    profile = await twin_service.compute_twin(session, user.id)
    scenario = await scenario_service.select_adaptive(session, user.id, profile)
    if scenario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No scenario available")
    return _summary(scenario)


@router.get("/me/sessions", response_model=list[SessionOut])
async def my_sessions(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[SessionOut]:
    sessions = await scenario_service.personal_sessions(session, user.id)
    slug_by_id: dict[uuid.UUID, tuple[str, str]] = {}
    dr = await session.execute(select(ScenarioDefinition))
    for s in dr.scalars():
        slug_by_id[s.id] = (s.slug, s.title)
    out = []
    for sess in sessions:
        slug, title = slug_by_id.get(sess.scenario_id, ("", ""))
        out.append(
            SessionOut(
                session_id=sess.id,
                scenario_slug=slug,
                scenario_title=title,
                context=sess.context,
                started_at=sess.started_at.isoformat(),
            )
        )
    return out


@router.get("/{slug}", response_model=ScenarioDetail)
async def get_scenario(
    slug: str,
    session: AsyncSession = Depends(get_session),
    _user: UserAccount = Depends(get_current_user),
) -> ScenarioDetail:
    try:
        s = await scenario_service.get_scenario(session, slug)
    except ScenarioError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ScenarioDetail(
        id=s.id,
        category=s.category,
        channel=s.channel,
        title=s.title,
        slug=s.slug,
        difficulty=s.difficulty,
        twin_dimensions=s.twin_dimensions_json or [],
        premise=s.premise,
        steps=s.steps_json or [],
        indicators=s.indicators_json or [],
        correct_action=s.correct_action,
        explanation=s.explanation,
    )


@router.post("/{slug}/start", response_model=SessionOut)
async def start_scenario(
    slug: str,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> SessionOut:
    try:
        scenario = await scenario_service.get_scenario(session, slug)
        sess = await scenario_service.start_session(session, user.id, scenario)
        await session.commit()
    except ScenarioError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return SessionOut(
        session_id=sess.id,
        scenario_slug=scenario.slug,
        scenario_title=scenario.title,
        context=sess.context,
        started_at=sess.started_at.isoformat(),
    )


@router.post("/sessions/{session_id}/decision")
async def record_decision(
    session_id: str,
    body: DecisionRequest,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    result = await session.execute(
        select(ScenarioSession).where(ScenarioSession.id == uuid.UUID(session_id))
    )
    sess = result.scalar_one_or_none()
    if sess is None or sess.owner_user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if sess.completed_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Session already completed"
        )

    await scenario_service.record_decision(
        session,
        sess,
        user.id,
        body.step_index,
        body.decision_id,
        body.classification,
        body.latency_ms,
        body.indicators_caught,
    )
    await session.commit()
    return {"recorded": True, "session_id": session_id}


@router.post("/sessions/{session_id}/complete", response_model=DebriefOut)
async def complete_scenario(
    session_id: str,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> DebriefOut:
    result = await session.execute(
        select(ScenarioSession).where(ScenarioSession.id == uuid.UUID(session_id))
    )
    sess = result.scalar_one_or_none()
    if sess is None or sess.owner_user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if sess.completed_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already completed")

    sresult = await session.execute(
        select(ScenarioDefinition).where(ScenarioDefinition.id == sess.scenario_id)
    )
    scenario = sresult.scalar_one()

    debrief = await scenario_service.evaluate_and_complete(session, sess, scenario, user.id)
    await session.commit()
    return DebriefOut(**debrief)
