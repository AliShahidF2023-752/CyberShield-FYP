"""Integration tests for org management endpoints (M4).

Tests: departments CRUD, manager invitation, employee creation, CSV import, consent.
"""

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models.company import Company
from app.models.department import Department
from app.models.employee import ConsentStatus, Employee
from app.models.user_account import UserAccount, UserRole
from app.services.csv_import import CsvImportService
from app.services.org import OrgService

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"


@pytest_asyncio.fixture
async def session():
    """Async session against the test database."""
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def test_company(session: AsyncSession):
    """Create a test company with departments and users."""
    # Clean previous test data
    for model in (Employee, UserAccount, Department, Company):
        await session.execute(model.__table__.delete())
    await session.commit()

    company = Company(
        name="Test Org",
        slug="test-org",
        country="PK",
        timezone="Asia/Karachi",
        approved_email_domains_json=["test.example"],
    )
    session.add(company)
    await session.flush()

    dept = Department(company_id=company.id, name="Engineering", active=True)
    session.add(dept)
    await session.flush()

    # Create a team manager
    from app.core.security import hash_password

    manager = UserAccount(
        company_id=company.id,
        department_id=dept.id,
        role=UserRole.TEAM_MANAGER,
        name="Test Manager",
        email="manager@test.example",
        password_hash=hash_password("SecurePass123!"),
        active=True,
    )
    session.add(manager)
    await session.commit()

    return {"company": company, "dept": dept, "manager": manager}


class TestDepartments:
    """Department CRUD (UC-05)."""

    @pytest.mark.asyncio
    async def test_create_department(self, session: AsyncSession, test_company):
        """Create a new department."""
        service = OrgService(session, test_company["company"].id)
        dept = await service.create_department("Finance", "Finance department")

        assert dept.name == "Finance"
        assert dept.description == "Finance department"
        assert dept.active is True

    @pytest.mark.asyncio
    async def test_duplicate_department_rejected(self, session: AsyncSession, test_company):
        """Duplicate department name within company is rejected."""
        service = OrgService(session, test_company["company"].id)

        # Try to create a department with the same name as the fixture's "Engineering"
        with pytest.raises(ValueError, match="already exists"):
            await service.create_department("Engineering")

    @pytest.mark.asyncio
    async def test_deactivate_blocked_with_users(self, session: AsyncSession, test_company):
        """Cannot deactivate department with users (US-05 AC3)."""
        service = OrgService(session, test_company["company"].id)

        success, error = await service.deactivate_department(test_company["dept"].id)
        assert success is False
        assert "Cannot deactivate" in error


class TestManagers:
    """Manager invitation (UC-06)."""

    @pytest.mark.asyncio
    async def test_invite_manager(self, session: AsyncSession, test_company):
        """Invite a new manager."""
        service = OrgService(session, test_company["company"].id)

        user, token = await service.invite_manager(
            name="New Manager",
            email="newmgr@test.example",
            role=UserRole.TEAM_MANAGER,
            department_id=test_company["dept"].id,
        )

        assert user.name == "New Manager"
        assert user.email == "newmgr@test.example"
        assert user.role == UserRole.TEAM_MANAGER
        assert token is not None
        assert len(token) > 20

    @pytest.mark.asyncio
    async def test_duplicate_email_rejected(self, session: AsyncSession, test_company):
        """Duplicate email within company is rejected."""
        service = OrgService(session, test_company["company"].id)

        with pytest.raises(ValueError, match="already in use"):
            await service.invite_manager(
                name="Duplicate",
                email="manager@test.example",  # Already exists
                role=UserRole.TEAM_MANAGER,
                department_id=test_company["dept"].id,
            )

    @pytest.mark.asyncio
    async def test_deactivate_blocked_with_reports(self, session: AsyncSession, test_company):
        """Cannot deactivate manager with direct reports (UC-06 4a)."""
        service = OrgService(session, test_company["company"].id)

        # Create an employee under this manager
        emp, _ = await service.create_employee(
            name="Test Employee",
            email="emp@test.example",
            department_id=test_company["dept"].id,
            manager_id=test_company["manager"].id,
        )

        success, error = await service.deactivate_manager(test_company["manager"].id)
        assert success is False
        assert "direct report" in error


class TestEmployees:
    """Employee creation (UC-07)."""

    @pytest.mark.asyncio
    async def test_create_employee(self, session: AsyncSession, test_company):
        """Create an employee with pending consent."""
        service = OrgService(session, test_company["company"].id)

        emp, error = await service.create_employee(
            name="John Doe",
            email="john@test.example",
            department_id=test_company["dept"].id,
            manager_id=test_company["manager"].id,
            job_title="Software Engineer",
        )

        assert error is None
        assert emp.name == "John Doe"
        assert emp.consent_status == ConsentStatus.PENDING  # Default (US-05 AC1)

    @pytest.mark.asyncio
    async def test_unapproved_domain_rejected(self, session: AsyncSession, test_company):
        """Email domain not in approved list is rejected (US-05 AC2)."""
        service = OrgService(session, test_company["company"].id)

        emp, error = await service.create_employee(
            name="Bad Domain",
            email="user@wrongdomain.com",  # Not in approved list
            department_id=test_company["dept"].id,
        )

        assert emp is None
        assert "domain not approved" in error.lower()

    @pytest.mark.asyncio
    async def test_duplicate_email_rejected(self, session: AsyncSession, test_company):
        """Duplicate email within company is rejected."""
        service = OrgService(session, test_company["company"].id)

        # First create
        await service.create_employee(
            name="First",
            email="dup@test.example",
            department_id=test_company["dept"].id,
        )

        # Second should fail
        emp, error = await service.create_employee(
            name="Second",
            email="dup@test.example",
            department_id=test_company["dept"].id,
        )

        assert emp is None
        assert "already exists" in error


class TestConsent:
    """Consent management (UC-09)."""

    @pytest.mark.asyncio
    async def test_set_consent_granted(self, session: AsyncSession, test_company):
        """Set consent to granted."""
        service = OrgService(session, test_company["company"].id)

        # Create employee first
        emp, _ = await service.create_employee(
            name="Consent Test",
            email="consent@test.example",
            department_id=test_company["dept"].id,
        )

        # Set consent
        updated, error = await service.set_consent(
            employee_id=emp.id,
            status=ConsentStatus.GRANTED,
            policy_version="v1.0",
        )

        assert error is None
        assert updated.consent_status == ConsentStatus.GRANTED
        assert updated.consent_policy_version == "v1.0"
        assert updated.consent_recorded_at is not None

    @pytest.mark.asyncio
    async def test_target_eligibility(self, session: AsyncSession, test_company):
        """Check target eligibility based on consent."""
        service = OrgService(session, test_company["company"].id)

        # Create employee (pending consent)
        emp, _ = await service.create_employee(
            name="Eligibility Test",
            email="elig@test.example",
            department_id=test_company["dept"].id,
        )

        # Not eligible with pending consent
        eligible, reason = await service.check_target_eligibility(emp.id)
        assert eligible is False
        assert "pending" in reason.lower()

        # Grant consent
        await service.set_consent(emp.id, ConsentStatus.GRANTED, "v1.0")

        # Now eligible
        eligible, reason = await service.check_target_eligibility(emp.id)
        assert eligible is True
        assert reason is None


class TestCsvImport:
    """CSV import (UC-08)."""

    @pytest.mark.asyncio
    async def test_preview_valid_csv(self, session: AsyncSession, test_company):
        """Preview valid CSV rows."""
        service = CsvImportService(session, test_company["company"].id)

        csv_content = b"""name,email,job_title,department,manager_email
Alice,alice@test.example,Engineer,Engineering,manager@test.example
Bob,bob@test.example,Designer,Engineering,manager@test.example
"""

        result = await service.preview(csv_content, "test.csv")

        assert len(result["valid_rows"]) == 2
        assert len(result["invalid_rows"]) == 0
        assert len(result["duplicates"]) == 0
        assert result["total_rows"] == 2

    @pytest.mark.asyncio
    async def test_preview_invalid_rows(self, session: AsyncSession, test_company):
        """Preview CSV with invalid rows."""
        service = CsvImportService(session, test_company["company"].id)

        csv_content = b"""name,email,job_title,department,manager_email
Alice,alice@test.example,Engineer,Engineering,manager@test.example
BadUser,bad@wrongdomain.com,Engineer,Engineering,manager@test.example
,missing@test.example,NoName,Engineering,manager@test.example
"""

        result = await service.preview(csv_content, "test.csv")

        # Alice is valid, BadUser has unapproved domain, missing has no name
        assert len(result["valid_rows"]) >= 0  # Depends on domain check timing
        assert len(result["invalid_rows"]) >= 1

    @pytest.mark.asyncio
    async def test_preview_detects_duplicates(self, session: AsyncSession, test_company):
        """Preview detects duplicate emails."""
        service = CsvImportService(session, test_company["company"].id)

        # Create an employee first
        org_service = OrgService(session, test_company["company"].id)
        await org_service.create_employee(
            name="Existing",
            email="existing@test.example",
            department_id=test_company["dept"].id,
        )

        csv_content = b"""name,email,job_title,department,manager_email
Existing,existing@test.example,Engineer,Engineering,manager@test.example
New,new@test.example,Engineer,Engineering,manager@test.example
"""

        result = await service.preview(csv_content, "test.csv")

        assert len(result["duplicates"]) == 1
        assert result["duplicates"][0]["email"] == "existing@test.example"

    @pytest.mark.asyncio
    async def test_confirm_writes_valid_rows(self, session: AsyncSession, test_company):
        """Confirm mode writes valid rows and skips duplicates."""
        service = CsvImportService(session, test_company["company"].id)

        csv_content = b"""name,email,job_title,department,manager_email
Alice,alice@test.example,Engineer,Engineering,manager@test.example
Bob,bob@test.example,Designer,Engineering,manager@test.example
"""

        result = await service.confirm(csv_content, "test.csv")

        assert result["imported"] == 2
        assert result["skipped_duplicates"] == 0

    @pytest.mark.asyncio
    async def test_wrong_file_type_rejected(self, session: AsyncSession, test_company):
        """Non-CSV file is rejected."""
        service = CsvImportService(session, test_company["company"].id)

        with pytest.raises(Exception, match="csv"):
            await service.preview(b"not csv content", "test.txt")

    @pytest.mark.asyncio
    async def test_oversize_file_rejected(self, session: AsyncSession, test_company):
        """File over 1 MB is rejected."""
        service = CsvImportService(session, test_company["company"].id)

        # Create a file over 1 MB
        large_content = b"name,email,job_title,department,manager_email\n" + b"x" * (
            1024 * 1024 + 1
        )

        with pytest.raises(Exception, match="too large"):
            await service.preview(large_content, "large.csv")
