"""Backend tests for the M13 browser extension API + privacy (US-37, spec rule 7)."""

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models.browser import BrowserEnrollment, BrowserSecurityEvent
from app.models.company import Company
from app.models.department import Department
from app.models.employee import ConsentStatus, Employee
from app.models.user_account import UserAccount, UserRole
from app.services.browser import BrowserService, compute_domain_hash, hash_enrollment_token

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"


class TestDomainHash:
    """Spec rule 7: salted domain hash, deterministic + salt-sensitive."""

    def test_deterministic(self):
        h1 = compute_domain_hash("salt123", "example.com")
        h2 = compute_domain_hash("salt123", "example.com")
        assert h1 == h2

    def test_salt_sensitive(self):
        h1 = compute_domain_hash("salt_a", "example.com")
        h2 = compute_domain_hash("salt_b", "example.com")
        assert h1 != h2

    def test_case_insensitive_domain(self):
        h1 = compute_domain_hash("salt", "Example.COM")
        h2 = compute_domain_hash("salt", "example.com")
        assert h1 == h2

    def test_hash_length(self):
        h = compute_domain_hash("salt", "example.com")
        assert len(h) == 64  # SHA-256 hex


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def browser_setup(session: AsyncSession):
    """Company + employee + user for browser tests."""
    for model in (
        BrowserSecurityEvent,
        BrowserEnrollment,
        UserAccount,
        Employee,
        Department,
        Company,
    ):
        await session.execute(model.__table__.delete())
    await session.commit()

    company = Company(
        name="Browser Test Org",
        slug="browser-test-org",
        country="PK",
        timezone="Asia/Karachi",
    )
    session.add(company)
    await session.flush()

    dept = Department(company_id=company.id, name="IT", active=True)
    session.add(dept)
    await session.flush()

    employee = Employee(
        company_id=company.id,
        department_id=dept.id,
        name="Browser User",
        email="browser@browser.test",
        consent_status=ConsentStatus.GRANTED,
        active=True,
    )
    session.add(employee)
    await session.flush()

    user = UserAccount(
        company_id=company.id,
        department_id=dept.id,
        role=UserRole.EMPLOYEE,
        name="Browser User",
        email="browser@browser.test",
        password_hash="x",
        active=True,
    )
    session.add(user)
    await session.commit()

    return {
        "company": company,
        "employee": employee,
        "user": user,
        "session": session,
    }


class TestEnrolment:
    """US-37: consent-gated enrolment, hash-only token storage."""

    @pytest.mark.asyncio
    async def test_consent_declined_stores_nothing(self, session: AsyncSession, browser_setup):
        """US-37 AC1: consent declined → nothing stored."""
        service = BrowserService(session)

        enrollment, error = await service.enrol(
            employee_id=browser_setup["employee"].id,
            raw_token="test-token-12345",
            extension_instance_id="inst-001",
            consent_confirmed=False,  # DECLINED
        )

        assert enrollment is None
        assert "Consent not confirmed" in (error or "")

        # Verify nothing in DB
        from sqlalchemy import func, select

        count = (await session.execute(select(func.count(BrowserEnrollment.id)))).scalar()
        assert count == 0

    @pytest.mark.asyncio
    async def test_consent_granted_stores_hashed_token(self, session: AsyncSession, browser_setup):
        """Token stored hashed, never raw."""
        service = BrowserService(session)
        raw_token = "test-token-12345"

        enrollment, error = await service.enrol(
            employee_id=browser_setup["employee"].id,
            raw_token=raw_token,
            extension_instance_id="inst-001",
            consent_confirmed=True,
        )

        assert error is None
        assert enrollment is not None
        # Token hash stored, not raw
        assert enrollment.enrollment_token_hash != raw_token
        assert enrollment.enrollment_token_hash == hash_enrollment_token(raw_token)
        assert len(enrollment.enrollment_token_hash) == 64

    @pytest.mark.asyncio
    async def test_re_enrol_updates_instance(self, session: AsyncSession, browser_setup):
        """Re-enrol with same token updates the instance."""
        service = BrowserService(session)

        await service.enrol(
            employee_id=browser_setup["employee"].id,
            raw_token="test-token-12345",
            extension_instance_id="inst-old",
            consent_confirmed=True,
        )
        await session.commit()

        enrollment, error = await service.enrol(
            employee_id=browser_setup["employee"].id,
            raw_token="test-token-12345",
            extension_instance_id="inst-new",
            consent_confirmed=True,
        )

        assert error is None
        assert enrollment.extension_instance_id == "inst-new"


class TestEnrollmentTokenIssuance:
    """Employee-issued one-time tokens (dashboard flow): hash-only storage."""

    @pytest.mark.asyncio
    async def test_issue_token_stores_hash_only(self, session: AsyncSession, browser_setup):
        """Raw token returned once; only its SHA-256 hash is stored."""
        service = BrowserService(session)

        raw_token, error = await service.issue_enrollment_token(
            employee_id=browser_setup["employee"].id
        )
        await session.commit()

        assert error is None
        assert len(raw_token) == 32  # secrets.token_hex(16)

        from sqlalchemy import select

        row = (
            await session.execute(
                select(BrowserEnrollment).where(
                    BrowserEnrollment.employee_id == browser_setup["employee"].id
                )
            )
        ).scalar_one()
        # Raw token never stored; hash is
        assert row.issued_token_hash == hash_enrollment_token(raw_token)
        assert row.issued_token_hash != raw_token

    @pytest.mark.asyncio
    async def test_enrol_with_issued_token(self, session: AsyncSession, browser_setup):
        """A dashboard-issued token enrols the extension (consent granted)."""
        service = BrowserService(session)

        raw_token, error = await service.issue_enrollment_token(
            employee_id=browser_setup["employee"].id
        )
        await session.commit()
        assert error is None

        enrollment, error = await service.enrol(
            employee_id=browser_setup["employee"].id,
            raw_token=raw_token,
            extension_instance_id="inst-issued-001",
            consent_confirmed=True,
        )
        await session.commit()

        assert error is None
        assert enrollment is not None
        assert enrollment.extension_instance_id == "inst-issued-001"
        assert enrollment.consent_confirmed is True

    @pytest.mark.asyncio
    async def test_enrol_with_issued_token_consent_declined(
        self, session: AsyncSession, browser_setup
    ):
        """US-37 AC1: consent declined on issued-token enrol → nothing stored."""
        service = BrowserService(session)

        raw_token, _ = await service.issue_enrollment_token(
            employee_id=browser_setup["employee"].id
        )
        await session.commit()

        enrollment, error = await service.enrol(
            employee_id=browser_setup["employee"].id,
            raw_token=raw_token,
            extension_instance_id="inst-001",
            consent_confirmed=False,
        )

        assert enrollment is None
        assert "Consent not confirmed" in (error or "")

    @pytest.mark.asyncio
    async def test_reissue_replaces_previous_token(self, session: AsyncSession, browser_setup):
        """Re-issuing replaces the old token hash (old token stops working)."""
        service = BrowserService(session)

        first, _ = await service.issue_enrollment_token(employee_id=browser_setup["employee"].id)
        await session.commit()
        second, _ = await service.issue_enrollment_token(employee_id=browser_setup["employee"].id)
        await session.commit()

        assert first != second

        # Old token no longer enrols
        enrollment, error = await service.enrol(
            employee_id=browser_setup["employee"].id,
            raw_token=first,
            extension_instance_id="inst-old",
            consent_confirmed=True,
        )
        assert enrollment is None

        # New token works
        enrollment, error = await service.enrol(
            employee_id=browser_setup["employee"].id,
            raw_token=second,
            extension_instance_id="inst-new",
            consent_confirmed=True,
        )
        assert error is None
        assert enrollment is not None
        assert enrollment.extension_instance_id == "inst-new"


class TestEventBatch:
    """Event batching + privacy enforcement."""

    @pytest.mark.asyncio
    async def test_batch_records_events(self, session: AsyncSession, browser_setup):
        """Batch of 3 events → 3 rows."""
        service = BrowserService(session)

        events = [
            {"event_type": "warning_shown", "domain_hash": "a" * 64},
            {"event_type": "safe_decision", "domain_hash": "b" * 64},
            {"event_type": "threat_reported", "domain_hash": "c" * 64},
        ]

        recorded = await service.record_event_batch(
            company_id=browser_setup["company"].id,
            employee_id=browser_setup["employee"].id,
            extension_instance_id="inst-001",
            events=events,
        )
        await session.commit()

        assert recorded == 3

        from sqlalchemy import func, select

        count = (await session.execute(select(func.count(BrowserSecurityEvent.id)))).scalar()
        assert count == 3

    @pytest.mark.asyncio
    async def test_url_fields_rejected(self, session: AsyncSession, browser_setup):
        """SECURITY: payload with URL-like field → rejected."""
        service = BrowserService(session)

        events = [
            {
                "event_type": "warning_shown",
                "domain_hash": "a" * 64,
                "url": "http://evil.com/phish",  # FORBIDDEN
            },
        ]

        with pytest.raises(ValueError, match="forbidden URL-like"):
            await service.record_event_batch(
                company_id=browser_setup["company"].id,
                employee_id=browser_setup["employee"].id,
                extension_instance_id="inst-001",
                events=events,
            )

    @pytest.mark.asyncio
    async def test_path_query_fields_rejected(self, session: AsyncSession, browser_setup):
        """SECURITY: path/query fields rejected too."""
        service = BrowserService(session)

        for forbidden_field in ("path", "query", "full_url", "href", "link"):
            events = [
                {
                    "event_type": "warning_shown",
                    "domain_hash": "a" * 64,
                    forbidden_field: "something",
                },
            ]
            with pytest.raises(ValueError, match="forbidden"):
                await service.record_event_batch(
                    company_id=browser_setup["company"].id,
                    employee_id=browser_setup["employee"].id,
                    extension_instance_id="inst-001",
                    events=events,
                )


class TestPolicyIsolation:
    """Cross-company policy isolation."""

    @pytest.mark.asyncio
    async def test_policy_scoped_to_company(self, session: AsyncSession, browser_setup):
        """Policy salt derived from company_id — different companies differ."""
        service = BrowserService(session)

        policy1 = await service.get_policy(browser_setup["company"].id)

        # Create a second company
        company2 = Company(
            name="Other Org",
            slug="other-org",
            country="PK",
            timezone="Asia/Karachi",
        )
        session.add(company2)
        await session.commit()

        policy2 = await service.get_policy(company2.id)

        assert policy1["salt"] != policy2["salt"]

    @pytest.mark.asyncio
    async def test_verdict_scoped_to_company(self, session: AsyncSession, browser_setup):
        """Verdict query only sees the company's own events."""
        service = BrowserService(session)

        # Record an event for company 1
        await service.record_event_batch(
            company_id=browser_setup["company"].id,
            employee_id=browser_setup["employee"].id,
            extension_instance_id="inst-001",
            events=[{"event_type": "threat_reported", "domain_hash": "d" * 64}],
        )
        await session.commit()

        # Query as company 1 → should see the event
        verdict1 = await service.query_verdict(browser_setup["company"].id, "d" * 64)
        assert verdict1["verdict"] == "malicious"

        # Query as company 2 → should NOT see it
        company2 = Company(
            name="Other Org 2",
            slug="other-org-2",
            country="PK",
            timezone="Asia/Karachi",
        )
        session.add(company2)
        await session.commit()

        verdict2 = await service.query_verdict(company2.id, "d" * 64)
        assert verdict2["verdict"] == "unknown"

    @pytest.mark.asyncio
    async def test_telemetry_does_not_erase_reported_verdict(
        self, session: AsyncSession, browser_setup
    ):
        """A later warning display or safe action cannot erase a threat report."""
        service = BrowserService(session)
        company_id = browser_setup["company"].id
        employee_id = browser_setup["employee"].id

        await service.record_event_batch(
            company_id=company_id,
            employee_id=employee_id,
            extension_instance_id="inst-001",
            events=[
                {"event_type": "threat_reported", "domain_hash": "r" * 64},
                {"event_type": "warning_shown", "domain_hash": "r" * 64},
                {"event_type": "safe_decision", "domain_hash": "r" * 64},
            ],
        )
        await session.commit()

        verdict = await service.query_verdict(company_id, "r" * 64)
        assert verdict == {"verdict": "malicious", "action": "block"}
