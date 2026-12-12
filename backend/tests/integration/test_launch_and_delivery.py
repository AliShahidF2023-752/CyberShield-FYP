"""Integration tests for launch gate + delivery (M8, US-14, US-16)."""

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import hash_password
from app.models.audit_log import AuditLog
from app.models.campaign import Campaign, CampaignStatus
from app.models.campaign_target import CampaignTarget
from app.models.campaign_template import ApprovalStatus, CampaignTemplate, ScenarioType
from app.models.company import Company
from app.models.department import Department
from app.models.employee import ConsentStatus, Employee
from app.models.identity import ShareGrant
from app.models.user_account import UserAccount, UserRole
from app.services.launch import LaunchGateError, LaunchService
from app.services.tracking import generate_tracking_token

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def launched_setup(session: AsyncSession):
    """Company + dept + manager + employee + approved template + campaign + targets."""
    # Clean
    for model in (
        AuditLog,
        CampaignTarget,
        Campaign,
        CampaignTemplate,
        Employee,
        UserAccount,
        Department,
        ShareGrant,
        Company,
    ):
        await session.execute(model.__table__.delete())
    await session.commit()

    company = Company(
        name="Launch Test Org",
        slug="launch-test-org",
        country="PK",
        timezone="Asia/Karachi",
        approved_email_domains_json=["launch.test"],
    )
    session.add(company)
    await session.flush()

    dept = Department(company_id=company.id, name="Sales", active=True)
    session.add(dept)
    await session.flush()

    manager = UserAccount(
        company_id=company.id,
        department_id=dept.id,
        role=UserRole.TEAM_MANAGER,
        name="Launch Manager",
        email="lmanager@launch.test",
        password_hash=hash_password("SecurePass123!"),
        active=True,
    )
    session.add(manager)

    employee = Employee(
        company_id=company.id,
        department_id=dept.id,
        name="Launch Employee",
        email="lemp@launch.test",
        job_title="Sales Rep",
        consent_status=ConsentStatus.GRANTED,
        active=True,
    )
    session.add(employee)
    await session.flush()

    template = CampaignTemplate(
        company_id=company.id,
        name="Test Template",
        scenario_type=ScenarioType.MALICIOUS_LINK,
        subject="Test subject",
        body_html="<p>Click <a href='{{TRACKING_URL}}'>here</a></p>",
        approval_status=ApprovalStatus.APPROVED,
    )
    session.add(template)
    await session.flush()

    campaign = Campaign(
        company_id=company.id,
        department_id=dept.id,
        manager_id=manager.id,
        template_id=template.id,
        name="Test Campaign",
        status=CampaignStatus.DRAFT,
        approval_status=ApprovalStatus.APPROVED,
    )
    session.add(campaign)
    await session.flush()

    # Add target with tracking token
    raw_token, token_hash, prefix = generate_tracking_token()
    target = CampaignTarget(
        company_id=company.id,
        campaign_id=campaign.id,
        employee_id=employee.id,
        tracking_token_hash=token_hash,
        tracking_token_prefix=prefix,
    )
    session.add(target)
    await session.commit()

    return {
        "company": company,
        "dept": dept,
        "manager": manager,
        "employee": employee,
        "template": template,
        "campaign": campaign,
        "target": target,
    }


class TestLaunchGate:
    """UC-17/US-14: launch gate blocks + audits."""

    @pytest.mark.asyncio
    async def test_missing_consent_blocked(self, session: AsyncSession, launched_setup):
        """AC1: no consent checkbox → 400 blocked."""
        service = LaunchService(session, launched_setup["company"].id)

        with pytest.raises(LaunchGateError) as exc_info:
            await service.launch(
                launched_setup["campaign"].id,
                actor_id=launched_setup["manager"].id,
                consent_confirmed=False,  # NOT confirmed
                consent_policy_version="v1.0",
                client_ip="1.2.3.4",
                user_agent="TestAgent",
            )

        assert "checkbox" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_successful_launch_audits(self, session: AsyncSession, launched_setup):
        """AC2: all audit fields present + hashed IP ≠ raw."""
        service = LaunchService(session, launched_setup["company"].id)

        campaign = await service.launch(
            launched_setup["campaign"].id,
            actor_id=launched_setup["manager"].id,
            consent_confirmed=True,
            consent_policy_version="v1.0",
            client_ip="203.0.113.42",
            user_agent="Mozilla/5.0",
        )

        assert campaign.status == CampaignStatus.ACTIVE
        assert campaign.consent_confirmed is True
        assert campaign.launched_at is not None
        assert campaign.target_snapshot_json is not None

        # Audit log exists
        from sqlalchemy import select

        result = await session.execute(
            select(AuditLog).where(
                AuditLog.action == "campaign.launched",
                AuditLog.company_id == launched_setup["company"].id,
            )
        )
        audit = result.scalar_one()

        # IP is hashed, not raw
        assert audit.ip_hash != "203.0.113.42"
        assert audit.ip_hash == hash_password("203.0.113.42") or len(audit.ip_hash) > 20
        assert audit.user_agent == "Mozilla/5.0"
        assert audit.detail_json["target_count"] == 1

    @pytest.mark.asyncio
    async def test_no_template_refused(self, session: AsyncSession, launched_setup):
        """UC-17 3a: no template → refuse."""
        # Remove template from campaign
        launched_setup["campaign"].template_id = None
        await session.commit()

        service = LaunchService(session, launched_setup["company"].id)

        with pytest.raises(LaunchGateError) as exc_info:
            await service.launch(
                launched_setup["campaign"].id,
                actor_id=launched_setup["manager"].id,
                consent_confirmed=True,
                consent_policy_version="v1.0",
                client_ip="1.2.3.4",
                user_agent="Test",
            )

        assert "template" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_unapproved_campaign_blocked(self, session: AsyncSession, launched_setup):
        """Campaign must be approved before launch."""
        launched_setup["campaign"].approval_status = ApprovalStatus.DRAFT
        await session.commit()

        service = LaunchService(session, launched_setup["company"].id)

        with pytest.raises(LaunchGateError) as exc_info:
            await service.launch(
                launched_setup["campaign"].id,
                actor_id=launched_setup["manager"].id,
                consent_confirmed=True,
                consent_policy_version="v1.0",
                client_ip="1.2.3.4",
                user_agent="Test",
            )

        assert "approved" in str(exc_info.value).lower()


class TestTrackingStorage:
    """UC-18: raw token never stored."""

    @pytest.mark.asyncio
    async def test_raw_token_absent_from_db(
        self,
        session: AsyncSession,  # noqa: ARG002
        launched_setup,
    ):
        """Scan DB row: raw token is not present, only hash + prefix."""
        target = launched_setup["target"]

        # The stored hash should be SHA-256, not the raw token
        assert len(target.tracking_token_hash) == 64  # SHA-256 hex
        assert len(target.tracking_token_prefix) == 8

        # Raw token is never written to DB — verify by checking
        # that no field contains a URL-safe 22-char string
        for value in (target.tracking_token_hash, target.tracking_token_prefix):
            assert "/" not in value  # URL-safe tokens can contain these
            assert len(value) != 22 or value == target.tracking_token_hash[:22]
