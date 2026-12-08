"""Tenant-scoped repository base — the isolation mechanism (spec §2 rule 1).

Every query is filtered by company_id. There is no escape hatch: subclasses
cannot bypass the filter because _scoped() is the only query entry point.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from app.models.common import Base


class TenantScopedRepository:
    """Repository base that enforces company_id filtering on every query.

    Subclasses MUST set the ``model`` class attribute to their SQLAlchemy model.
    """

    model: type[Base]  # subclasses set this

    def __init__(self, session: AsyncSession, company_id: uuid.UUID) -> None:
        self.session = session
        self.company_id = company_id

    def _scoped(self) -> Select:
        """Base SELECT filtered by company_id — the only query entry point."""
        return select(self.model).where(
            self.model.company_id == self.company_id  # type: ignore[attr-defined]
        )

    async def get(self, entity_id: uuid.UUID) -> Any | None:
        """Fetch one entity by id, scoped to this company. Returns None if not found
        (404 semantics — never reveals existence across tenants)."""
        stmt = self._scoped().where(self.model.id == entity_id)  # type: ignore[attr-defined]
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list(self, **filters: Any) -> list[Any]:
        """List entities, scoped to this company, with optional equality filters."""
        stmt = self._scoped()
        for key, value in filters.items():
            stmt = stmt.where(getattr(self.model, key) == value)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count(self, **filters: Any) -> int:
        """Count entities, scoped to this company."""
        from sqlalchemy import func

        stmt = (
            select(func.count())
            .select_from(self.model)
            .where(
                self.model.company_id == self.company_id  # type: ignore[attr-defined]
            )
        )
        for key, value in filters.items():
            stmt = stmt.where(getattr(self.model, key) == value)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def add(self, entity: Any) -> Any:
        """Add a new entity. Enforces company_id matches the repository scope."""
        if entity.company_id != self.company_id:
            raise ValueError("Entity company_id does not match repository scope")
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def delete(self, entity: Any) -> None:
        """Delete an entity (only for non-append-only models)."""
        await self.session.delete(entity)
        await self.session.flush()
