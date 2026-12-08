"""Department-scoped repository — adds department filtering on top of tenant scope."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from app.repositories.base import TenantScopedRepository


class DepartmentScopedRepository(TenantScopedRepository):
    """Repository that additionally filters by department_id."""

    def __init__(
        self, session: AsyncSession, company_id: uuid.UUID, department_id: uuid.UUID
    ) -> None:
        super().__init__(session, company_id)
        self.department_id = department_id

    def _scoped(self) -> Select:
        """Base SELECT filtered by company_id AND department_id."""
        return (
            super()
            ._scoped()
            .where(
                self.model.department_id == self.department_id  # type: ignore[attr-defined]
            )
        )
