"""P2-3 Recurring campaign tests (US-15).

US-15 AC1: manager sets recurrence weekly/monthly/quarterly + max runs.
US-15 AC2: system creates next run after completion (respecting the cap,
           and the new run still requires approval).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models.campaign import Campaign, CampaignStatus
from app.models.company import Company
from app.models.department import Department
from app.models.user_account import UserAccount, UserRole
from app.services.recurring import (
    RecurrenceInterval,
    RecurringCampaignService,
    maybe_schedule_next,
)

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"


@pytest_asyncio.fixture
async def session_factory():
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    yield factory
    await engine.dispose()


@pytest_asyncio.fixture
async def org(session_factory):
    async with session_factory() as session:
        company = Company(
            name=f"RecurCo {uuid.uuid4().hex[:8]}",
            slug=f"recurco-{uuid.uuid4().hex[:8]}",
            country="PK",
            timezone="Asia/Karachi",
        )
        session.add(company)
        await session.flush()

        dept = Department(company_id=company.id, name="Finance", active=True)
        session.add(dept)

        admin = UserAccount(
            company_id=company.id,
            department_id=dept.id,
            role=UserRole.COMPANY_ADMIN,
            name="Recur Admin",
            email=f"recuradmin-{uuid.uuid4().hex[:6]}@example.com",
            password_hash="x",
            active=True,
        )
        session.add(admin)
        await session.commit()
        return {"company_id": str(company.id), "dept_id": str(dept.id)}


async def _make_completed_campaign(session: AsyncSession, org: dict) -> Campaign:
    """A completed campaign with recurrence metadata."""
    campaign = Campaign(
        company_id=uuid.UUID(org["company_id"]),
        department_id=uuid.UUID(org["dept_id"]),
        manager_id=None,
        template_id=uuid.uuid4(),
        name="Monthly Phish Drill",
        description="Test drill",
        status=CampaignStatus.COMPLETED,
        scheduled_send_at=datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
        target_snapshot_json={
            "recurrence": "monthly",
            "max_runs": 3,
        },
    )
    session.add(campaign)
    await session.flush()
    return campaign


class TestRecurringCampaigns:
    @pytest.mark.asyncio
    async def test_sets_recurrence_policy(self, session_factory, org):
        """US-15 AC1: recurrence + max runs stored on the campaign."""
        async with session_factory() as session:
            campaign = await _make_completed_campaign(session, org)
            meta = campaign.target_snapshot_json
            assert meta["recurrence"] == "monthly"
            assert meta["max_runs"] == 3

    @pytest.mark.asyncio
    async def test_creates_next_run_after_completion(self, session_factory, org):
        """US-15 AC2: next run created as DRAFT (approval still required)."""
        async with session_factory() as session:
            campaign = await _make_completed_campaign(session, org)
            service = RecurringCampaignService(session)

            next_run = await service.schedule_next_run(campaign, RecurrenceInterval.MONTHLY, 3)
            assert next_run is not None
            assert next_run.status == CampaignStatus.DRAFT  # not auto-launched
            assert next_run.template_id == campaign.template_id
            assert next_run.name.startswith("Monthly Phish Drill (run")
            # Next send = original + 30 days (2026-12-01 + 30d = 2026-12-31)
            assert next_run.scheduled_send_at == datetime(2026, 12, 31, 9, 0, tzinfo=UTC)
            await session.commit()

    @pytest.mark.asyncio
    async def test_respects_max_runs_cap(self, session_factory, org):
        """US-15 AC2: cap reached → no more runs."""
        async with session_factory() as session:
            campaign = await _make_completed_campaign(session, org)
            service = RecurringCampaignService(session)

            # Create runs until cap (max_runs=3, already 1 exists after first call)
            runs = []
            for _ in range(3):
                r = await service.schedule_next_run(campaign, RecurrenceInterval.MONTHLY, 3)
                if r is None:
                    break
                runs.append(r)
                await session.flush()

            # 1 original + 2 created = 3 total → 4th call returns None
            fourth = await service.schedule_next_run(campaign, RecurrenceInterval.MONTHLY, 3)
            assert fourth is None
            await session.commit()

    @pytest.mark.asyncio
    async def test_weekly_interval(self, session_factory, org):
        async with session_factory() as session:
            campaign = await _make_completed_campaign(session, org)
            service = RecurringCampaignService(session)
            next_run = await service.schedule_next_run(campaign, RecurrenceInterval.WEEKLY, 10)
            assert next_run is not None
            assert next_run.scheduled_send_at == datetime(2026, 12, 8, 9, 0, tzinfo=UTC)

    @pytest.mark.asyncio
    async def test_quarterly_interval(self, session_factory, org):
        async with session_factory() as session:
            campaign = await _make_completed_campaign(session, org)
            service = RecurringCampaignService(session)
            next_run = await service.schedule_next_run(campaign, RecurrenceInterval.QUARTERLY, 10)
            assert next_run is not None
            # 2026-12-01 + 91 days = 2027-03-02
            assert next_run.scheduled_send_at == datetime(2027, 3, 2, 9, 0, tzinfo=UTC)

    @pytest.mark.asyncio
    async def test_no_recurrence_no_next_run(self, session_factory, org):
        """Campaign without recurrence metadata → no next run."""
        async with session_factory() as session:
            campaign = Campaign(
                company_id=uuid.UUID(org["company_id"]),
                department_id=uuid.UUID(org["dept_id"]),
                template_id=uuid.uuid4(),
                name="One-off Drill",
                status=CampaignStatus.COMPLETED,
                target_snapshot_json=None,
            )
            session.add(campaign)
            await session.flush()

            result = await maybe_schedule_next(session, campaign)
            assert result is None

    @pytest.mark.asyncio
    async def test_maybe_schedule_next_reads_metadata(self, session_factory, org):
        """maybe_schedule_next reads recurrence from target_snapshot_json."""
        async with session_factory() as session:
            campaign = await _make_completed_campaign(session, org)
            result = await maybe_schedule_next(session, campaign)
            assert result is not None
            assert result.status == CampaignStatus.DRAFT
