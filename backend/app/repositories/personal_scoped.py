"""Personal-scoped repository base (N1 — direction rule N-1).

Mirrors :class:`~app.repositories.base.TenantScopedRepository` but scopes by
``owner_user_id`` instead of ``company_id``. Personal data (resilience cases,
incidents, toolkit runs, assistant chats, personal assessments, personal
evidence) belongs to a single user and is invisible to every organisation by
default. The ONLY path from personal to org data is an explicit, revocable
:class:`~app.models.identity.ShareGrant`.

Like the tenant repo there is no escape hatch: ``_scoped()`` is the only query
entry point and ``add()`` rejects entities whose owner does not match.
"""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from app.models.common import Base


class PersonalScopedRepository:
    """Repository base that enforces owner_user_id filtering on every query.

    Subclasses MUST set the ``model`` class attribute to a SQLAlchemy model
    that has an ``owner_user_id`` column.
    """

    model: type[Base]  # subclasses set this
    # Name of the ownership column on the model (default owner_user_id).
    owner_column: str = "owner_user_id"

    def __init__(self, session: AsyncSession, owner_user_id: uuid.UUID) -> None:
        self.session = session
        self.owner_user_id = owner_user_id

    def _owner(self) -> Any:
        return getattr(self.model, self.owner_column)

    def _scoped(self) -> Select:
        """Base SELECT filtered by owner_user_id — the only query entry point."""
        return select(self.model).where(self._owner() == self.owner_user_id)

    async def get(self, entity_id: uuid.UUID) -> Any | None:
        """Fetch one entity by id, scoped to this owner. None if not found
        (404 semantics — never reveals existence across users)."""
        stmt = self._scoped().where(self.model.id == entity_id)  # type: ignore[attr-defined]
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list(self, **filters: Any) -> list[Any]:
        """List entities scoped to this owner, with optional equality filters."""
        stmt = self._scoped()
        for key, value in filters.items():
            stmt = stmt.where(getattr(self.model, key) == value)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count(self, **filters: Any) -> int:
        """Count entities scoped to this owner."""
        stmt = (
            select(func.count()).select_from(self.model).where(self._owner() == self.owner_user_id)
        )
        for key, value in filters.items():
            stmt = stmt.where(getattr(self.model, key) == value)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def add(self, entity: Any) -> Any:
        """Add a new entity. Rejects entities owned by a different user."""
        if getattr(entity, self.owner_column) != self.owner_user_id:
            raise ValueError("Entity owner does not match repository scope")
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def delete(self, entity: Any) -> None:
        """Delete an entity (only for non-append-only models)."""
        await self.session.delete(entity)
        await self.session.flush()
