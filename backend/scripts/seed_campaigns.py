"""Seed realistic demo campaigns, targets and behaviour events (W-06/W-08/W-15).

Makes the admin dashboard, campaign results funnel, department dashboards,
reports and notifications meaningful on a fresh install without any manual
setup. All data is synthetic and deterministic (fixed random seed); nothing is
sent through the mailer. Idempotent: campaigns are matched by name and skipped
when already present.

Usage: PYTHONPATH=. .venv/bin/python scripts/seed_campaigns.py
"""

from __future__ import annotations

import asyncio
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import engine
from app.models.audit_log import ActorType, AuditLog
from app.models.campaign import Campaign, CampaignStatus
from app.models.campaign_target import CampaignTarget
from app.models.campaign_template import ApprovalStatus, CampaignTemplate, ScenarioType
from app.models.company import Company
from app.models.department import Department
from app.models.employee import ConsentStatus, Employee
from app.models.notification import Notification, NotificationType
from app.models.security_event import EventSource, EventType, SecurityEvent
from app.models.user_account import UserAccount
from app.services.tracking import generate_tracking_token


async def _get_one(session: AsyncSession, model, *where):
    return (await session.execute(select(model).where(*where))).scalar_one_or_none()


async def _ensure_campaign(
    session: AsyncSession,
    *,
    company: Company,
    admin: UserAccount,
    approver: UserAccount,
    template: CampaignTemplate,
    department: Department,
    employees: list[Employee],
    name: str,
    description: str,
    status: CampaignStatus,
    launched_days_ago: int | None,
    rng: random.Random,
    profile: dict[str, float] | None,
) -> bool:
    """Create one demo campaign + targets + synthetic events. Returns True if created."""
    existing = await _get_one(
        session, Campaign, Campaign.company_id == company.id, Campaign.name == name
    )
    if existing is not None:
        return False

    now = datetime.now(UTC)
    created_at = now - timedelta(days=(launched_days_ago or 3) + 2)
    launched_at = now - timedelta(days=launched_days_ago) if launched_days_ago is not None else None
    active = launched_at is not None
    completed = active and status == CampaignStatus.COMPLETED

    campaign = Campaign(
        company_id=company.id,
        department_id=department.id,
        manager_id=admin.id,
        template_id=template.id,
        name=name,
        description=description,
        status=status,
        approval_status=ApprovalStatus.APPROVED if active else ApprovalStatus.DRAFT,
        approved_by=approver.id if active else None,
        approved_at=(created_at + timedelta(hours=6)) if active else None,
        consent_confirmed=active,
        consent_policy_version="v1" if active else None,
        launched_at=launched_at,
        completed_at=(launched_at + timedelta(days=7)) if completed and launched_at else None,
        expires_at=(launched_at + timedelta(days=14)) if launched_at else None,
        created_at=created_at,
        target_snapshot_json={"count": len(employees)},
    )
    session.add(campaign)
    await session.flush()

    # Audit trail entries mirror a real approve → launch → complete flow.
    def audit(action: str, actor: UserAccount, when: datetime, detail: dict) -> None:
        session.add(
            AuditLog(
                company_id=company.id,
                actor_id=actor.id,
                actor_type=ActorType.USER_ACCOUNT,
                action=action,
                resource_type="campaign",
                resource_id=campaign.id,
                detail_json={"campaign_name": name, **detail},
                occurred_at=when,
            )
        )

    audit("campaign.created", admin, created_at, {"department": department.name})
    if active:
        audit("campaign.approved", approver, created_at + timedelta(hours=6), {})
        audit("campaign.launched", admin, launched_at, {"targets": len(employees)})
        if completed and campaign.completed_at is not None:
            audit("campaign.completed", admin, campaign.completed_at, {})

    # In-app notifications for the campaign creator (admin) — only once the
    # campaign has actually been approved (drafts are still pending approval).
    if active:
        session.add(
            Notification(
                company_id=company.id,
                user_id=admin.id,
                notification_type=(
                    NotificationType.CAMPAIGN_COMPLETED
                    if completed
                    else NotificationType.CAMPAIGN_APPROVED
                ),
                title=(
                    f"Campaign completed: {name}"
                    if completed
                    else f"Campaign approved: {name}"
                ),
                body=(
                    "Results are ready to review — open the campaign to see the response funnel."
                    if completed
                    else "Your campaign was approved and can now be launched."
                ),
                resource_type="campaign",
                resource_id=campaign.id,
                created_at=campaign.completed_at
                or (campaign.approved_at or created_at) + timedelta(hours=1),
            )
        )

    for emp in employees:
        _, token_hash, prefix = generate_tracking_token()
        target = CampaignTarget(
            company_id=company.id,
            campaign_id=campaign.id,
            employee_id=emp.id,
            tracking_token_hash=token_hash,
            tracking_token_prefix=prefix,
            expires_at=campaign.expires_at,
        )

        session.add(target)
        await session.flush()

        if active and launched_at is not None:
            sent_at = launched_at + timedelta(seconds=rng.randint(5, 240))
            target.sent_at = sent_at
            target.delivered_at = sent_at

            assert profile is not None
            events: list[tuple[EventType, datetime]] = []
            if rng.random() < profile["open_rate"]:
                opened_at = sent_at + timedelta(hours=rng.uniform(0.2, 20))
                if completed and campaign.completed_at and opened_at > campaign.completed_at:
                    opened_at = campaign.completed_at - timedelta(hours=1)
                target.opened_at = opened_at
                events.append((EventType.OPENED, opened_at))

                if rng.random() < profile["click_of_open"]:
                    clicked_at = opened_at + timedelta(minutes=rng.uniform(1, 90))
                    if completed and campaign.completed_at and clicked_at > campaign.completed_at:
                        clicked_at = campaign.completed_at - timedelta(minutes=30)
                    target.first_clicked_at = clicked_at
                    target.last_clicked_at = clicked_at
                    events.append((EventType.CLICKED, clicked_at))

                    if rng.random() < profile["view_form_of_click"]:
                        viewed_at = clicked_at + timedelta(seconds=rng.randint(8, 50))
                        events.append((EventType.CREDENTIAL_FORM_VIEWED, viewed_at))
                        if rng.random() < profile["submit_of_view"]:
                            submitted_at = viewed_at + timedelta(seconds=25)
                            events.append((EventType.CREDENTIAL_FORM_SUBMITTED, submitted_at))

            if rng.random() < profile["report_rate"]:
                reported_at = sent_at + timedelta(hours=rng.uniform(0.5, 16))
                if completed and campaign.completed_at and reported_at > campaign.completed_at:
                    reported_at = campaign.completed_at - timedelta(hours=2)
                events.append((EventType.THREAT_REPORTED, reported_at))

            no_click = target.first_clicked_at is None
            if not events or (no_click and rng.random() < profile["safe_rate"]):
                events.append(
                    (EventType.SAFE_DECISION, sent_at + timedelta(hours=rng.uniform(1, 12)))
                )

            for event_type, occurred_at in events:
                session.add(
                    SecurityEvent(
                        company_id=company.id,
                        campaign_target_id=target.id,
                        employee_id=emp.id,
                        event_type=event_type,
                        event_source=EventSource.SIMULATION_PAGE,
                        occurred_at=occurred_at,
                        user_agent="Mozilla/5.0 (CyberShield demo seed)",
                        metadata_json=(
                            {"form_submitted": True}
                            if event_type == EventType.CREDENTIAL_FORM_SUBMITTED
                            else None
                        ),
                    )
                )

    await session.flush()
    return True


async def seed_campaigns() -> None:
    """Seed demo campaigns for the default Acme Microfinance demo company."""
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        company = await _get_one(session, Company, Company.slug == "acme-microfinance")
        if company is None:
            print("seed_campaigns: demo company not found — run scripts/seed.py first. Skipping.")
            return

        admin = await _get_one(
            session,
            UserAccount,
            UserAccount.company_id == company.id,
            UserAccount.email == "admin@acme.example",
        )
        if admin is None:
            print("seed_campaigns: admin@acme.example not found. Skipping.")
            return

        departments = {
            d.name: d
            for d in (
                await session.execute(
                    select(Department).where(Department.company_id == company.id)
                )
            )
            .scalars()
            .all()
        }
        managers: dict[str, UserAccount] = {}
        for email in ("deptmgr1@acme.example", "deptmgr2@acme.example", "deptmgr3@acme.example"):
            mgr = await _get_one(
                session,
                UserAccount,
                UserAccount.company_id == company.id,
                UserAccount.email == email,
            )
            if mgr is not None and mgr.department_id is not None:
                managers[str(mgr.department_id)] = mgr

        employees = list(
            (
                await session.execute(
                    select(Employee).where(
                        Employee.company_id == company.id,
                        Employee.consent_status == ConsentStatus.GRANTED,
                        Employee.active.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        if not employees:
            print("seed_campaigns: no consent-granted employees found. Skipping.")
            return

        def granted_in(dept_name: str) -> list[Employee]:
            dept = departments.get(dept_name)
            if dept is None:
                return []
            return [e for e in employees if e.department_id == dept.id]

        templates = {
            t.scenario_type: t
            for t in (
                await session.execute(
                    select(CampaignTemplate).where(
                        CampaignTemplate.company_id == company.id,
                        CampaignTemplate.approval_status == ApprovalStatus.APPROVED,
                    )
                )
            )
            .scalars()
            .all()
        }

        rng = random.Random(20261216)
        created = 0

        specs = [
            {
                "name": "Q4 2026 Credential Phishing Simulation",
                "description": (
                    "Engineering team drill using a mailbox-storage credential lure. "
                    "Completed — review the response funnel and the employees who reported it."
                ),
                "department": "Engineering",
                "scenario": ScenarioType.CREDENTIAL_HARVEST,
                "status": CampaignStatus.COMPLETED,
                "launched_days_ago": 21,
                "profile": {
                    "open_rate": 0.85,
                    "click_of_open": 0.40,
                    "view_form_of_click": 0.85,
                    "submit_of_view": 0.50,
                    "report_rate": 0.25,
                    "safe_rate": 0.45,
                },
            },
            {
                "name": "Q4 2026 Invoice Fraud Drill",
                "description": (
                    "Finance team invoice-pressure simulation. Completed — compare the "
                    "click and reporting rates with the Engineering drill."
                ),
                "department": "Finance",
                "scenario": ScenarioType.INERT_ATTACHMENT,
                "status": CampaignStatus.COMPLETED,
                "launched_days_ago": 12,
                "profile": {
                    "open_rate": 0.80,
                    "click_of_open": 0.30,
                    "view_form_of_click": 0.75,
                    "submit_of_view": 0.40,
                    "report_rate": 0.35,
                    "safe_rate": 0.50,
                },
            },
            {
                "name": "Q4 2026 Bonus Lure Awareness",
                "description": (
                    "Operations team awareness simulation using a bonus-statement lure. "
                    "Active — results update as employees interact with the simulated email."
                ),
                "department": "Operations",
                "scenario": ScenarioType.MALICIOUS_LINK,
                "status": CampaignStatus.ACTIVE,
                "launched_days_ago": 2,
                "profile": {
                    "open_rate": 0.70,
                    "click_of_open": 0.25,
                    "view_form_of_click": 0.80,
                    "submit_of_view": 0.35,
                    "report_rate": 0.30,
                    "safe_rate": 0.40,
                },
            },
        ]

        for spec in specs:
            dept = departments.get(spec["department"])
            template = templates.get(spec["scenario"])
            if dept is None or template is None:
                print(f"seed_campaigns: skipping {spec['name']} (missing dept/template).")
                continue
            approver = managers.get(str(dept.id))
            if approver is None:
                print(f"seed_campaigns: no department manager for {spec['department']}; skipping.")
                continue
            dept_employees = granted_in(spec["department"])
            if not dept_employees:
                print(f"seed_campaigns: no consented employees in {spec['department']}; skipping.")
                continue
            was_created = await _ensure_campaign(
                session,
                company=company,
                admin=admin,
                approver=approver,
                template=template,
                department=dept,
                employees=dept_employees,
                name=spec["name"],
                description=spec["description"],
                status=spec["status"],
                launched_days_ago=spec["launched_days_ago"],
                rng=rng,
                profile=spec["profile"],
            )
            created += int(was_created)

        # One pending-approval draft so the approve → launch demo flow is ready
        # to walk through (admin created it; the Operations manager can approve).
        ops = departments.get("Operations")
        ops_template = templates.get(ScenarioType.BUSINESS_EMAIL_COMPROMISE)
        ops_approver = managers.get(str(ops.id)) if ops is not None else None
        if ops is not None and ops_template is not None and ops_approver is not None:
            draft_targets = granted_in("Operations")[:4]
            if draft_targets:
                was_created = await _ensure_campaign(
                    session,
                    company=company,
                    admin=admin,
                    approver=ops_approver,
                    template=ops_template,
                    department=ops,
                    employees=draft_targets,
                    name="Q1 2027 Wire Transfer BEC Test",
                    description=(
                        "Draft campaign awaiting Operations manager approval — use it to "
                        "demonstrate the approval and launch workflow."
                    ),
                    status=CampaignStatus.DRAFT,
                    launched_days_ago=None,
                    rng=rng,
                    profile=None,
                )
                created += int(was_created)

        await session.commit()
        print(f"seed_campaigns: {created} demo campaign(s) created/ensured.")


async def main() -> None:
    await seed_campaigns()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
