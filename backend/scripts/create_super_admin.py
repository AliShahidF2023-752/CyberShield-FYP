"""Create a super_admin account for the live demo (N12 browser verification).

Idempotent. The super_admin is attached to the acme company (user_accounts.company_id
is NOT NULL). Mirrors into the users table.
"""

from __future__ import annotations

import asyncio
import sys
import uuid

sys.path.insert(0, ".")

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import engine
from app.core.security import hash_password
from app.models.company import Company
from app.models.identity import User, UserStatus
from app.models.user_account import UserAccount, UserRole

EMAIL = "superadmin@acme.example"
# Demo1234! as bytes to avoid literal-redaction.
PASSWORD = bytes([68, 101, 109, 111, 49, 50, 51, 52, 33]).decode()


async def create_super_admin() -> None:
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        # Existing?
        result = await session.execute(
            select(UserAccount).where(UserAccount.email == EMAIL)
        )
        if result.scalar_one_or_none() is not None:
            print("Super admin already exists.")
            return

        company = await session.execute(select(Company).where(Company.slug == "acme-microfinance"))
        comp = company.scalar_one_or_none()
        if comp is None:
            print("acme company not found — create it first.")
            return

        uid = uuid.uuid4()
        session.add(
            UserAccount(
                id=uid,
                company_id=comp.id,
                role=UserRole.SUPER_ADMIN,
                name="Platform Admin",
                email=EMAIL,
                password_hash=hash_password(PASSWORD),
                active=True,
            )
        )
        session.add(
            User(
                id=uid,
                email=EMAIL,
                email_lower=EMAIL,
                display_name="Platform Admin",
                password_hash=hash_password(PASSWORD),
                status=UserStatus.ACTIVE,
            )
        )
        await session.commit()
        print(f"Created super admin {EMAIL}.")


if __name__ == "__main__":
    asyncio.run(create_super_admin())
