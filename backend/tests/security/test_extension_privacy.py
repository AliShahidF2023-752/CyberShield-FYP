"""Security tests for browser extension privacy (M13, spec rule 7).

Asserts: API rejects any payload containing URL-like fields;
enrolment stores only hashed tokens; events store only domain hashes.
"""

import pytest
import pytest_asyncio
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.v1.browser import EventBatchItem, VerdictRequest
from app.models.browser import BrowserEnrollment, BrowserSecurityEvent
from app.models.company import Company
from app.models.department import Department
from app.models.employee import ConsentStatus, Employee
from app.services.browser import BrowserService, hash_enrollment_token

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"

# All URL-like field names that must NEVER appear in a payload
FORBIDDEN_FIELDS = [
    "url",
    "path",
    "query",
    "full_url",
    "href",
    "link",
    "uri",
    "original_url",
    "target_url",
    "destination",
    "redirect",
]


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def privacy_setup(session: AsyncSession):
    for model in (
        BrowserSecurityEvent,
        BrowserEnrollment,
        Employee,
        Department,
        Company,
    ):
        await session.execute(model.__table__.delete())
    await session.commit()

    company = Company(
        name="Privacy Test Org",
        slug="privacy-test-org",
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
        name="Privacy User",
        email="privacy@privacy.test",
        consent_status=ConsentStatus.GRANTED,
        active=True,
    )
    session.add(employee)
    await session.commit()

    return {"company": company, "employee": employee}


class TestExtensionPrivacy:
    """Spec rule 7: only salted domain hashes, never URLs or history."""

    def test_api_schemas_reject_url_like_fields(self):
        """HTTP payloads must not silently discard URL-bearing fields."""
        with pytest.raises(ValidationError):
            VerdictRequest(domain_hash="a" * 64, url="https://example.test")
        with pytest.raises(ValidationError):
            EventBatchItem(
                event_type="warning_shown",
                domain_hash="a" * 64,
                metadata={"url": "https://example.test"},
            )

    @pytest.mark.asyncio
    @pytest.mark.parametrize("forbidden_field", FORBIDDEN_FIELDS)
    async def test_every_url_field_rejected(
        self, session: AsyncSession, privacy_setup, forbidden_field: str
    ):
        """Every URL-like field name is rejected in event payloads."""
        service = BrowserService(session)

        events = [
            {
                "event_type": "warning_shown",
                "domain_hash": "a" * 64,
                forbidden_field: "http://evil.com/phish?token=***",
            },
        ]

        with pytest.raises(ValueError, match="forbidden"):
            await service.record_event_batch(
                company_id=privacy_setup["company"].id,
                employee_id=privacy_setup["employee"].id,
                extension_instance_id="inst-001",
                events=events,
            )

    @pytest.mark.asyncio
    async def test_enrollment_token_never_stored_raw(self, session: AsyncSession, privacy_setup):
        """Raw enrolment token never appears in the database."""
        service = BrowserService(session)
        raw_token = "super-secret-enrolment-token-xyz"

        await service.enrol(
            employee_id=privacy_setup["employee"].id,
            raw_token=raw_token,
            extension_instance_id="inst-001",
            consent_confirmed=True,
        )
        await session.commit()

        # Scan all enrollment rows for the raw token
        result = await session.execute(select(BrowserEnrollment))
        for row in result.scalars().all():
            assert raw_token not in row.enrollment_token_hash
            assert row.enrollment_token_hash == hash_enrollment_token(raw_token)

    @pytest.mark.asyncio
    async def test_events_store_only_domain_hashes(self, session: AsyncSession, privacy_setup):
        """Event rows contain domain hashes, never URLs."""
        service = BrowserService(session)

        await service.record_event_batch(
            company_id=privacy_setup["company"].id,
            employee_id=privacy_setup["employee"].id,
            extension_instance_id="inst-001",
            events=[
                {"event_type": "warning_shown", "domain_hash": "e" * 64},
                {"event_type": "threat_reported", "domain_hash": "f" * 64},
            ],
        )
        await session.commit()

        result = await session.execute(select(BrowserSecurityEvent))
        for row in result.scalars().all():
            # domain_hash must be 64-char hex (SHA-256)
            assert len(row.domain_hash) == 64
            assert all(c in "0123456789abcdef" for c in row.domain_hash)
            # No URL-like content in metadata
            if row.metadata_json:
                meta_str = str(row.metadata_json).lower()
                assert "http" not in meta_str
                assert "://" not in meta_str

    @pytest.mark.asyncio
    async def test_consent_declined_zero_rows(self, session: AsyncSession, privacy_setup):
        """Consent declined → zero enrollment rows, zero events."""
        service = BrowserService(session)

        await service.enrol(
            employee_id=privacy_setup["employee"].id,
            raw_token="token-abc",
            extension_instance_id="inst-001",
            consent_confirmed=False,
        )
        await session.commit()

        enrol_count = (await session.execute(select(func.count(BrowserEnrollment.id)))).scalar()
        event_count = (await session.execute(select(func.count(BrowserSecurityEvent.id)))).scalar()

        assert enrol_count == 0
        assert event_count == 0
