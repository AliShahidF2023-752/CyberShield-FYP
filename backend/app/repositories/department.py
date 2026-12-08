"""Department repository — tenant-scoped CRUD with deactivation guard."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.department import Department
from app.models.employee import Employee
from app.models.user_account import UserAccount
from app.repositories.base import TenantScopedRepository


class DepartmentRepository(TenantScopedRepository):
    """Tenant-scoped department queries."""

    model = Department

    def __init__(self, session: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(session, company_id)

    async def get_by_name(self, name: str) -> Department | None:
        """Find department by name within this company."""
        result = await self.session.execute(self._scoped().where(Department.name == name))
        return result.scalar_one_or_none()

    async def count_users(self, department_id: uuid.UUID) -> int:
        """Count users (managers + employees) in a department."""
        # Count managers
        mgr_result = await self.session.execute(
            select(func.count())
            .select_from(UserAccount)
            .where(UserAccount.company_id == self.company_id)
            .where(UserAccount.department_id == department_id)
        )
        mgr_count = mgr_result.scalar_one()

        # Count employees
        emp_result = await self.session.execute(
            select(func.count())
            .select_from(Employee)
            .where(Employee.company_id == self.company_id)
            .where(Employee.department_id == department_id)
        )
        emp_count = emp_result.scalar_one()

        return mgr_count + emp_count

    async def deactivate(self, department: Department) -> tuple[bool, str | None]:
        """Deactivate a department. Returns (success, error_message).

        Blocked (409) while it has managers or employees (US-05 AC3).
        """
        user_count = await self.count_users(department.id)
        if user_count > 0:
            return False, (
                f"Cannot deactivate: department has {user_count} user(s). "
                "Reassign or deactivate them first."
            )

        department.active = False
        await self.session.flush()
        return True, None
