"""Manager-scoped repository — adds team manager filtering on top of tenant scope."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from app.repositories.base import TenantScopedRepository


class ManagerScopedRepository(TenantScopedRepository):
    """Repository that additionally filters by manager_id (team scope)."""

    def __init__(self, session: AsyncSession, company_id: uuid.UUID, manager_id: uuid.UUID) -> None:
        super().__init__(session, company_id)
        self.manager_id = manager_id

    def _scoped(self) -> Select:
        """Base SELECT filtered by company_id AND manager_id."""
        return (
            super()
            ._scoped()
            .where(
                self.model.manager_id == self.manager_id  # type: ignore[attr-defined]
            )
        )
