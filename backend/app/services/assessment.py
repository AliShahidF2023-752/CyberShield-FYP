"""Assessment service (direction update N3 — Part 5.2).

Server-side scoring only: the client never receives the answer key. Selects
questions per an assessment's rules, records an append-only attempt + answers,
computes a score and per-dimension breakdown, and updates item statistics.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import (
    AssessmentAttempt,
    AssessmentDefinition,
    AssessmentResult,
    AttemptAnswer,
    QuestionBank,
    QuestionForm,
    QuestionStatus,
    ReassessmentSchedule,
)
from app.models.twin import TWIN_DIMENSIONS, EvidenceSource
from app.services.evidence import EvidenceService


class AssessmentError(Exception):
    """Raised when an assessment operation cannot be completed."""


async def get_assessment(session: AsyncSession, slug: str) -> AssessmentDefinition:
    result = await session.execute(
        select(AssessmentDefinition).where(
            AssessmentDefinition.slug == slug,
            AssessmentDefinition.active.is_(True),
        )
    )
    definition = result.scalar_one_or_none()
    if definition is None:
        raise AssessmentError("Assessment not found")
    return definition


async def select_questions(
    session: AsyncSession, definition: AssessmentDefinition, form: QuestionForm
) -> list[QuestionBank]:
    """Pick questions per the definition's selection rules, for the given form.

    Rules: {"per_dimension": N} selects N questions per twin dimension (preferring
    the requested form, falling back to NONE). Used by the baseline assessment.
    """
    rules = definition.question_selection_rules_json or {}
    per_dimension = int(rules.get("per_dimension", 0))
    # Topic exams (spec 5.2): a fixed list of dimensions, `per_dimension` each.
    dimensions_rule = rules.get("dimensions") or []

    base = select(QuestionBank).where(
        QuestionBank.active.is_(True),
        QuestionBank.status == QuestionStatus.REVIEWED,
    )

    if dimensions_rule:
        picked: list[QuestionBank] = []
        chosen_ids = set()
        for dimension in dimensions_rule:
            chosen_for_dim = []
            candidates = (form, QuestionForm.NONE, QuestionForm.A, QuestionForm.B)
            seen_forms = set()
            for preferred in candidates:
                if len(chosen_for_dim) >= per_dimension:
                    break
                if preferred in seen_forms:
                    continue
                seen_forms.add(preferred)
                q_result = await session.execute(
                    base.where(
                        QuestionBank.twin_dimension == dimension,
                        QuestionBank.form == preferred,
                    ).order_by(QuestionBank.id)
                )
                for row in q_result.scalars():
                    if row.id in chosen_ids:
                        continue
                    chosen_for_dim.append(row)
                    chosen_ids.add(row.id)
                    if len(chosen_for_dim) >= per_dimension:
                        break
            picked.extend(chosen_for_dim)
        return picked

    if per_dimension > 0 and definition.twin_dimensions_json:
        picked: list[QuestionBank] = []
        for dimension in definition.twin_dimensions_json:
            # Collect up to `per_dimension` questions for this dimension.
            # Prefer the requested form, then NONE, then A, then B; never repeat
            # a question id across the whole set.
            chosen_for_dim: list[QuestionBank] = []
            chosen_ids = {q.id for q in picked}
            candidates = (form, QuestionForm.NONE, QuestionForm.A, QuestionForm.B)
            seen_forms = set()
            for preferred in candidates:
                if len(chosen_for_dim) >= per_dimension:
                    break
                if preferred in seen_forms:
                    continue
                seen_forms.add(preferred)
                q_result = await session.execute(
                    base.where(
                        QuestionBank.twin_dimension == dimension,
                        QuestionBank.form == preferred,
                    ).order_by(QuestionBank.id)
                )
                for row in q_result.scalars():
                    if row.id in chosen_ids:
                        continue
                    chosen_for_dim.append(row)
                    chosen_ids.add(row.id)
                    if len(chosen_for_dim) >= per_dimension:
                        break
            picked.extend(chosen_for_dim)
        return picked

    # Fallback: up to 26 random-ish questions (deterministic by id order).
    result = await session.execute(base.order_by(QuestionBank.id).limit(26))
    return list(result.scalars())


async def start_attempt(
    session: AsyncSession,
    owner_user_id: uuid.UUID,
    definition: AssessmentDefinition,
    form: QuestionForm = QuestionForm.NONE,
    study_code: str | None = None,
) -> AssessmentAttempt:
    """Create an append-only attempt with a frozen question set."""
    questions = await select_questions(session, definition, form)
    if not questions:
        raise AssessmentError("No questions available for this assessment")

    attempt = AssessmentAttempt(
        id=uuid.uuid4(),
        owner_user_id=owner_user_id,
        assessment_id=definition.id,
        question_ids_json=[str(q.id) for q in questions],
        form=form,
        started_at=datetime.now(UTC),
        study_code=study_code,
    )
    session.add(attempt)
    await session.flush()
    return attempt


async def submit_attempt(
    session: AsyncSession,
    attempt: AssessmentAttempt,
    definition: AssessmentDefinition,
    answers: dict[str, object],
) -> AssessmentResult:
    """Score an attempt server-side. `answers` maps question_id -> chosen index(es).

    Records append-only answers, computes score + per-dimension breakdown, marks
    the best result, updates item statistics, and schedules reassessment.
    """
    question_ids = [uuid.UUID(qid) for qid in attempt.question_ids_json]
    result = await session.execute(select(QuestionBank).where(QuestionBank.id.in_(question_ids)))
    questions = {q.id: q for q in result.scalars()}

    now = datetime.now(UTC)
    correct_count = 0
    total_count = 0
    per_dimension: dict[str, dict[str, int]] = {}

    for qid in question_ids:
        question = questions.get(qid)
        if question is None:
            continue
        total_count += 1
        chosen = answers.get(str(qid))
        correct_index = (question.correct_json or {}).get("index")
        is_correct = _is_correct(chosen, correct_index, question.type.value)

        session.add(
            AttemptAnswer(
                id=uuid.uuid4(),
                attempt_id=attempt.id,
                question_id=qid,
                answer_json={"chosen": chosen},
                is_correct=is_correct,
                answered_at=now,
            )
        )

        # Item statistics.
        question.times_used += 1
        if is_correct:
            question.times_correct += 1

        if is_correct:
            correct_count += 1

        dim = question.twin_dimension or "general"
        bucket = per_dimension.setdefault(dim, {"correct": 0, "total": 0})
        bucket["total"] += 1
        if is_correct:
            bucket["correct"] += 1

    attempt.submitted_at = now

    score = int(round(100 * correct_count / total_count)) if total_count else 0
    passed = score >= definition.pass_mark if definition.pass_mark > 0 else True

    # Mark previous results for this user+assessment as not-best, then set this one.
    prev = await session.execute(
        select(AssessmentResult).where(
            AssessmentResult.owner_user_id == attempt.owner_user_id,
            AssessmentResult.assessment_id == definition.id,
        )
    )
    for old in prev.scalars():
        old.is_best = False

    result_row = AssessmentResult(
        id=uuid.uuid4(),
        owner_user_id=attempt.owner_user_id,
        attempt_id=attempt.id,
        assessment_id=definition.id,
        score=score,
        passed=passed,
        correct_count=correct_count,
        total_count=total_count,
        per_dimension_json=per_dimension,
        is_best=True,
        computed_at=now,
    )
    session.add(result_row)

    # Schedule the next periodic reassessment (default 90 days).
    schedule = await session.execute(
        select(ReassessmentSchedule).where(
            ReassessmentSchedule.owner_user_id == attempt.owner_user_id,
            ReassessmentSchedule.assessment_id == definition.id,
        )
    )
    sched_row = schedule.scalar_one_or_none()
    if sched_row is None:
        sched_row = ReassessmentSchedule(
            id=uuid.uuid4(),
            owner_user_id=attempt.owner_user_id,
            assessment_id=definition.id,
            interval_days=90,
        )
        session.add(sched_row)
    sched_row.last_completed_at = now
    from datetime import timedelta

    sched_row.due_at = now + timedelta(days=sched_row.interval_days)

    # Part 4.2/4.4: assessment_answer -> knowledge evidence per twin dimension.
    # Value reflects correctness (correct=high, incorrect=low); weight = 1.0 x
    # difficulty factor (0.8 easy / 1.0 medium / 1.2 hard). Single write path =
    # EvidenceService. Skip "general" (untagged) questions.
    evidence_service = EvidenceService(session)
    _DIFF_FACTOR = {1: 0.8, 2: 0.8, 3: 1.0, 4: 1.2, 5: 1.2}
    for qid in question_ids:
        question = questions.get(qid)
        if question is None:
            continue
        dim = question.twin_dimension
        if not dim or dim not in TWIN_DIMENSIONS:
            continue
        chosen = answers.get(str(qid))
        correct_index = (question.correct_json or {}).get("index")
        is_correct = _is_correct(chosen, correct_index, question.type.value)
        value = 90 if is_correct else 25
        weight = 1.0 * _DIFF_FACTOR.get(question.difficulty, 1.0)
        await evidence_service.record(
            attempt.owner_user_id,
            dim,
            EvidenceSource.ASSESSMENT_ANSWER,
            value,
            weight=weight,
            source_id=question.id,
            explanation=f"Assessment: {'correct' if is_correct else 'incorrect'} on a {dim.replace('_', ' ')} question",
            occurred_at=now,
            calc_meta={"attempt_id": str(attempt.id), "question_difficulty": question.difficulty},
        )

    await session.commit()
    return result_row


def _is_correct(chosen: object, correct_index: object, qtype: str) -> bool:
    """Compare a chosen answer to the key. Handles single and multi-select."""
    if correct_index is None:
        return False
    if qtype == "multi":
        chosen_set = set(chosen) if isinstance(chosen, list) else set()
        correct_set = set(correct_index) if isinstance(correct_index, list) else {correct_index}
        return chosen_set == correct_set
    return chosen == correct_index


async def get_results(session: AsyncSession, owner_user_id: uuid.UUID) -> list[AssessmentResult]:
    result = await session.execute(
        select(AssessmentResult)
        .where(AssessmentResult.owner_user_id == owner_user_id)
        .order_by(AssessmentResult.computed_at.desc())
    )
    return list(result.scalars())


async def item_statistics(session: AsyncSession) -> list[dict]:
    """Bank-wide item statistics (platform-level, no personal data)."""
    result = await session.execute(
        select(
            QuestionBank.id,
            QuestionBank.stem,
            QuestionBank.twin_dimension,
            QuestionBank.times_used,
            QuestionBank.times_correct,
        ).order_by(QuestionBank.times_used.desc())
    )
    stats = []
    for row in result.all():
        used = row.times_used or 0
        correct = row.times_correct or 0
        stats.append(
            {
                "question_id": str(row.id),
                "stem": row.stem[:80],
                "dimension": row.twin_dimension,
                "times_used": used,
                "times_correct": correct,
                "accuracy": round(100 * correct / used, 1) if used else None,
            }
        )
    return stats
