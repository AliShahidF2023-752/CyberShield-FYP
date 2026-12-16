"""Integration tests for public simulation routes + events (M9, US-17/18/19)."""

from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models.campaign import Campaign, CampaignStatus
from app.models.campaign_target import CampaignTarget
from app.models.campaign_template import ApprovalStatus, CampaignTemplate, ScenarioType
from app.models.company import Company
from app.models.department import Department
from app.models.employee import ConsentStatus, Employee
from app.models.security_event import EventType, SecurityEvent
from app.models.user_account import UserAccount
from app.services.events import EventService
from app.services.public_sim import PublicSimService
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
async def sim_setup(session: AsyncSession):
    """Company + dept + employee + template + campaign + target with valid token."""
    for model in (
        SecurityEvent,
        CampaignTarget,
        Campaign,
        CampaignTemplate,
        Employee,
        UserAccount,
        Department,
        Company,
    ):
        await session.execute(model.__table__.delete())
    await session.commit()

    company = Company(
        name="Sim Test Org",
        slug="sim-test-org",
        country="PK",
        timezone="Asia/Karachi",
        approved_email_domains_json=["sim.test"],
    )
    session.add(company)
    await session.flush()

    dept = Department(company_id=company.id, name="IT", active=True)
    session.add(dept)
    await session.flush()

    employee = Employee(
        company_id=company.id,
        department_id=dept.id,
        name="Sim Employee",
        email="semp@sim.test",
        job_title="Analyst",
        consent_status=ConsentStatus.GRANTED,
        active=True,
    )
    session.add(employee)
    await session.flush()

    template = CampaignTemplate(
        company_id=company.id,
        name="Sim Template",
        scenario_type=ScenarioType.CREDENTIAL_HARVEST,
        subject="Sim subject",
        body_html="<p>Click <a href='{{TRACKING_URL}}'>here</a></p>",
        red_flags_json=["Urgency", "Suspicious link"],
        educational_summary="This simulates credential harvesting.",
        approval_status=ApprovalStatus.APPROVED,
    )
    session.add(template)
    await session.flush()

    campaign = Campaign(
        company_id=company.id,
        department_id=dept.id,
        template_id=template.id,
        name="Sim Campaign",
        status=CampaignStatus.ACTIVE,
        approval_status=ApprovalStatus.APPROVED,
    )
    session.add(campaign)
    await session.flush()

    raw_token, token_hash, prefix = generate_tracking_token()
    target = CampaignTarget(
        company_id=company.id,
        campaign_id=campaign.id,
        employee_id=employee.id,
        tracking_token_hash=token_hash,
        tracking_token_prefix=prefix,
        expires_at=datetime.now(UTC) + timedelta(days=14),
    )
    session.add(target)
    await session.commit()

    return {
        "company": company,
        "employee": employee,
        "template": template,
        "campaign": campaign,
        "target": target,
        "raw_token": raw_token,
        "prefix": prefix,
    }


class TestTokenValidation:
    """UC-19: token validation — invalid/expired → neutral, nothing recorded."""

    @pytest.mark.asyncio
    async def test_valid_token(self, session: AsyncSession, sim_setup):
        service = PublicSimService(session)
        result = await service.validate_token(sim_setup["prefix"], sim_setup["raw_token"])

        assert result.valid is True
        assert result.target is not None
        assert result.campaign is not None

    @pytest.mark.asyncio
    async def test_wrong_prefix_rejected(self, session: AsyncSession, sim_setup):
        service = PublicSimService(session)
        result = await service.validate_token("wrongpre", sim_setup["raw_token"])

        assert result.valid is False
        assert result.reason == "unknown_prefix"

    @pytest.mark.asyncio
    async def test_wrong_token_rejected(self, session: AsyncSession, sim_setup):
        service = PublicSimService(session)
        result = await service.validate_token(sim_setup["prefix"], "wrongtoken12345678901234")

        assert result.valid is False
        assert result.reason == "hash_mismatch"

    @pytest.mark.asyncio
    async def test_expired_token_rejected(self, session: AsyncSession, sim_setup):
        # Expire the target
        sim_setup["target"].expires_at = datetime.now(UTC) - timedelta(days=1)
        await session.commit()

        service = PublicSimService(session)
        result = await service.validate_token(sim_setup["prefix"], sim_setup["raw_token"])

        assert result.valid is False
        assert result.reason == "expired"


class TestEventDedupe:
    """UC-20 AC1: 5-second dedupe window."""

    @pytest.mark.asyncio
    async def test_dedupe_within_window(self, session: AsyncSession, sim_setup):
        """Same (target, event_type) within 5s → no new row, refresh occurred_at."""
        service = EventService(session, sim_setup["company"].id)

        # First event
        e1 = await service.record_event(
            target_id=sim_setup["target"].id,
            employee_id=sim_setup["employee"].id,
            event_type=EventType.CLICKED,
        )
        await session.commit()

        # Second event immediately (within 5s window)
        e2 = await service.record_event(
            target_id=sim_setup["target"].id,
            employee_id=sim_setup["employee"].id,
            event_type=EventType.CLICKED,
        )
        await session.commit()

        # Should be the SAME row (deduped), not a new one
        assert e1.id == e2.id

        # Count rows: should be 1
        from sqlalchemy import func, select

        result = await session.execute(
            select(func.count(SecurityEvent.id)).where(
                SecurityEvent.campaign_target_id == sim_setup["target"].id,
                SecurityEvent.event_type == EventType.CLICKED,
            )
        )
        count = result.scalar()
        assert count == 1

    @pytest.mark.asyncio
    async def test_different_event_types_not_deduped(self, session: AsyncSession, sim_setup):
        """Different event types → separate rows."""
        service = EventService(session, sim_setup["company"].id)

        await service.record_event(
            target_id=sim_setup["target"].id,
            employee_id=sim_setup["employee"].id,
            event_type=EventType.OPENED,
        )
        await service.record_event(
            target_id=sim_setup["target"].id,
            employee_id=sim_setup["employee"].id,
            event_type=EventType.CLICKED,
        )
        await session.commit()

        from sqlalchemy import func, select

        result = await session.execute(
            select(func.count(SecurityEvent.id)).where(
                SecurityEvent.campaign_target_id == sim_setup["target"].id,
            )
        )
        count = result.scalar()
        assert count == 2


class TestEventStorage:
    """UC-20: append-only + hashed IP; raw IP absent."""

    @pytest.mark.asyncio
    async def test_ip_is_hashed(self, session: AsyncSession, sim_setup):
        """IP stored as salted hash, never raw."""
        service = EventService(session, sim_setup["company"].id)

        event = await service.record_event(
            target_id=sim_setup["target"].id,
            employee_id=sim_setup["employee"].id,
            event_type=EventType.OPENED,
            client_ip="198.51.100.77",
        )
        await session.commit()

        assert event.ip_hash is not None
        assert event.ip_hash != "198.51.100.77"  # Not raw
        assert len(event.ip_hash) > 20  # Hash is long

    @pytest.mark.asyncio
    async def test_credential_form_metadata_no_typed_values(self, session: AsyncSession, sim_setup):
        """US-17 AC2: metadata contains only {"form_submitted": true}."""
        service = EventService(session, sim_setup["company"].id)

        event = await service.record_event(
            target_id=sim_setup["target"].id,
            employee_id=sim_setup["employee"].id,
            event_type=EventType.CREDENTIAL_FORM_SUBMITTED,
            metadata={"form_submitted": True},  # ONLY this — no typed values
        )
        await session.commit()

        assert event.metadata_json == {"form_submitted": True}
        # Assert no username/password keys
        assert "username" not in event.metadata_json
        assert "password" not in event.metadata_json


class TestTargetStatusUpdates:
    """Target status columns updated on events."""

    @pytest.mark.asyncio
    async def test_opened_sets_opened_at(self, session: AsyncSession, sim_setup):
        service = EventService(session, sim_setup["company"].id)

        await service.record_event(
            target_id=sim_setup["target"].id,
            employee_id=sim_setup["employee"].id,
            event_type=EventType.OPENED,
        )
        await session.commit()

        # Refresh target
        from sqlalchemy import select

        result = await session.execute(
            select(CampaignTarget).where(CampaignTarget.id == sim_setup["target"].id)
        )
        target = result.scalar_one()
        assert target.opened_at is not None

    @pytest.mark.asyncio
    async def test_clicked_sets_first_and_last(self, session: AsyncSession, sim_setup):
        service = EventService(session, sim_setup["company"].id)

        await service.record_event(
            target_id=sim_setup["target"].id,
            employee_id=sim_setup["employee"].id,
            event_type=EventType.CLICKED,
        )
        await session.commit()

        from sqlalchemy import select

        result = await session.execute(
            select(CampaignTarget).where(CampaignTarget.id == sim_setup["target"].id)
        )
        target = result.scalar_one()
        assert target.first_clicked_at is not None
        assert target.last_clicked_at is not None


class TestLandingRecordsClick:
    """The email's tracking link lands on /s/{token}; that request is the click.

    Regression: the landing route used to record only 'opened', so click-rate
    KPIs, the results funnel and the risk engine never saw a click.
    """

    @pytest.mark.asyncio
    async def test_landing_records_open_and_click(
        self, client, session: AsyncSession, sim_setup, monkeypatch
    ):
        # Don't dispatch a Celery risk task from a test (Redis not required).
        monkeypatch.setattr("app.api.public.on_event", lambda _event: None)

        from sqlalchemy import select

        token_path = f"{sim_setup['prefix']}.{sim_setup['raw_token']}"
        response = await client.get(f"/s/{token_path}")
        assert response.status_code == 200

        rows = (
            (
                await session.execute(
                    select(SecurityEvent).where(
                        SecurityEvent.campaign_target_id == sim_setup["target"].id
                    )
                )
            )
            .scalars()
            .all()
        )
        event_types = [row.event_type for row in rows]
        assert EventType.CLICKED in event_types
        assert event_types.count(EventType.OPENED) == 1
        assert event_types.count(EventType.CLICKED) == 1

        await session.refresh(sim_setup["target"])
        assert sim_setup["target"].opened_at is not None
        assert sim_setup["target"].first_clicked_at is not None

        # A rapid repeat hit is de-duplicated (UC-20 AC1).
        assert (await client.get(f"/s/{token_path}")).status_code == 200
        rows = (
            (
                await session.execute(
                    select(SecurityEvent).where(
                        SecurityEvent.campaign_target_id == sim_setup["target"].id,
                        SecurityEvent.event_type == EventType.CLICKED,
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 1
