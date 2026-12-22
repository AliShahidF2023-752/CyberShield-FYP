"""M15 tests: settings versioning (US-08), audit immutability (US-31),
notifications (US-32), report generation smoke (US-30), retention."""

from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models.audit_log import ActorType, AuditLog
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.company_settings import CompanySettings
from app.models.department import Department
from app.models.employee import Employee
from app.models.notification import Notification, NotificationType
from app.models.report_job import ReportType
from app.models.risk import RiskProfile
from app.models.security_event import EventType, SecurityEvent
from app.models.url_scan import URLScan
from app.models.user_account import UserAccount, UserRole
from app.schemas.settings import SettingsUpdate
from app.services.notifications import (
    create_notification,
    list_notifications,
    mark_all_read,
    mark_read,
)
from app.services.retention import run_retention
from app.services.settings_svc import SettingsService, SettingsValidationError

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"

MODELS_TO_CLEAR = [
    Notification,
    AuditLog,
    CompanySettings,
    RiskProfile,
    SecurityEvent,
    URLScan,
    Campaign,
    # Child tables referencing user_accounts must be cleared before
    # UserAccount itself (FK order) — assessment/learning/incident tests
    # leave progress/evidence rows behind.
    __import__("app.models.learning", fromlist=["LessonProgress"]).LessonProgress,
    __import__("app.models.learning", fromlist=["CourseProgress"]).CourseProgress,
    __import__("app.models.learning", fromlist=["Enrollment"]).Enrollment,
    __import__("app.models.twin", fromlist=["TwinEvidence"]).TwinEvidence,
    __import__("app.models.twin", fromlist=["TwinSnapshot"]).TwinSnapshot,
    # Assessment rows also reference user_accounts (assessment tests leave
    # attempts/results behind).
    __import__("app.models.assessment", fromlist=["AttemptAnswer"]).AttemptAnswer,
    __import__("app.models.assessment", fromlist=["AssessmentResult"]).AssessmentResult,
    __import__("app.models.assessment", fromlist=["ReassessmentSchedule"]).ReassessmentSchedule,
    __import__("app.models.assessment", fromlist=["AssessmentAttempt"]).AssessmentAttempt,
    # share_grants references both user_accounts and companies — clear it
    # before either parent (incident tests leave share_grants behind).
    __import__("app.models.identity", fromlist=["ShareGrant"]).ShareGrant,
    UserAccount,
    Employee,
    Department,
    Company,
]


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def org(session: AsyncSession):
    """A company with dept + employee + admin user."""
    for model in MODELS_TO_CLEAR:
        await session.execute(model.__table__.delete())
    await session.commit()

    company = Company(name="M15 Org", slug="m15-org", country="PK", timezone="Asia/Karachi")
    session.add(company)
    await session.flush()

    dept = Department(company_id=company.id, name="Finance", active=True)
    session.add(dept)
    await session.flush()

    employee = Employee(
        company_id=company.id,
        department_id=dept.id,
        name="M15 Employee",
        email="m15-emp@test.local",
    )
    session.add(employee)
    await session.flush()

    admin = UserAccount(
        company_id=company.id,
        department_id=dept.id,
        name="M15 Admin",
        email="m15-admin@test.local",
        password_hash="x",
        role=UserRole.COMPANY_ADMIN,
        active=True,
    )
    session.add(admin)
    await session.commit()
    return {"company": company, "dept": dept, "employee": employee, "admin": admin}


# ─── US-08: Settings versioning ────────────────────────────────────────


class TestSettingsVersioning:
    """US-08 AC1: versioned, audit-logged. AC2: invalid → nothing stored."""

    @pytest.mark.asyncio
    async def test_defaults_created_on_first_read(self, org, session):
        service = SettingsService(session)
        settings = await service.get_or_create_defaults(org["company"].id)
        assert settings.version == 1
        assert settings.retention_days == 365
        assert settings.is_current is True

    @pytest.mark.asyncio
    async def test_update_creates_new_version_row(self, org, session):
        """AC1: new version row per change — old rows preserved."""
        service = SettingsService(session)
        await service.get_or_create_defaults(org["company"].id)

        update = SettingsUpdate(retention_days=180, change_reason="compliance")
        new_settings = await service.update(org["company"].id, update, actor_id=org["admin"].id)
        await session.commit()

        assert new_settings.version == 2
        assert new_settings.retention_days == 180

        # Old version still exists (versioned, not updated)
        history = await service.get_history(org["company"].id)
        assert len(history) == 2
        versions = {s.version for s in history}
        assert versions == {1, 2}

        # Exactly one is_current
        currents = [s for s in history if s.is_current]
        assert len(currents) == 1
        assert currents[0].version == 2

    @pytest.mark.asyncio
    async def test_update_is_audit_logged(self, org, session):
        """AC1: every settings change is audit-logged."""
        service = SettingsService(session)
        await service.get_or_create_defaults(org["company"].id)

        update = SettingsUpdate(timezone="UTC")
        await service.update(org["company"].id, update, actor_id=org["admin"].id)
        await session.commit()

        audits = (
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.company_id == org["company"].id,
                        AuditLog.action == "settings.updated",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(audits) == 1
        assert audits[0].actor_id == org["admin"].id

    @pytest.mark.asyncio
    async def test_invalid_retention_rejected(self, org, session):
        """AC2: invalid values → error, nothing stored."""
        from pydantic import ValidationError

        service = SettingsService(session)
        await service.get_or_create_defaults(org["company"].id)

        # retention_days=5 violates the pydantic ge=30 bound at construction
        with pytest.raises((SettingsValidationError, ValidationError)):
            await service.update(
                org["company"].id,
                SettingsUpdate(retention_days=5),  # below 30-day minimum
                actor_id=org["admin"].id,
            )

        # Nothing stored beyond the defaults
        history = await service.get_history(org["company"].id)
        assert len(history) == 1


# ─── US-31: Audit immutability ─────────────────────────────────────────


class TestAuditImmutability:
    """US-31: append-only; no mutation API exists."""

    @pytest.mark.asyncio
    async def test_no_update_delete_endpoints(self):
        """AC1: the audit router exposes ONLY GET routes."""
        from app.api.v1.audit import router

        methods = set()
        for route in router.routes:
            methods.update(route.methods)
        assert methods <= {"GET"}, f"Non-GET audit endpoints exist: {methods}"

    @pytest.mark.asyncio
    async def test_append_works(self, org, session):
        """AC2: appending entries works."""
        entry = AuditLog(
            company_id=org["company"].id,
            actor_type=ActorType.USER_ACCOUNT,
            actor_id=org["admin"].id,
            action="test.append",
            occurred_at=datetime.now(UTC),
        )
        session.add(entry)
        await session.commit()

        found = (
            await session.execute(select(AuditLog).where(AuditLog.action == "test.append"))
        ).scalar_one()
        assert found.id is not None


# ─── US-32: Notifications ──────────────────────────────────────────────


class TestNotifications:
    """US-32 AC1: event → notification → mark read."""

    @pytest.mark.asyncio
    async def test_create_and_list(self, org, session):
        await create_notification(
            session,
            user_id=org["admin"].id,
            company_id=org["company"].id,
            notification_type="campaign_completed",
            title="Campaign finished",
            body="Q1 phishing simulation completed.",
        )
        await session.commit()

        notifications = await list_notifications(session, org["admin"].id, org["company"].id)
        assert len(notifications) == 1
        assert notifications[0].notification_type == NotificationType.CAMPAIGN_COMPLETED

    @pytest.mark.asyncio
    async def test_mark_read(self, org, session):
        await create_notification(
            session,
            org["admin"].id,
            org["company"].id,
            "report_ready",
            "Report ready",
        )
        await session.commit()

        notifications = await list_notifications(session, org["admin"].id, org["company"].id)
        assert notifications[0].read_at is None

        success = await mark_read(session, notifications[0].id, org["admin"].id, org["company"].id)
        await session.commit()
        assert success is True

        after = await list_notifications(
            session, org["admin"].id, org["company"].id, unread_only=True
        )
        assert len(after) == 0

    @pytest.mark.asyncio
    async def test_mark_all_read(self, org, session):
        for i in range(3):
            await create_notification(
                session,
                org["admin"].id,
                org["company"].id,
                "policy_changed",
                f"Policy change {i}",
            )
        await session.commit()

        count = await mark_all_read(session, org["admin"].id, org["company"].id)
        await session.commit()
        assert count == 3

    @pytest.mark.asyncio
    async def test_cross_user_invisible(self, org, session):
        """Notifications are user-scoped."""
        other = UserAccount(
            company_id=org["company"].id,
            department_id=org["dept"].id,
            name="Other",
            email="other@test.local",
            password_hash="x",
            role=UserRole.EMPLOYEE,
            active=True,
        )
        session.add(other)
        await session.commit()

        await create_notification(
            session,
            org["admin"].id,
            org["company"].id,
            "high_risk_employee",
            "Risk alert",
        )
        await session.commit()

        other_notifications = await list_notifications(session, other.id, org["company"].id)
        assert len(other_notifications) == 0


# ─── US-30: Report generation ──────────────────────────────────────────


class TestReportGeneration:
    """US-30: all 8 types generate; export audited; ESTIMATE header."""

    @pytest.mark.asyncio
    async def test_all_eight_types_generate_csv(self, org, session):
        """Smoke: every report type produces CSV on seed data."""
        from app.reports.generator import ReportGenerator

        # Seed minimal data
        profile = RiskProfile(
            company_id=org["company"].id,
            employee_id=org["employee"].id,
            overall_score=70,
            flagged=False,
        )
        session.add(profile)
        await session.commit()

        generator = ReportGenerator(session)
        # N13 added INDIVIDUAL_V2 / ORGANISATION_V2. The individual V2 report is
        # user-scoped (needs a user_id) and is covered by dedicated N13 tests
        # (test_reporting_v2_api.py); skip it in this legacy smoke test.
        for report_type in ReportType:
            if report_type in (ReportType.INDIVIDUAL_V2,):
                continue
            data = await generator.collect_data(org["company"].id, report_type, {})
            assert data.title, f"{report_type} produced no title"
            csv_text = generator.render_csv(data)
            assert len(csv_text) > 0, f"{report_type} produced empty CSV"

    @pytest.mark.asyncio
    async def test_cost_saving_has_estimate_header(self, org, session):
        """US-30 AC2: ESTIMATE label + formula + assumptions."""
        from app.reports.generator import ReportGenerator

        generator = ReportGenerator(session)
        data = await generator.collect_data(org["company"].id, ReportType.ESTIMATED_COST_SAVING, {})

        assert data.estimate_header is True
        assert "ESTIMATE" in data.title

        html = generator.render_html(data)
        assert "ESTIMATE" in html
        assert "Formula" in html or "formula" in html
        assert "Assumptions" in html or "assumptions" in html

    @pytest.mark.asyncio
    async def test_export_audited(self, org, session):
        """US-30 AC1: every export writes an audit entry."""
        from app.reports.generator import ReportGenerator

        generator = ReportGenerator(session)
        filepath, fmt = await generator.generate(
            company_id=org["company"].id,
            report_type=ReportType.ORGANISATION,
            parameters={},
            output_format="csv",
            actor_id=org["admin"].id,
        )
        await session.commit()

        audits = (
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.action == "report.exported",
                        AuditLog.company_id == org["company"].id,
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(audits) == 1
        assert audits[0].detail_json["format"] == "csv"


# ─── Retention job ─────────────────────────────────────────────────────


class TestRetention:
    """Retention: old rows removed, audit untouched."""

    @pytest.mark.asyncio
    async def test_old_events_removed_audit_kept(self, org, session):
        old_time = datetime.now(UTC) - timedelta(days=400)
        recent_time = datetime.now(UTC) - timedelta(days=10)

        # Old + recent security events
        for occurred in (old_time, recent_time):
            session.add(
                SecurityEvent(
                    company_id=org["company"].id,
                    employee_id=org["employee"].id,
                    event_type=EventType.CLICKED,
                    event_source="simulation_page",
                    occurred_at=occurred,
                )
            )

        # Audit log (never deleted)
        session.add(
            AuditLog(
                company_id=org["company"].id,
                actor_type=ActorType.SYSTEM,
                action="old.audit",
                occurred_at=old_time,
            )
        )
        await session.commit()

        summary = await run_retention(session)

        # Old event removed, recent kept, audit untouched
        remaining_events = (
            (
                await session.execute(
                    select(SecurityEvent).where(SecurityEvent.company_id == org["company"].id)
                )
            )
            .scalars()
            .all()
        )
        assert len(remaining_events) == 1  # only the recent one

        remaining_audits = (
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.company_id == org["company"].id,
                        AuditLog.action == "old.audit",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(remaining_audits) == 1  # audit NEVER deleted

        assert summary["audit_logs"] == 0
