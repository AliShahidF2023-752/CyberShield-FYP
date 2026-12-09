"""Quiz scoring service (M11, UC-24).

Server-side scoring: client sends answers only, server compares against
correct_answer_json. Pass → training_completed + quiz_passed events.
Fail → quiz_failed event. Best score kept. Attempts append-only.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.training import (
    AssignmentStatus,
    TrainingAssignment,
    TrainingAttempt,
    TrainingModule,
    TrainingQuestion,
)


class QuizScoringService:
    """Score quiz attempts server-side."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def score_attempt(
        self,
        assignment_id: uuid.UUID,
        answers: dict[str, str | list[str]],
    ) -> dict:
        """
        Score a quiz attempt.

        answers: {question_id: selected_answer} — client sends ONLY this.
        Server fetches correct answers, scores, and records the attempt.

        Returns: {score, passed, total_questions, correct_count, results}
        """
        # Load assignment + module
        assignment = await self._get_assignment(assignment_id)
        if assignment is None:
            raise ValueError(f"Assignment {assignment_id} not found")

        module = await self._get_module(assignment.module_id)
        if module is None:
            raise ValueError(f"Module {assignment.module_id} not found")

        # Load questions
        questions = await self._get_questions(assignment.module_id)
        if not questions:
            raise ValueError(f"No questions found for module {assignment.module_id}")

        # Score: compare each answer
        results = []
        correct_count = 0
        for q in questions:
            qid = str(q.id)
            selected = answers.get(qid)
            correct = self._is_correct(q, selected)
            if correct:
                correct_count += 1
            results.append(
                {
                    "question_id": qid,
                    "correct": correct,
                    "explanation": q.explanation,
                }
            )

        # Score = percentage correct
        score = round((correct_count / len(questions)) * 100)
        passed = score >= module.passing_score

        now = datetime.now(UTC)

        # Record attempt (append-only)
        attempt = TrainingAttempt(
            company_id=assignment.company_id,
            assignment_id=assignment_id,
            employee_id=assignment.employee_id,
            score=score,
            passed=passed,
            answers_json={str(k): str(v) for k, v in answers.items()},
            started_at=now,  # Simplified: use completion time
            completed_at=now,
        )
        self.session.add(attempt)

        # Update assignment
        assignment.attempt_count += 1
        if assignment.best_score is None or score > assignment.best_score:
            assignment.best_score = score

        if passed:
            assignment.status = AssignmentStatus.COMPLETED
            assignment.completed_at = now
        else:
            # Fail: retry allowed, status stays in_progress
            assignment.status = AssignmentStatus.IN_PROGRESS
            assignment.started_at = assignment.started_at or now

        await self.session.flush()

        return {
            "score": score,
            "passed": passed,
            "total_questions": len(questions),
            "correct_count": correct_count,
            "passing_score": module.passing_score,
            "results": results,
            "attempt_number": assignment.attempt_count,
            "best_score": assignment.best_score,
        }

    def _is_correct(self, question: TrainingQuestion, selected: str | list[str] | None) -> bool:
        """Compare selected answer against correct_answer_json."""
        if selected is None:
            return False

        correct: dict = question.correct_answer_json
        if question.question_type.value == "multiple_choice":
            # correct_answer_json: {"answer": "option_text"} or {"answer_index": 0}
            if "answer" in correct:
                answer: str = str(correct["answer"])
                return str(selected) == answer
            if "answer_index" in correct:
                # selected is the option index as string
                try:
                    idx = int(str(selected))
                    return idx == int(correct["answer_index"])
                except (ValueError, TypeError):
                    return False
        elif question.question_type.value == "true_false":
            # correct_answer_json: {"answer": true/false}
            expected = str(correct.get("answer", "")).lower()
            return str(selected).lower() == expected

        return False

    async def _get_assignment(self, assignment_id: uuid.UUID) -> TrainingAssignment | None:
        result = await self.session.execute(
            select(TrainingAssignment).where(TrainingAssignment.id == assignment_id)
        )
        return result.scalar_one_or_none()

    async def _get_module(self, module_id: uuid.UUID) -> TrainingModule | None:
        result = await self.session.execute(
            select(TrainingModule).where(TrainingModule.id == module_id)
        )
        return result.scalar_one_or_none()

    async def _get_questions(self, module_id: uuid.UUID) -> list[TrainingQuestion]:
        result = await self.session.execute(
            select(TrainingQuestion)
            .where(TrainingQuestion.module_id == module_id)
            .order_by(TrainingQuestion.id.asc())
        )
        return list(result.scalars().all())
