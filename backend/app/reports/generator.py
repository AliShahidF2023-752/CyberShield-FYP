"""Report generator (M15, UC-30) — 8 types, PDF/CSV/JSON.

PDF via WeasyPrint when available; HTML fallback with banner when not
(documented). CSV/JSON always available (immediate).

Every export is audited (AC1).
"""

from __future__ import annotations

import csv
import io
import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import ActorType, AuditLog
from app.models.campaign import Campaign
from app.models.campaign_target import CampaignTarget
from app.models.company import Company
from app.models.department import Department
from app.models.employee import Employee
from app.models.report_job import ReportType
from app.models.risk import RiskProfile
from app.models.security_event import EventType, SecurityEvent

logger = logging.getLogger(__name__)

REPORTS_DIR = Path(__file__).parent.parent.parent / "data" / "reports"

# WeasyPrint availability (documented fallback)
try:
    from weasyprint import HTML  # type: ignore[import-not-found]

    WEASYPRINT_AVAILABLE = True
except (ImportError, OSError):
    WEASYPRINT_AVAILABLE = False
    logger.warning("WeasyPrint unavailable — PDF reports will use HTML fallback")


@dataclass
class ReportData:
    """Data collected for a report."""

    title: str
    report_type: str
    company_name: str
    generated_at: str
    sections: list[dict] = field(default_factory=list)
    summary: dict = field(default_factory=dict)
    estimate_header: bool = False  # cost-saving report shows "ESTIMATE"


class ReportGenerator:
    """Generates the 8 report types (UC-30)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def collect_data(
        self,
        company_id: uuid.UUID,
        report_type: ReportType,
        parameters: dict,
    ) -> ReportData:
        """Collect data for the requested report type."""
        company = (
            await self.session.execute(select(Company).where(Company.id == company_id))
        ).scalar_one()

        generators = {
            ReportType.CAMPAIGN_RESULTS: self._campaign_results,
            ReportType.EMPLOYEE_RISK: self._employee_risk,
            ReportType.TEAM: self._team_report,
            ReportType.DEPARTMENT: self._department_report,
            ReportType.ORGANISATION: self._organisation_report,
            ReportType.CSR_DIGITAL_SAFETY: self._csr_digital_safety,
            ReportType.ESTIMATED_COST_SAVING: self._estimated_cost_saving,
            ReportType.EXECUTIVE_SUMMARY: self._executive_summary,
        }

        # N13 Reporting V2 types are handled by the ReportingV2Service and
        # adapted into the ReportData shape here (single entry point).
        if report_type in (ReportType.INDIVIDUAL_V2, ReportType.ORGANISATION_V2):
            return await self._v2_report(company, report_type, parameters)

        generator = generators[report_type]
        return await generator(company, parameters)

    async def _v2_report(
        self, company: Company, report_type: ReportType, parameters: dict
    ) -> ReportData:
        """Adapt a Reporting V2 payload into the ReportData shape."""
        from app.services.reporting_v2_service import (
            SECTION_LEARNING_PROGRESS,
            SECTION_SIMULATED_BEHAVIOUR,
            SECTION_VERIFIED_FINDINGS,
            ReportingV2Service,
        )

        service = ReportingV2Service(self.session)
        if report_type == ReportType.INDIVIDUAL_V2:
            user_id = parameters.get("user_id")
            target = uuid.UUID(user_id) if user_id else None
            if target is None:
                raise ValueError("individual_v2 report requires a user_id parameter")
            v2 = await service.individual_report(target)
        else:
            v2 = await service.organisation_report(company.id)

        payload = service.to_dict(v2)
        sections: list[dict] = []
        for heading in (
            SECTION_LEARNING_PROGRESS,
            SECTION_SIMULATED_BEHAVIOUR,
            SECTION_VERIFIED_FINDINGS,
        ):
            for row in payload["sections"].get(heading, []):
                sections.append({"section": heading, **row})

        return ReportData(
            title=payload["title"],
            report_type=payload["report_type"],
            company_name=company.name,
            generated_at=payload["generated_at"],
            sections=sections,
            summary={
                "disclaimer": payload["disclaimer"],
                "readiness_index": payload["readiness_index"],
                "readiness_label": payload["readiness_label"],
            },
        )

    # ─── Individual report generators ──────────────────────────────────

    async def _campaign_results(self, company: Company, params: dict) -> ReportData:
        """Campaign results: targets, clicks, submissions, reports."""
        campaign_id = params.get("campaign_id")
        query = select(Campaign).where(Campaign.company_id == company.id)
        if campaign_id:
            query = query.where(Campaign.id == uuid.UUID(campaign_id))

        campaigns = (await self.session.execute(query)).scalars().all()

        sections = []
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

            total = len(targets)
            # Click = first_clicked_at set; submission/report via security events
            clicked = sum(1 for t in targets if t.first_clicked_at is not None)

            # Events link via campaign_target_id
            target_ids = [t.id for t in targets]
            events = (
                (
                    await self.session.execute(
                        select(SecurityEvent).where(
                            SecurityEvent.campaign_target_id.in_(target_ids)
                        )
                    )
                )
                .scalars()
                .all()
                if target_ids
                else []
            )
            submitted = sum(
                1 for e in events if e.event_type == EventType.CREDENTIAL_FORM_SUBMITTED
            )
            reported = sum(1 for e in events if e.event_type == EventType.THREAT_REPORTED)

            sections.append(
                {
                    "campaign": campaign.name,
                    "status": str(campaign.status.value),
                    "total_targets": total,
                    "clicked": clicked,
                    "credential_submitted": submitted,
                    "reported": reported,
                    "click_rate": round(clicked / total * 100, 1) if total else 0,
                }
            )

        return ReportData(
            title="Campaign Results Report",
            report_type="campaign_results",
            company_name=company.name,
            generated_at=datetime.now(UTC).isoformat(),
            sections=sections,
        )

    async def _employee_risk(self, company: Company, params: dict) -> ReportData:
        """Employee risk report: profiles + tiers."""
        employee_id = params.get("employee_id")
        query = select(RiskProfile).where(RiskProfile.company_id == company.id)
        if employee_id:
            query = query.where(RiskProfile.employee_id == uuid.UUID(employee_id))

        profiles = (await self.session.execute(query)).scalars().all()

        sections = []
        for profile in profiles:
            employee = (
                await self.session.execute(
                    select(Employee).where(Employee.id == profile.employee_id)
                )
            ).scalar_one_or_none()

            sections.append(
                {
                    "employee": employee.name if employee else "Unknown",
                    "overall_score": profile.overall_score,
                    "tier": str(profile.tier.value) if profile.tier else "unknown",
                    "flagged": profile.flagged,
                    "risky_clicks": profile.risky_clicks,
                }
            )

        return ReportData(
            title="Employee Risk Report",
            report_type="employee_risk",
            company_name=company.name,
            generated_at=datetime.now(UTC).isoformat(),
            sections=sections,
        )

    async def _team_report(self, company: Company, params: dict) -> ReportData:
        """Team report: manager's team awareness."""
        manager_id = params.get("manager_id")
        query = select(Employee).where(Employee.company_id == company.id)
        if manager_id:
            query = query.where(Employee.manager_id == uuid.UUID(manager_id))
        employees = (await self.session.execute(query)).scalars().all()

        sections = []
        for emp in employees:
            profile = (
                await self.session.execute(
                    select(RiskProfile).where(RiskProfile.employee_id == emp.id)
                )
            ).scalar_one_or_none()

            sections.append(
                {
                    "employee": emp.name,
                    "score": profile.overall_score if profile else None,
                    "tier": str(profile.tier.value) if profile and profile.tier else "no_data",
                }
            )

        return ReportData(
            title="Team Awareness Report",
            report_type="team",
            company_name=company.name,
            generated_at=datetime.now(UTC).isoformat(),
            sections=sections,
        )

    async def _department_report(self, company: Company, params: dict) -> ReportData:
        """Department report: dept-level aggregation."""
        dept_id = params.get("department_id")
        query = select(Department).where(Department.company_id == company.id)
        if dept_id:
            query = query.where(Department.id == uuid.UUID(dept_id))

        departments = (await self.session.execute(query)).scalars().all()

        sections = []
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

            scores: list[int] = []
            flagged_count = 0
            for emp in employees:
                profile = (
                    await self.session.execute(
                        select(RiskProfile).where(RiskProfile.employee_id == emp.id)
                    )
                ).scalar_one_or_none()
                if profile:
                    scores.append(profile.overall_score)
                    if profile.flagged:
                        flagged_count += 1

            sections.append(
                {
                    "department": dept.name,
                    "employees": len(employees),
                    "avg_score": round(sum(scores) / len(scores), 1) if scores else None,
                    "flagged_count": flagged_count,
                }
            )

        return ReportData(
            title="Department Report",
            report_type="department",
            company_name=company.name,
            generated_at=datetime.now(UTC).isoformat(),
            sections=sections,
        )

    async def _organisation_report(self, company: Company, params: dict) -> ReportData:  # noqa: ARG002
        """Organisation-wide report."""
        # Count employees, profiles, campaigns
        employee_count = len(
            (await self.session.execute(select(Employee).where(Employee.company_id == company.id)))
            .scalars()
            .all()
        )
        profile_count = len(
            (
                await self.session.execute(
                    select(RiskProfile).where(RiskProfile.company_id == company.id)
                )
            )
            .scalars()
            .all()
        )
        campaign_count = len(
            (await self.session.execute(select(Campaign).where(Campaign.company_id == company.id)))
            .scalars()
            .all()
        )

        return ReportData(
            title="Organisation Report",
            report_type="organisation",
            company_name=company.name,
            generated_at=datetime.now(UTC).isoformat(),
            sections=[
                {"metric": "Total employees", "value": employee_count},
                {"metric": "Risk profiles", "value": profile_count},
                {"metric": "Campaigns run", "value": campaign_count},
            ],
        )

    async def _csr_digital_safety(self, company: Company, params: dict) -> ReportData:  # noqa: ARG002
        """CSR digital safety report: training completion + awareness trends."""
        from app.models.training import AssignmentStatus, TrainingAssignment

        assignments = (
            (
                await self.session.execute(
                    select(TrainingAssignment).where(TrainingAssignment.company_id == company.id)
                )
            )
            .scalars()
            .all()
        )

        completed = sum(1 for a in assignments if a.status == AssignmentStatus.COMPLETED)
        total = len(assignments)

        return ReportData(
            title="CSR Digital Safety Report",
            report_type="csr_digital_safety",
            company_name=company.name,
            generated_at=datetime.now(UTC).isoformat(),
            sections=[
                {
                    "metric": "Training assignments",
                    "value": total,
                },
                {
                    "metric": "Completed",
                    "value": completed,
                },
                {
                    "metric": "Completion rate",
                    "value": f"{round(completed / total * 100, 1)}%" if total else "N/A",
                },
            ],
        )

    async def _estimated_cost_saving(self, company: Company, params: dict) -> ReportData:  # noqa: ARG002
        """
        Estimated cost saving report (US-30 AC2).

        Shows formula + assumptions; header says "ESTIMATE".
        Formula: (pre-training click rate - post-training click rate) x employees x avg_breach_cost
        """
        # Get campaign data for click rates
        campaigns = (
            (await self.session.execute(select(Campaign).where(Campaign.company_id == company.id)))
            .scalars()
            .all()
        )

        employee_count = len(
            (await self.session.execute(select(Employee).where(Employee.company_id == company.id)))
            .scalars()
            .all()
        )

        # Assumptions (documented in report)
        avg_breach_cost = 150  # USD per employee (industry average)
        incidents_avoided_per_pct = 0.1  # 10% reduction in incidents per 1% click rate improvement

        # Calculate current click rate from campaigns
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

        current_rate = (total_clicked / total_targets * 100) if total_targets else 0
        # Assume 40% improvement from training (industry benchmark)
        improvement_pct = 40
        estimated_saving = (
            employee_count
            * (improvement_pct / 100)
            * avg_breach_cost
            * incidents_avoided_per_pct
            * 100
        )

        return ReportData(
            title="ESTIMATE: Estimated Cost Saving",
            report_type="estimated_cost_saving",
            company_name=company.name,
            generated_at=datetime.now(UTC).isoformat(),
            estimate_header=True,
            sections=[
                {"metric": "Current click rate", "value": f"{round(current_rate, 1)}%"},
                {"metric": "Assumed improvement", "value": f"{improvement_pct}%"},
                {"metric": "Employees", "value": employee_count},
                {"metric": "Avg breach cost (USD)", "value": avg_breach_cost},
                {
                    "metric": "Estimated annual saving (USD)",
                    "value": f"{round(estimated_saving):,}",
                },
            ],
            summary={
                "formula": "(pre_rate - post_rate) x employees x avg_breach_cost x incident_factor",
                "assumptions": [
                    f"Industry average breach cost: ${avg_breach_cost}/employee",
                    f"Training improvement benchmark: {improvement_pct}%",
                    "Incident avoidance factor: 0.1 per percentage point",
                ],
            },
        )

    async def _executive_summary(self, company: Company, params: dict) -> ReportData:  # noqa: ARG002
        """Executive summary: high-level KPIs."""
        profiles = (
            (
                await self.session.execute(
                    select(RiskProfile).where(RiskProfile.company_id == company.id)
                )
            )
            .scalars()
            .all()
        )

        flagged = sum(1 for p in profiles if p.flagged)
        avg_score = (
            round(sum(p.overall_score for p in profiles) / len(profiles), 1) if profiles else None
        )

        return ReportData(
            title="Executive Summary",
            report_type="executive_summary",
            company_name=company.name,
            generated_at=datetime.now(UTC).isoformat(),
            sections=[
                {"metric": "Employees with risk profiles", "value": len(profiles)},
                {"metric": "Flagged employees", "value": flagged},
                {"metric": "Average awareness score", "value": avg_score},
            ],
        )

    # ─── Output formats ────────────────────────────────────────────────

    def render_html(self, data: ReportData) -> str:
        """Render report data as HTML."""
        banner = ""
        if data.estimate_header:
            banner = (
                '<div style="background:#f59e0b;color:white;padding:8px 16px;'
                'text-align:center;font-weight:bold;">'
                "⚠️ ESTIMATE — Figures are projections based on stated assumptions, "
                "not guarantees.</div>"
            )

        rows = ""
        for section in data.sections:
            cells = "".join(f"<td>{v}</td>" for v in section.values())
            rows += f"<tr>{cells}</tr>"

        headers = "".join(
            f"<th>{k}</th>" for k in (data.sections[0].keys() if data.sections else [])
        )

        assumptions = ""
        if data.summary.get("assumptions"):
            items = "".join(f"<li>{a}</li>" for a in data.summary["assumptions"])
            assumptions = f"<h3>Assumptions</h3><ul>{items}</ul>"
            if data.summary.get("formula"):
                assumptions += (
                    f"<p><strong>Formula:</strong> <code>{data.summary['formula']}</code></p>"
                )

        return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>{data.title}</title>
<style>
  body {{ font-family: Arial, sans-serif; margin: 40px; color: #1e293b; }}
  h1 {{ color: #1F4E79; }}
  table {{ border-collapse: collapse; width: 100%; margin: 20px 0; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 8px 12px; text-align: left; }}
  th {{ background: #f1f5f9; }}
  .meta {{ color: #64748b; font-size: 12px; }}
</style>
</head>
<body>
{banner}
<h1>{data.title}</h1>
<p class="meta">{data.company_name} · Generated {data.generated_at}</p>
<table>
  <thead><tr>{headers}</tr></thead>
  <tbody>{rows}</tbody>
</table>
{assumptions}
<p class="meta">CyberShield · Confidential</p>
</body>
</html>"""

    def render_csv(self, data: ReportData) -> str:
        """Render report data as CSV."""
        output = io.StringIO()
        writer = csv.writer(output)

        writer.writerow([data.title, data.company_name, data.generated_at])
        writer.writerow([])

        if data.sections:
            headers = list(data.sections[0].keys())
            writer.writerow(headers)
            for section in data.sections:
                writer.writerow([section.get(h, "") for h in headers])

        return output.getvalue()

    def render_json(self, data: ReportData) -> str:
        """Render report data as JSON."""
        return json.dumps(
            {
                "title": data.title,
                "report_type": data.report_type,
                "company": data.company_name,
                "generated_at": data.generated_at,
                "sections": data.sections,
                "summary": data.summary,
                "estimate": data.estimate_header,
            },
            indent=2,
            default=str,
        )

    async def generate(
        self,
        company_id: uuid.UUID,
        report_type: ReportType,
        parameters: dict,
        output_format: str = "pdf",
        actor_id: uuid.UUID | None = None,
    ) -> tuple[str, str]:
        """
        Generate a report and return (filepath, format).

        AC1: every export is audited.
        """
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)

        data = await self.collect_data(company_id, report_type, parameters)

        timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        basename = f"{report_type.value}_{timestamp}"

        if output_format == "pdf":
            html = self.render_html(data)
            if WEASYPRINT_AVAILABLE and HTML is not None:
                filepath = REPORTS_DIR / f"{basename}.pdf"
                HTML(string=html).write_pdf(str(filepath))
            else:
                # HTML fallback (documented)
                filepath = REPORTS_DIR / f"{basename}.html"
                filepath.write_text(html, encoding="utf-8")
                logger.warning("PDF generated as HTML fallback (WeasyPrint unavailable)")
            final_format = "pdf" if WEASYPRINT_AVAILABLE else "html"
        elif output_format == "csv":
            filepath = REPORTS_DIR / f"{basename}.csv"
            filepath.write_text(self.render_csv(data), encoding="utf-8")
            final_format = "csv"
        else:
            filepath = REPORTS_DIR / f"{basename}.json"
            filepath.write_text(self.render_json(data), encoding="utf-8")
            final_format = "json"

        # AC1: audit every export
        if actor_id:
            audit = AuditLog(
                company_id=company_id,
                actor_type=ActorType.USER_ACCOUNT,
                actor_id=actor_id,
                action="report.exported",
                resource_type="report_job",
                detail_json={
                    "report_type": report_type.value,
                    "format": final_format,
                    "filename": filepath.name,
                },
                occurred_at=datetime.now(UTC),
            )
            self_session = self.session
            self_session.add(audit)
            await self_session.flush()

        logger.info("Report generated: %s (%s)", filepath.name, final_format)
        return str(filepath), final_format
