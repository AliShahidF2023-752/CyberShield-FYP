"""User account repository — tenant-scoped CRUD with deactivation guard."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employee import Employee
from app.models.user_account import UserAccount, UserRole
from app.repositories.base import TenantScopedRepository


class UserRepository(TenantScopedRepository):
    """Tenant-scoped user account queries."""

    model = UserAccount

    def __init__(self, session: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(session, company_id)

    async def get_by_email(self, email: str) -> UserAccount | None:
        """Find user by email within this company."""
        result = await self.session.execute(
            self._scoped().where(UserAccount.email == email.lower())
        )
        return result.scalar_one_or_none()

    async def count_direct_reports(self, manager_id: uuid.UUID) -> int:
        """Count employees managed by this manager."""
        result = await self.session.execute(
            select(func.count())
            .select_from(Employee)
            .where(Employee.company_id == self.company_id)
            .where(Employee.manager_id == manager_id)
        )
        return result.scalar_one()

    async def deactivate(self, user: UserAccount) -> tuple[bool, str | None]:
        """Deactivate a user account. Returns (success, error_message).

        Blocked (409) while manager has direct reports (UC-06 4a).
        """
        if user.role == UserRole.TEAM_MANAGER:
            report_count = await self.count_direct_reports(user.id)
            if report_count > 0:
                return False, (
                    f"Cannot deactivate: manager has {report_count} direct report(s). "
                    "Reassign them first."
                )

        user.active = False
        await self.session.flush()
        return True, None
