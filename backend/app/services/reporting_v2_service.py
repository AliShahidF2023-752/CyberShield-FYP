"""Reporting V2 service (N13 — direction update Part 6.8).

Produces individual and organisation reports with the THREE exact sections
required by the spec:

  1. "Learning progress"
  2. "Simulated behaviour"
  3. "Independently verified technical findings"  (empty unless a verified source exists)

Every V2 report carries the 1.4 disclaimer:
  "Illustrative readiness index based on your training and practice.
   It is not a verified security rating."

The existing 8 report types are untouched (spec: "alongside the existing 8").
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import AssessmentAttempt
from app.models.company import Company
from app.models.department import Department
from app.models.employee import Employee
from app.models.identity import User
from app.models.training import AssignmentStatus, TrainingAssignment
from app.models.twin import (
    PERSONAL_ORIGIN,
    EvidenceSource,
    TwinEvidence,
    TwinSnapshot,
    org_origin,
)
from app.risk.constants import READINESS_DISCLAIMER, readiness_label

# The three exact section headings required by the spec (N13).
SECTION_LEARNING_PROGRESS = "Learning progress"
SECTION_SIMULATED_BEHAVIOUR = "Simulated behaviour"
SECTION_VERIFIED_FINDINGS = "Independently verified technical findings"


@dataclass
class V2Report:
    """A Reporting V2 payload: title + the three sections + disclaimer."""

    title: str
    report_type: str
    subject: str  # user name or organisation name
    generated_at: str
    disclaimer: str = READINESS_DISCLAIMER
    # learning_progress: list of {metric, value}
    learning_progress: list[dict] = field(default_factory=list)
    # simulated_behaviour: list of {metric, value}
    simulated_behaviour: list[dict] = field(default_factory=list)
    # verified_findings: list of {source, finding} — empty unless verified
    verified_findings: list[dict] = field(default_factory=list)
    # extra individual fields
    readiness_index: int | None = None
    readiness_label: str | None = None
    strengths: list[str] = field(default_factory=list)
    weaknesses: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    # org-only fields
    department_comparison: list[dict] = field(default_factory=list)


class ReportingV2Service:
    """Builds individual and organisation Reporting V2 payloads."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Individual report ─────────────────────────────────────────────

    async def individual_report(self, user_id: uuid.UUID) -> V2Report:
        """Individual readiness report (readiness profile, assessment results,
        strengths/weaknesses, learning progress, next steps, history)."""
        user = (
            await self.session.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        name = user.display_name if user else "Unknown"

        # Latest twin snapshot = readiness profile.
        snapshot = (
            await self.session.execute(
                select(TwinSnapshot)
                .where(
                    TwinSnapshot.owner_user_id == user_id,
                    TwinSnapshot.origin == PERSONAL_ORIGIN,
                )
                .order_by(TwinSnapshot.taken_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        readiness_index = snapshot.overall_index if snapshot else None
        readiness_lbl = readiness_label(readiness_index) if readiness_index is not None else None

        # Per-dimension scores for strengths/weaknesses.
        strengths: list[str] = []
        weaknesses: list[str] = []
        if snapshot and snapshot.per_dimension_json:
            dims = snapshot.per_dimension_json
            scored = [(d, v.get("score", 0)) for d, v in dims.items() if v.get("score") is not None]
            scored.sort(key=lambda x: x[1], reverse=True)
            strengths = [f"{d.replace('_', ' ')} ({s})" for d, s in scored[:3]]
            weaknesses = [f"{d.replace('_', ' ')} ({s})" for d, s in scored[-3:]]

        # ── Section 1: Learning progress ──
        learning_progress = await self._learning_progress(user_id)

        # ── Section 2: Simulated behaviour ──
        simulated_behaviour = await self._simulated_behaviour(user_id)

        # ── Section 3: Independently verified technical findings ──
        # Empty unless a verified source exists. We only populate from
        # deterministic, verified evidence (none in this build) — so it stays
        # empty, per the spec.
        verified_findings = await self._verified_findings(user_id)

        # Next steps (derived from weaknesses + outstanding training).
        next_steps = await self._next_steps(user_id, weaknesses)

        return V2Report(
            title="Individual Readiness Report",
            report_type="individual_v2",
            subject=name,
            generated_at=datetime.now(UTC).isoformat(),
            learning_progress=learning_progress,
            simulated_behaviour=simulated_behaviour,
            verified_findings=verified_findings,
            readiness_index=readiness_index,
            readiness_label=readiness_lbl,
            strengths=strengths,
            weaknesses=weaknesses,
            next_steps=next_steps,
        )

    async def _learning_progress(self, user_id: uuid.UUID) -> list[dict]:
        """Learning progress section: training completion + assessment attempts."""
        rows: list[dict] = []

        # Training assignments for this user (via employee link or user account).
        employee = (
            await self.session.execute(select(Employee).where(Employee.user_id == user_id))
        ).scalar_one_or_none()

        if employee:
            assignments = (
                (
                    await self.session.execute(
                        select(TrainingAssignment).where(
                            TrainingAssignment.employee_id == employee.id
                        )
                    )
                )
                .scalars()
                .all()
            )
            completed = sum(1 for a in assignments if a.status == AssignmentStatus.COMPLETED)
            rows.append({"metric": "Training assignments", "value": len(assignments)})
            rows.append({"metric": "Completed", "value": completed})
            rows.append(
                {
                    "metric": "Completion rate",
                    "value": f"{round(completed / len(assignments) * 100, 1)}%"
                    if assignments
                    else "N/A",
                }
            )

        # Assessment attempts.
        attempt_count = (
            await self.session.execute(
                select(func.count(AssessmentAttempt.id)).where(
                    AssessmentAttempt.owner_user_id == user_id
                )
            )
        ).scalar_one()
        rows.append({"metric": "Assessment attempts", "value": attempt_count})

        # Twin evidence counts by source (learning signals).
        evidence_count = (
            await self.session.execute(
                select(func.count(TwinEvidence.id)).where(
                    TwinEvidence.owner_user_id == user_id,
                    TwinEvidence.origin == PERSONAL_ORIGIN,
                    TwinEvidence.source_type.in_(
                        [EvidenceSource.LESSON_COMPLETE, EvidenceSource.ASSESSMENT_ANSWER]
                    ),
                )
            )
        ).scalar_one()
        rows.append({"metric": "Learning evidence items", "value": evidence_count})

        return rows

    async def _simulated_behaviour(self, user_id: uuid.UUID) -> list[dict]:
        """Simulated behaviour section: what the user did in simulations/campaigns."""
        rows: list[dict] = []

        # Campaign targets where this user is the target (via employee).
        employee = (
            await self.session.execute(select(Employee).where(Employee.user_id == user_id))
        ).scalar_one_or_none()

        if employee:
            from app.models.campaign_target import CampaignTarget

            targets = (
                (
                    await self.session.execute(
                        select(CampaignTarget).where(CampaignTarget.employee_id == employee.id)
                    )
                )
                .scalars()
                .all()
            )
            clicked = sum(1 for t in targets if t.first_clicked_at is not None)
            rows.append({"metric": "Simulation targets", "value": len(targets)})
            rows.append({"metric": "Clicked", "value": clicked})
            rows.append({"metric": "Did not click", "value": len(targets) - clicked})

        # Scenario practice evidence.
        scenario_evidence = (
            await self.session.execute(
                select(func.count(TwinEvidence.id)).where(
                    TwinEvidence.owner_user_id == user_id,
                    TwinEvidence.origin == PERSONAL_ORIGIN,
                    TwinEvidence.source_type.in_([EvidenceSource.SCENARIO_DECISION]),
                )
            )
        ).scalar_one()
        rows.append({"metric": "Practice scenarios completed", "value": scenario_evidence})

        return rows

    async def _verified_findings(self, user_id: uuid.UUID) -> list[dict]:  # noqa: ARG002
        """Independently verified technical findings.

        Empty unless a verified source exists. This build has no deterministic
        external verification source, so the section is intentionally empty
        (spec: "the last is empty unless a verified source exists").
        """
        return []

    async def _next_steps(self, user_id: uuid.UUID, weaknesses: list[str]) -> list[str]:
        """Recommended next steps (derived from weaknesses + outstanding training)."""
        steps: list[str] = []
        for w in weaknesses[:2]:
            dim = w.split(" (")[0]
            steps.append(f"Practise {dim} in the Simulation Laboratory.")
        employee = (
            await self.session.execute(select(Employee).where(Employee.user_id == user_id))
        ).scalar_one_or_none()
        if employee:
            outstanding = (
                await self.session.execute(
                    select(func.count(TrainingAssignment.id)).where(
                        TrainingAssignment.employee_id == employee.id,
                        TrainingAssignment.status != AssignmentStatus.COMPLETED,
                    )
                )
            ).scalar_one()
            if outstanding:
                steps.append(f"Complete {outstanding} outstanding training assignment(s).")
        if not steps:
            steps.append("Continue regular practice to maintain your readiness.")
        return steps

    # ── Organisation report ───────────────────────────────────────────

    async def organisation_report(self, company_id: uuid.UUID) -> V2Report:
        """Organisation readiness report (workforce readiness, department
        comparison, completion, simulation performance, common gaps, trends,
        recommended interventions)."""
        company = (
            await self.session.execute(select(Company).where(Company.id == company_id))
        ).scalar_one()

        # Workforce readiness: average twin index across org users.
        workforce_readiness = await self._workforce_readiness(company_id)

        # Department comparison.
        department_comparison = await self._department_comparison(company_id)

        # Completion (training).
        completion = await self._org_completion(company_id)

        # Simulation performance.
        simulation_performance = await self._org_simulation(company_id)

        # Common gaps (weakest dimensions).
        common_gaps = await self._org_common_gaps(company_id)

        # Recommended interventions (deterministic, from gaps).
        interventions = [
            f"Targeted training for {gap} (lowest-scoring dimension)." for gap in common_gaps[:3]
        ]

        learning_progress = completion
        simulated_behaviour = simulation_performance
        verified_findings: list[dict] = []  # empty unless verified source exists

        return V2Report(
            title="Organisation Readiness Report",
            report_type="organisation_v2",
            subject=company.name,
            generated_at=datetime.now(UTC).isoformat(),
            disclaimer=READINESS_DISCLAIMER,
            learning_progress=learning_progress,
            simulated_behaviour=simulated_behaviour,
            verified_findings=verified_findings,
            readiness_index=workforce_readiness.get("avg_readiness"),
            readiness_label=(
                readiness_label(workforce_readiness["avg_readiness"])
                if workforce_readiness.get("avg_readiness") is not None
                else None
            ),
            strengths=[],
            weaknesses=common_gaps,
            next_steps=interventions,
            department_comparison=department_comparison,
        )

    async def _workforce_readiness(self, company_id: uuid.UUID) -> dict:
        """Average readiness index across the org's users with twin snapshots."""
        # Org users = employees in the company.
        employees = (
            (await self.session.execute(select(Employee).where(Employee.company_id == company_id)))
            .scalars()
            .all()
        )
        indices: list[int] = []
        for emp in employees:
            snap = (
                await self.session.execute(
                    select(TwinSnapshot)
                    .where(
                        TwinSnapshot.owner_user_id == emp.user_id,
                        TwinSnapshot.origin == org_origin(company_id),
                    )
                    .order_by(TwinSnapshot.taken_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if snap:
                indices.append(snap.overall_index)
        avg = round(sum(indices) / len(indices), 1) if indices else None
        return {"avg_readiness": avg, "members_with_profile": len(indices), "total": len(employees)}

    async def _department_comparison(self, company_id: uuid.UUID) -> list[dict]:
        """Department-level average readiness (k-suppressed handled by caller if needed)."""
        departments = (
            (
                await self.session.execute(
                    select(Department).where(Department.company_id == company_id)
                )
            )
            .scalars()
            .all()
        )
        rows: list[dict] = []
        for dept in departments:
            employees = (
                (
                    await self.session.execute(
                        select(Employee).where(Employee.department_id == dept.id)
                    )
                )
                .scalars()
                .all()
            )
            indices = []
            for emp in employees:
                snap = (
                    await self.session.execute(
                        select(TwinSnapshot)
                        .where(
                            TwinSnapshot.owner_user_id == emp.user_id,
                            TwinSnapshot.origin == org_origin(company_id),
                        )
                        .order_by(TwinSnapshot.taken_at.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if snap:
                    indices.append(snap.overall_index)
            avg = round(sum(indices) / len(indices), 1) if indices else None
            rows.append(
                {
                    "department": dept.name,
                    "members": len(employees),
                    "avg_readiness": avg if len(employees) >= 5 else "Not enough data",
                }
            )
        return rows

    async def _org_completion(self, company_id: uuid.UUID) -> list[dict]:
        """Training completion across the org."""
        assignments = (
            (
                await self.session.execute(
                    select(TrainingAssignment).where(TrainingAssignment.company_id == company_id)
                )
            )
            .scalars()
            .all()
        )
        completed = sum(1 for a in assignments if a.status == AssignmentStatus.COMPLETED)
        return [
            {"metric": "Training assignments", "value": len(assignments)},
            {"metric": "Completed", "value": completed},
            {
                "metric": "Completion rate",
                "value": f"{round(completed / len(assignments) * 100, 1)}%"
                if assignments
                else "N/A",
            },
        ]

    async def _org_simulation(self, company_id: uuid.UUID) -> list[dict]:
        """Simulation performance across the org (campaign click rates)."""
        from app.models.campaign import Campaign
        from app.models.campaign_target import CampaignTarget

        campaigns = (
            (await self.session.execute(select(Campaign).where(Campaign.company_id == company_id)))
            .scalars()
            .all()
        )
        total_targets = 0
        total_clicked = 0
        for campaign in campaigns:
            targets = (
                (
                    await self.session.execute(
                        select(CampaignTarget).where(CampaignTarget.campaign_id == campaign.id)
                    )
                )
                .scalars()
                .all()
            )
            total_targets += len(targets)
            total_clicked += sum(1 for t in targets if t.first_clicked_at is not None)
        click_rate = round(total_clicked / total_targets * 100, 1) if total_targets else None
        return [
            {"metric": "Campaigns run", "value": len(campaigns)},
            {"metric": "Simulation targets", "value": total_targets},
            {"metric": "Clicked", "value": total_clicked},
            {
                "metric": "Click rate",
                "value": f"{click_rate}%" if click_rate is not None else "N/A",
            },
        ]

    async def _org_common_gaps(self, company_id: uuid.UUID) -> list[str]:
        """Common gaps = lowest-scoring dimensions across the org's twin snapshots."""
        employees = (
            (await self.session.execute(select(Employee).where(Employee.company_id == company_id)))
            .scalars()
            .all()
        )
        dim_scores: dict[str, list[int]] = {}
        for emp in employees:
            snap = (
                await self.session.execute(
                    select(TwinSnapshot)
                    .where(
                        TwinSnapshot.owner_user_id == emp.user_id,
                        TwinSnapshot.origin == org_origin(company_id),
                    )
                    .order_by(TwinSnapshot.taken_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if not snap or not snap.per_dimension_json:
                continue
            for dim, v in snap.per_dimension_json.items():
                score = v.get("score")
                if score is not None:
                    dim_scores.setdefault(dim, []).append(score)
        if not dim_scores:
            return []
        # Average per dimension, sort ascending (lowest = biggest gap).
        avgs = [(dim, sum(scores) / len(scores)) for dim, scores in dim_scores.items()]
        avgs.sort(key=lambda x: x[1])
        return [dim.replace("_", " ") for dim, _ in avgs[:5]]

    # ── Rendering ─────────────────────────────────────────────────────

    def to_dict(self, report: V2Report) -> dict:
        """Serialise a V2 report to a dict for the generator/renderers."""
        return {
            "title": report.title,
            "report_type": report.report_type,
            "subject": report.subject,
            "generated_at": report.generated_at,
            "disclaimer": report.disclaimer,
            "readiness_index": report.readiness_index,
            "readiness_label": report.readiness_label,
            "sections": {
                SECTION_LEARNING_PROGRESS: report.learning_progress,
                SECTION_SIMULATED_BEHAVIOUR: report.simulated_behaviour,
                SECTION_VERIFIED_FINDINGS: report.verified_findings,
            },
            "strengths": report.strengths,
            "weaknesses": report.weaknesses,
            "next_steps": report.next_steps,
            "department_comparison": report.department_comparison,
        }
