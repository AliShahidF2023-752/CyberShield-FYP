"""Integration tests for auth flow (M3).

Tests: login, logout, refresh rotation, lockout, rate limiting, token reuse.
"""

from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import hash_password
from app.models.refresh_session import RefreshSession
from app.models.user_account import UserAccount, UserRole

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
async def test_user(session: AsyncSession):
    """Create a test user for auth tests."""
    # Clean previous test data (order matters: FK constraints)
    from sqlalchemy import text

    from app.models.company import Company

    await session.execute(
        text(
            "TRUNCATE reassessment_schedules, assessment_results, "
            "attempt_answers, assessment_attempts CASCADE"
        )
    )
    await session.execute(RefreshSession.__table__.delete())
    await session.execute(UserAccount.__table__.delete())
    await session.execute(text("TRUNCATE share_grants CASCADE"))
    await session.execute(Company.__table__.delete())
    await session.commit()

    company = Company(name="Test Corp", slug="test-corp", country="PK", timezone="Asia/Karachi")
    session.add(company)
    await session.flush()

    user = UserAccount(
        company_id=company.id,
        role=UserRole.TEAM_MANAGER,
        name="Test Manager",
        email="manager@test.example",
        password_hash=hash_password("SecurePass123!"),
        active=True,
        failed_login_count=0,
    )
    session.add(user)
    await session.commit()

    return {"company": company, "user": user}


class TestAuthenticateUser:
    """Unit tests for the auth service (no HTTP)."""

    @pytest.mark.asyncio
    async def test_successful_login(self, session: AsyncSession, test_user):
        """Correct credentials return AuthResult with tokens."""
        from app.services.auth import authenticate_user

        result = await authenticate_user(session, "manager@test.example", "SecurePass123!")

        assert result.access_token is not None
        assert result.refresh_token is not None
        assert result.user.id == test_user["user"].id
        assert result.redirect == "/team/dashboard"

        # Verify refresh session was created
        from sqlalchemy import select

        result = await session.execute(
            select(RefreshSession).where(RefreshSession.user_id == test_user["user"].id)
        )
        sessions = result.scalars().all()
        assert len(sessions) == 1
        assert sessions[0].revoked_at is None

    @pytest.mark.asyncio
    async def test_wrong_password(self, session: AsyncSession, test_user):
        """Wrong password raises AuthError with generic message."""
        from app.services.auth import AuthError, authenticate_user

        with pytest.raises(AuthError) as exc_info:
            await authenticate_user(session, "manager@test.example", "WrongPassword!")

        assert "Email or password is incorrect" in str(exc_info.value)

        # Verify failure counter incremented
        await session.refresh(test_user["user"])
        assert test_user["user"].failed_login_count == 1

    @pytest.mark.asyncio
    async def test_lockout_after_threshold(self, session: AsyncSession, test_user):
        """Account locks after 5 failed attempts (spec §6)."""
        from app.services.auth import AuthError, LockedAccountError, authenticate_user

        # 5 wrong attempts
        for _ in range(5):
            with pytest.raises(AuthError):
                await authenticate_user(session, "manager@test.example", "WrongPass!")

        # 6th attempt: account is locked
        with pytest.raises(LockedAccountError):
            await authenticate_user(session, "manager@test.example", "SecurePass123!")

        # Verify lockout was set
        await session.refresh(test_user["user"])
        assert test_user["user"].locked_until is not None

    @pytest.mark.asyncio
    async def test_inactive_user_rejected(self, session: AsyncSession, test_user):
        """Inactive account cannot login even with correct password."""
        from app.services.auth import AuthError, authenticate_user

        test_user["user"].active = False
        await session.commit()

        with pytest.raises(AuthError):
            await authenticate_user(session, "manager@test.example", "SecurePass123!")


class TestRefreshToken:
    """Refresh token rotation and reuse detection (UC-01, UC-03)."""

    @pytest.mark.asyncio
    async def test_refresh_rotates_token(self, session: AsyncSession, test_user):
        """Refresh issues new token and revokes old one."""
        from app.services.auth import authenticate_user, refresh_access_token

        # Login first
        result = await authenticate_user(session, "manager@test.example", "SecurePass123!")
        old_refresh = result.refresh_token

        # Refresh
        new_result = await refresh_access_token(session, old_refresh)

        assert new_result.refresh_token != old_refresh
        assert new_result.access_token is not None

        # Old token should be revoked
        from sqlalchemy import select

        result = await session.execute(
            select(RefreshSession).where(RefreshSession.user_id == test_user["user"].id)
        )
        sessions = result.scalars().all()
        revoked = [s for s in sessions if s.revoked_at is not None]
        assert len(revoked) == 1

    @pytest.mark.asyncio
    async def test_token_reuse_revokes_only_its_family(self, session: AsyncSession, test_user):
        """Reuse kills the rotated chain, not a second independent login."""
        from app.services.auth import AuthError, authenticate_user, refresh_access_token

        # Two separate logins = two rotation families.
        result1 = await authenticate_user(session, "manager@test.example", "SecurePass123!")
        result2 = await authenticate_user(session, "manager@test.example", "SecurePass123!")

        # Rotate family 1 once, then replay the spent token.
        rotated1 = await refresh_access_token(session, result1.refresh_token)
        with pytest.raises(AuthError):
            await refresh_access_token(session, result1.refresh_token)

        # Query order is unspecified. Expire_on_commit=False means instances
        # from earlier service calls are stale — re-fetch with fresh rows.
        from sqlalchemy import select

        session.expunge_all()
        sessions = (
            (
                await session.execute(
                    select(RefreshSession).where(
                        RefreshSession.user_id == test_user["user"].id
                    )
                )
            )
            .scalars()
            .all()
        )
        # The spent token is revoked by the first refresh; replaying it must
        # revoke the whole family (original + rotated) but NOT family 2.
        assert len(sessions) == 3
        families = {}
        for s in sessions:
            families.setdefault(s.family_id, []).append(s)
        assert sorted(len(v) for v in families.values()) == [1, 2]
        fam1 = next(v for v in families.values() if len(v) == 2)
        other = next(v for v in families.values() if len(v) == 1)
        assert all(s.revoked_at is not None for s in fam1)
        assert other[0].revoked_at is None
        second = await refresh_access_token(session, result2.refresh_token)
        assert second.access_token

    @pytest.mark.asyncio
    async def test_token_reuse_revokes_family(self, session: AsyncSession, test_user):
        """Reusing an old refresh token revokes its rotation family only.

        Updated for family_id: the second, independent login survives reuse
        of the first chain's token (was: all sessions for the user).
        """
        from app.services.auth import AuthError, authenticate_user, refresh_access_token

        # Login twice (two sessions)
        result1 = await authenticate_user(session, "manager@test.example", "SecurePass123!")
        await authenticate_user(session, "manager@test.example", "SecurePass123!")

        # Use first token (revokes it, issues new)
        await refresh_access_token(session, result1.refresh_token)

        # Reuse first token again → should revoke entire family
        with pytest.raises(AuthError):
            await refresh_access_token(session, result1.refresh_token)

        # Expire_on_commit=False: instances are stale after the service's
        # commit, so re-fetch fresh rows before asserting.
        session.expunge_all()
        from sqlalchemy import select

        result = await session.execute(
            select(RefreshSession).where(RefreshSession.user_id == test_user["user"].id)
        )
        sessions = result.scalars().all()
        # Family 1 (original + rotated) revoked; the independent second login
        # is a different family and must still be valid.
        families = {}
        for s in sessions:
            families.setdefault(s.family_id, []).append(s)
        assert sorted(len(v) for v in families.values()) == [1, 2]
        fam1 = next(v for v in families.values() if len(v) == 2)
        other = next(v for v in families.values() if len(v) == 1)
        assert all(s.revoked_at is not None for s in fam1)
        assert other[0].revoked_at is None

    @pytest.mark.asyncio
    async def test_expired_refresh_token(self, session: AsyncSession, test_user):
        """Expired refresh token raises AuthError."""
        from app.services.auth import AuthError, authenticate_user, refresh_access_token

        result = await authenticate_user(session, "manager@test.example", "SecurePass123!")

        # Manually expire the session
        from sqlalchemy import update

        await session.execute(
            update(RefreshSession)
            .where(RefreshSession.user_id == test_user["user"].id)
            .values(expires_at=datetime.now(UTC) - timedelta(days=1))
        )
        await session.commit()

        with pytest.raises(AuthError):
            await refresh_access_token(session, result.refresh_token)


class TestLogout:
    """Logout revokes session server-side (UC-03)."""

    @pytest.mark.asyncio
    async def test_logout_revokes_session(self, session: AsyncSession, test_user):
        """Logout revokes the refresh session."""
        from app.services.auth import authenticate_user, logout

        result = await authenticate_user(session, "manager@test.example", "SecurePass123!")

        await logout(session, result.refresh_token)

        from sqlalchemy import select

        result = await session.execute(
            select(RefreshSession).where(RefreshSession.user_id == test_user["user"].id)
        )
        sessions = result.scalars().all()
        assert all(s.revoked_at is not None for s in sessions)
