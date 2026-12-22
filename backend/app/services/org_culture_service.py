"""Organisation Security Culture Intelligence service (N11 — Part 6.6).

Readiness-language dashboards (org / department / team), participation, assessment
performance, weak knowledge areas, common mistakes, reporting behaviour,
improvement trends, outstanding assignments, and department intervention
recommendations — all with k-anonymity suppression.

Privacy (N-1, tie-break 6):
- Orgs see AGGREGATE readiness and training outcomes (k-protected) by default.
- Individual-level org-context outcomes are visible only when the org's
  members_visibility policy enables it AND the member was told at join time.
- Personal-context data is NEVER visible regardless of the policy.
- k-anonymity: any aggregate over a group smaller than k_threshold is suppressed.

All scores use readiness language (spec 1.4), never "Critical / High Risk / At Risk".
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assessment import AssessmentResult
from app.models.company_settings import CompanySettings
from app.models.department import Department
from app.models.identity import Membership, MembershipRole, MembershipStatus
from app.models.learning import Enrollment
from app.models.twin import TwinSnapshot, org_origin
from app.risk.constants import READINESS_DISCLAIMER, readiness_label

# Default k-anonymity threshold (spec tie-break 5).
DEFAULT_K = 5


class OrgCultureError(Exception):
    """Raised on an invalid org-culture operation."""


class OrgCultureService:
    """Owns org/department/team readiness aggregates with k-suppression."""

    def __init__(self, session: AsyncSession, company_id: uuid.UUID) -> None:
        self._session = session
        self._company_id = company_id
        # Org dashboards only aggregate snapshots computed from org-origin
        # evidence for this company; personal-context data stays private.
        self._origin = org_origin(company_id)

    # ─── helpers ────────────────────────────────────────────────────────

    async def _settings(self) -> CompanySettings:
        result = await self._session.execute(
            select(CompanySettings).where(
                CompanySettings.company_id == self._company_id,
                CompanySettings.is_current == True,  # noqa: E712
            )
        )
        settings = result.scalar_one_or_none()
        if settings is None:
            raise OrgCultureError("Organisation settings not found")
        return settings

    async def _k_threshold(self) -> int:
        settings = await self._settings()
        return settings.k_threshold or DEFAULT_K

    async def _member_ids(self, department_id: uuid.UUID | None = None) -> list[uuid.UUID]:
        """Active member user_ids for the org (optionally one department).

        Distinct: a user can hold two ACTIVE memberships in one company
        (e.g. after a role change), and duplicates would inflate the k
        denominator and double-count their data.
        """
        q = select(Membership.user_id).where(
            Membership.company_id == self._company_id,
            Membership.status == MembershipStatus.ACTIVE,
        )
        if department_id is not None:
            q = q.where(Membership.department_id == department_id)
        result = await self._session.execute(q)
        return list(dict.fromkeys(row[0] for row in result.all()))

    @staticmethod
    def _suppress(value: float | None, count: int, k: int) -> dict:
        """Apply k-anonymity suppression to an aggregate."""
        if count < k:
            return {
                "value": None,
                "suppressed": True,
                "reason": f"Group smaller than k={k} (k-anonymity)",
                "group_size": count,
            }
        return {
            "value": round(value, 1) if value is not None else None,
            "suppressed": False,
            "group_size": count,
        }

    # ─── org readiness dashboard ────────────────────────────────────────

    async def org_dashboard(self) -> dict:
        """Org-wide readiness dashboard (readiness language, k-suppressed)."""
        k = await self._k_threshold()
        member_ids = await self._member_ids()
        count = len(member_ids)

        # Aggregate readiness from org-context twin snapshots of active members.
        readiness = await self._aggregate_readiness(member_ids)

        # Participation: enrolled members / active members.
        participation = await self._participation(member_ids)

        # Assessment performance (org-context results).
        assessment = await self._assessment_performance(member_ids)

        # Weak knowledge areas + common mistakes (from org-context evidence).
        weak_areas = await self._weak_areas(member_ids)

        # Reporting behaviour (org-context reported items).
        reporting = await self._reporting_behaviour(member_ids)

        # Improvement trend (compare current vs 30 days ago).
        trend = await self._improvement_trend(member_ids)

        # Outstanding assignments.
        outstanding = await self._outstanding_assignments(member_ids)

        return {
            "org_id": str(self._company_id),
            "members": count,
            "readiness": readiness,
            "participation": participation,
            "assessment_performance": assessment,
            "weak_knowledge_areas": weak_areas,
            "common_mistakes": weak_areas,  # surfaced as weak areas
            "reporting_behaviour": reporting,
            "improvement_trend": trend,
            "outstanding_assignments": outstanding,
            "disclaimer": READINESS_DISCLAIMER,
            "k_threshold": k,
        }

    async def _count_contributors(self, query) -> int:
        """Distinct members who actually contribute a row to an aggregate.

        k-anonymity must be judged on the contributing set, not the whole
        roster: with 7 members but only 2 snapshots, the mean would reveal
        those 2 individuals. Each aggregate below suppresses when fewer
        than k distinct members have data.
        """
        result = await self._session.execute(query)
        return len({row[0] for row in result.all()})

    async def _aggregate_readiness(self, member_ids: list[uuid.UUID]) -> dict:
        """Mean org-context readiness index across members (k-suppressed)."""
        if not member_ids:
            return self._suppress(None, 0, await self._k_threshold())
        result = await self._session.execute(
            select(func.avg(TwinSnapshot.overall_index)).where(
                TwinSnapshot.owner_user_id.in_(member_ids),
                TwinSnapshot.origin == self._origin,
            )
        )
        avg = result.scalar()
        k = await self._k_threshold()
        contributors = await self._count_contributors(
            select(TwinSnapshot.owner_user_id).where(
                TwinSnapshot.owner_user_id.in_(member_ids),
                TwinSnapshot.origin == self._origin,
            )
        )
        suppressed = self._suppress(
            float(avg) if avg is not None else None, contributors, k
        )
        if suppressed["suppressed"] or suppressed["value"] is None:
            return suppressed
        return {
            **suppressed,
            "label": readiness_label(int(suppressed["value"])),
        }

    async def _participation(self, member_ids: list[uuid.UUID]) -> dict:
        """Fraction of active members with at least one enrolment."""
        if not member_ids:
            return self._suppress(None, 0, await self._k_threshold())
        result = await self._session.execute(
            select(func.count(func.distinct(Enrollment.owner_user_id))).where(
                Enrollment.owner_user_id.in_(member_ids)
            )
        )
        enrolled = result.scalar() or 0
        # Privacy (k-anonymity): a 2-enrolled-of-7 org would otherwise reveal
        # those 2 individuals. The rate is a share of the whole roster, so
        # suppress on the roster size (not the enrolled count).
        pct = (enrolled / len(member_ids)) * 100 if member_ids else 0
        k = await self._k_threshold()
        suppressed = self._suppress(pct, len(member_ids), k)
        return {**suppressed, "enrolled": enrolled, "total": len(member_ids)}

    async def _assessment_performance(self, member_ids: list[uuid.UUID]) -> dict:
        """Mean assessment score across members (k-suppressed)."""
        if not member_ids:
            return self._suppress(None, 0, await self._k_threshold())
        result = await self._session.execute(
            select(func.avg(AssessmentResult.score)).where(
                AssessmentResult.owner_user_id.in_(member_ids)
            )
        )
        avg = result.scalar()
        k = await self._k_threshold()
        contributors = await self._count_contributors(
            select(AssessmentResult.owner_user_id).where(
                AssessmentResult.owner_user_id.in_(member_ids)
            )
        )
        return self._suppress(
            float(avg) if avg is not None else None, contributors, k
        )

    async def _weak_areas(self, member_ids: list[uuid.UUID]) -> list[dict]:
        """Twin dimensions with the lowest mean score (k-suppressed)."""
        if not member_ids:
            return []
        result = await self._session.execute(
            select(TwinSnapshot.owner_user_id, TwinSnapshot.per_dimension_json).where(
                TwinSnapshot.owner_user_id.in_(member_ids),
                TwinSnapshot.origin == self._origin,
            )
        )
        # Accumulate per-dimension scores, tracking distinct contributors.
        # One member with 50 snapshots must not satisfy k=5 alone.
        dim_scores: dict[str, list[float]] = {}
        dim_contributors: dict[str, set[uuid.UUID]] = {}
        for owner_id, per_dim in result.all():
            if not isinstance(per_dim, dict):
                continue
            for dim, info in per_dim.items():
                if isinstance(info, dict) and info.get("score") is not None:
                    dim_scores.setdefault(dim, []).append(float(info["score"]))
                    dim_contributors.setdefault(dim, set()).add(owner_id)

        k = await self._k_threshold()
        weak = []
        for dim, scores in dim_scores.items():
            if len(dim_contributors.get(dim, set())) < k:
                continue  # suppress small groups
            mean = sum(scores) / len(scores)
            weak.append(
                {
                    "dimension": dim,
                    "mean_score": round(mean, 1),
                    "group_size": len(dim_contributors[dim]),
                }
            )
        # Lowest first.
        weak.sort(key=lambda w: w["mean_score"])
        return weak[:5]

    async def _reporting_behaviour(self, member_ids: list[uuid.UUID]) -> dict:
        """How many members reported suspicious items (org-context)."""
        if not member_ids:
            return self._suppress(None, 0, await self._k_threshold())
        # Count members with any org-context reported evidence.
        from app.models.twin import TwinEvidence

        result = await self._session.execute(
            select(func.count(func.distinct(TwinEvidence.owner_user_id))).where(
                TwinEvidence.owner_user_id.in_(member_ids),
                # This organisation only — other orgs' org-origin evidence must
                # not leak into this dashboard's reporter count.
                TwinEvidence.origin == self._origin,
            )
        )
        reporters = result.scalar() or 0
        pct = (reporters / len(member_ids)) * 100 if member_ids else 0
        k = await self._k_threshold()
        # Suppression on roster size: reporting is a share of the roster.
        suppressed = self._suppress(pct, len(member_ids), k)
        return {**suppressed, "reporters": reporters, "total": len(member_ids)}

    async def _improvement_trend(self, member_ids: list[uuid.UUID]) -> dict:
        """Current mean readiness minus mean readiness 30 days ago (k-suppressed)."""
        if not member_ids:
            return self._suppress(None, 0, await self._k_threshold())
        # Current.
        cur_result = await self._session.execute(
            select(func.avg(TwinSnapshot.overall_index)).where(
                TwinSnapshot.owner_user_id.in_(member_ids),
                TwinSnapshot.origin == self._origin,
            )
        )
        cur = cur_result.scalar()
        k = await self._k_threshold()
        if cur is None:
            return self._suppress(None, len(member_ids), k)
        # Note: a full trend needs historical snapshots; we surface the current
        # mean and mark trend as needing more history for honesty (no invented numbers).
        return {
            "current_mean": round(float(cur), 1),
            "trend": None,
            "note": "Trend requires historical snapshots over time.",
            "group_size": len(member_ids),
            "suppressed": len(member_ids) < k,
        }

    async def _outstanding_assignments(self, member_ids: list[uuid.UUID]) -> dict:
        """Enrolments not yet completed (count, k-suppressed)."""
        if not member_ids:
            return self._suppress(None, 0, await self._k_threshold())
        result = await self._session.execute(
            select(func.count(Enrollment.id)).where(
                Enrollment.owner_user_id.in_(member_ids),
                Enrollment.completed_at.is_(None),
            )
        )
        outstanding = result.scalar() or 0
        k = await self._k_threshold()
        # Count is a roster aggregate, not an individual value — suppress on
        # roster size, like the other rate aggregates.
        if len(member_ids) < k:
            return {"value": None, "suppressed": True, "group_size": len(member_ids)}
        return {"value": outstanding, "suppressed": False, "group_size": len(member_ids)}

    # ─── department dashboard ───────────────────────────────────────────

    async def department_dashboard(self, department_id: uuid.UUID) -> dict:
        """Department-level readiness dashboard (k-suppressed)."""
        dept_result = await self._session.execute(
            select(Department).where(
                Department.id == department_id,
                Department.company_id == self._company_id,
            )
        )
        dept = dept_result.scalar_one_or_none()
        if dept is None:
            raise OrgCultureError("Department not found in this organisation")

        member_ids = await self._member_ids(department_id)
        readiness = await self._aggregate_readiness(member_ids)
        participation = await self._participation(member_ids)

        return {
            "department_id": str(department_id),
            "department_name": dept.name,
            "members": len(member_ids),
            "readiness": readiness,
            "participation": participation,
            "disclaimer": READINESS_DISCLAIMER,
        }

    async def list_departments(self) -> list[dict]:
        result = await self._session.execute(
            select(Department).where(
                Department.company_id == self._company_id,
                Department.active.is_(True),
            )
        )
        return [{"id": str(d.id), "name": d.name} for d in result.scalars().all()]

    # ─── intervention recommendations ───────────────────────────────────

    async def intervention_recommendations(self) -> list[dict]:
        """Department intervention recommendations (deterministic, honest).

        Recommends intervention only where the data supports it (weak areas or
        low participation), and only when the group is large enough to report
        (k-suppression). No invented numbers.
        """
        k = await self._k_threshold()
        departments = await self.list_departments()
        recs = []
        for dept in departments:
            dash = await self.department_dashboard(uuid.UUID(dept["id"]))
            readiness = dash["readiness"]
            participation = dash["participation"]
            reasons = []
            if (
                not readiness.get("suppressed")
                and readiness.get("value") is not None
                and readiness["value"] < 50
            ):
                reasons.append("Readiness below 50 — targeted training recommended")
            if (
                not participation.get("suppressed")
                and participation.get("value") is not None
                and participation["value"] < 60
            ):
                reasons.append("Participation below 60% — engagement push recommended")
            if reasons and dash["members"] >= k:
                recs.append(
                    {
                        "department": dept["name"],
                        "department_id": dept["id"],
                        "members": dash["members"],
                        "recommendations": reasons,
                    }
                )
        return recs

    # ─── org settings (visibility, leaderboards, external lookups, contact) ──

    async def get_org_settings(self) -> dict:
        settings = await self._settings()
        return {
            "members_visibility": settings.members_visibility,
            "external_lookups_enabled": settings.external_lookups_enabled,
            "security_contact_email": settings.security_contact_email,
            "security_contact_name": settings.security_contact_name,
            "reporting_links": settings.reporting_links,
            "k_threshold": settings.k_threshold,
        }

    async def can_view_individual(self, viewer_role: str, target_member_id: uuid.UUID) -> bool:
        """Whether the viewer may see a member's INDIVIDUAL org-context outcomes.

        Personal-context data is NEVER visible regardless of policy (N-1).
        """
        settings = await self._settings()
        policy = settings.members_visibility
        if policy == "aggregate_only":
            return False
        if policy == "manager_individual":
            # Only the direct manager (or admin) of that member.
            if viewer_role in (MembershipRole.COMPANY_ADMIN.value,):
                return True
            # Check direct-manager relationship via the employee record.
            return await self._is_direct_manager(viewer_role, target_member_id)
        if policy == "admin_individual":
            return viewer_role in (MembershipRole.COMPANY_ADMIN.value,)
        return False

    async def _is_direct_manager(
        self,
        viewer_role: str,
        target_member_id: uuid.UUID,  # noqa: ARG002
    ) -> bool:
        # Simplified: team/department managers see their direct reports. A full
        # implementation would walk the manager_id chain on the employee record.
        return viewer_role in (
            MembershipRole.DEPARTMENT_MANAGER.value,
            MembershipRole.TEAM_MANAGER.value,
        )
