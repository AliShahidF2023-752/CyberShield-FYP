"""Test tenant-scoped repository isolation (spec §2 rule 1, US-02)."""

import os
import uuid

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import (
    Company,
    Department,
    Employee,
)
from app.models.employee import ConsentStatus
from app.repositories import (
    ManagerScopedRepository,
    TenantScopedRepository,
)

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"
)


@pytest_asyncio.fixture
async def session():
    """Async session against the test database (schema already migrated)."""
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest_asyncio.fixture
async def two_companies(session: AsyncSession):
    """Create company A and company B, each with a department and employees."""
    # Clean previous test data
    for model in (Employee, Department, Company):
        await session.execute(model.__table__.delete())
    await session.commit()

    company_a = Company(name="Company A", slug="company-a", country="PK", timezone="Asia/Karachi")
    company_b = Company(name="Company B", slug="company-b", country="PK", timezone="Asia/Karachi")
    session.add_all([company_a, company_b])
    await session.flush()

    dept_a = Department(company_id=company_a.id, name="Engineering")
    dept_b = Department(company_id=company_b.id, name="Engineering")  # same name, diff tenant
    session.add_all([dept_a, dept_b])
    await session.flush()

    emp_a1 = Employee(
        company_id=company_a.id, department_id=dept_a.id, name="Alice A", email="alice@a.example"
    )
    emp_a2 = Employee(
        company_id=company_a.id, department_id=dept_a.id, name="Alice A2", email="alice2@a.example"
    )
    emp_b1 = Employee(
        company_id=company_b.id, department_id=dept_b.id, name="Bob B", email="bob@b.example"
    )
    session.add_all([emp_a1, emp_a2, emp_b1])
    await session.commit()

    return {
        "company_a": company_a,
        "company_b": company_b,
        "dept_a": dept_a,
        "dept_b": dept_b,
        "emp_a1": emp_a1,
        "emp_a2": emp_a2,
        "emp_b1": emp_b1,
    }


class EmployeeRepository(TenantScopedRepository):
    model = Employee


class ManagerEmployeeRepository(ManagerScopedRepository):
    model = Employee


@pytest.mark.asyncio
async def test_tenant_cannot_see_other_tenant_rows(session: AsyncSession, two_companies):
    """Company A repository never returns company B rows (US-02 AC1)."""
    repo_a = EmployeeRepository(session, two_companies["company_a"].id)
    results = await repo_a.list()
    emails = {e.email for e in results}
    assert "bob@b.example" not in emails
    assert len(results) == 2


@pytest.mark.asyncio
async def test_cross_tenant_get_returns_none(session: AsyncSession, two_companies):
    """Fetching another tenant's employee by ID returns None — 404 semantics."""
    repo_a = EmployeeRepository(session, two_companies["company_a"].id)
    result = await repo_a.get(two_companies["emp_b1"].id)
    assert result is None


@pytest.mark.asyncio
async def test_same_name_different_tenants_isolated(session: AsyncSession, two_companies):
    """Same department name in two companies stays isolated."""

    class DepartmentRepository(TenantScopedRepository):
        model = Department

    repo_a = DepartmentRepository(session, two_companies["company_a"].id)
    results = await repo_a.list()
    assert all(d.company_id == two_companies["company_a"].id for d in results)
    assert len(results) == 1


@pytest.mark.asyncio
async def test_manager_scope_excludes_other_teams(session: AsyncSession, two_companies):
    """Manager-scoped repo returns only that manager's direct reports."""
    # Give emp_a1 a manager, emp_a2 a different manager
    mgr1 = uuid.uuid4()
    mgr2 = uuid.uuid4()
    two_companies["emp_a1"].manager_id = mgr1
    two_companies["emp_a2"].manager_id = mgr2
    await session.commit()

    repo = ManagerEmployeeRepository(session, two_companies["company_a"].id, mgr1)
    results = await repo.list()
    assert len(results) == 1
    assert results[0].email == "alice@a.example"


@pytest.mark.asyncio
async def test_add_enforces_company_scope(session: AsyncSession, two_companies):
    """Adding an entity with mismatched company_id raises ValueError."""
    repo_a = EmployeeRepository(session, two_companies["company_a"].id)
    rogue = Employee(
        company_id=two_companies["company_b"].id,
        name="Rogue",
        email="rogue@b.example",
    )
    with pytest.raises(ValueError, match="company_id does not match"):
        await repo_a.add(rogue)


@pytest.mark.asyncio
async def test_count_is_tenant_scoped(session: AsyncSession, two_companies):
    """Count only sees this tenant's rows."""
    repo_a = EmployeeRepository(session, two_companies["company_a"].id)
    assert await repo_a.count() == 2
    repo_b = EmployeeRepository(session, two_companies["company_b"].id)
    assert await repo_b.count() == 1


@pytest.mark.asyncio
async def test_consent_filter_works(session: AsyncSession, two_companies):
    """Equality filters compose with tenant scope."""
    two_companies["emp_a1"].consent_status = ConsentStatus.GRANTED
    await session.commit()
    repo_a = EmployeeRepository(session, two_companies["company_a"].id)
    granted = await repo_a.list(consent_status=ConsentStatus.GRANTED)
    assert len(granted) == 1
    assert granted[0].email == "alice@a.example"
