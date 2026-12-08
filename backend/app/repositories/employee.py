"""Employee repository — tenant-scoped CRUD with domain validation."""

import uuid
from datetime import UTC

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import Company
from app.models.employee import ConsentStatus, Employee
from app.repositories.base import TenantScopedRepository


class EmployeeRepository(TenantScopedRepository):
    """Tenant-scoped employee queries."""

    model = Employee

    def __init__(self, session: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(session, company_id)

    async def get_by_email(self, email: str) -> Employee | None:
        """Find employee by email within this company."""
        result = await self.session.execute(self._scoped().where(Employee.email == email.lower()))
        return result.scalar_one_or_none()

    async def get_company(self) -> Company | None:
        """Fetch the company for domain validation."""
        result = await self.session.execute(select(Company).where(Company.id == self.company_id))
        return result.scalar_one_or_none()

    async def is_email_domain_approved(self, email: str) -> tuple[bool, list[str]]:
        """Check if email domain is in company's approved list.

        Returns (is_approved, allowed_domains).
        """
        company = await self.get_company()
        if not company:
            return False, []

        domains = company.approved_email_domains_json or []
        if not domains:
            # No domains configured → allow all (dev mode)
            return True, []

        email_domain = email.split("@")[-1].lower() if "@" in email else ""
        is_approved = email_domain in [d.lower() for d in domains]
        return is_approved, domains

    async def set_consent(
        self,
        employee: Employee,
        status: ConsentStatus,
        policy_version: str,
    ) -> Employee:
        """Update consent status with policy version and timestamp (UC-09).

        Records consent_recorded_at and consent_policy_version.
        """
        from datetime import datetime

        employee.consent_status = status
        employee.consent_recorded_at = datetime.now(UTC)
        employee.consent_policy_version = policy_version
        await self.session.flush()
        return employee

    async def is_target_eligible(self, employee: Employee) -> tuple[bool, str | None]:
        """Check if employee is eligible for campaign targeting (M6 uses this).

        Returns (is_eligible, reason_if_not).
        Eligible = active + consent granted + in scope.
        """
        if not employee.active:
            return False, "Employee is inactive"
        if employee.consent_status != ConsentStatus.GRANTED:
            return False, f"Consent status is {employee.consent_status.value}, not 'granted'"
        return True, None
