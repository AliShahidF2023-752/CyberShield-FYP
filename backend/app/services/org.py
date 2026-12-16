"""Org management service — departments, managers, employees, consent."""

import secrets
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.mailer import MailSender, get_mail_sender
from app.core.security import hash_password, hash_token
from app.models.department import Department
from app.models.employee import ConsentStatus, Employee
from app.models.user_account import UserAccount, UserRole
from app.repositories.department import DepartmentRepository
from app.repositories.employee import EmployeeRepository
from app.repositories.user import UserRepository


class OrgService:
    """Organisation management operations (UC-05..09)."""

    def __init__(self, session: AsyncSession, company_id: uuid.UUID) -> None:
        self.session = session
        self.company_id = company_id
        self.dept_repo = DepartmentRepository(session, company_id)
        self.emp_repo = EmployeeRepository(session, company_id)
        self.user_repo = UserRepository(session, company_id)
        self.mailer: MailSender = get_mail_sender()

    # ------------------------------------------------------------------
    # Departments (UC-05)
    # ------------------------------------------------------------------

    async def create_department(self, name: str, description: str | None = None) -> Department:
        """Create a new department (UC-05)."""
        # Check uniqueness
        existing = await self.dept_repo.get_by_name(name)
        if existing:
            raise ValueError(f"Department '{name}' already exists in this company")

        dept = Department(
            company_id=self.company_id,
            name=name,
            description=description,
            active=True,
        )
        await self.dept_repo.add(dept)
        return dept

    async def deactivate_department(self, department_id: uuid.UUID) -> tuple[bool, str | None]:
        """Deactivate a department (UC-05). Blocked if it has users."""
        dept = await self.dept_repo.get(department_id)
        if not dept:
            return False, "Department not found"
        return await self.dept_repo.deactivate(dept)

    # ------------------------------------------------------------------
    # Managers (UC-06)
    # ------------------------------------------------------------------

    async def list_managers(self) -> list[UserAccount]:
        """List active/inactive managers for this company."""
        from sqlalchemy import select

        result = await self.session.execute(
            select(UserAccount)
            .where(
                UserAccount.company_id == self.company_id,
                UserAccount.role.in_([UserRole.DEPARTMENT_MANAGER, UserRole.TEAM_MANAGER]),
            )
            .order_by(UserAccount.name)
        )
        return list(result.scalars().all())

    @staticmethod
    def _make_temp_password() -> str:
        """Generate a strong temporary password satisfying password policies."""
        import string

        alphabet = string.ascii_letters + string.digits + "!@#$%"
        return "Cs" + "".join(secrets.choice(alphabet) for _ in range(10)) + "!1"

    async def provision_member_login(
        self,
        *,
        email: str,
        name: str,
        role: UserRole,
        department_id: uuid.UUID | None = None,
        employee: Employee | None = None,
    ) -> dict[str, object]:
        """Create or reset login credentials for an org member (manager/employee).

        Returns a dict containing ``temporary_password``, ``login_url``,
        ``existing_account``, and optional ``invitation_url``.
        Never overwrites an unlinked personal user's existing password.
        """
        from datetime import UTC, datetime, timedelta
        from urllib.parse import quote

        from sqlalchemy import select

        from app.models.identity import (
            Membership,
            MembershipRole,
            MembershipStatus,
            User,
            UserStatus,
        )

        email_lower = email.lower()
        membership_role = {
            UserRole.COMPANY_ADMIN: MembershipRole.COMPANY_ADMIN,
            UserRole.DEPARTMENT_MANAGER: MembershipRole.DEPARTMENT_MANAGER,
            UserRole.TEAM_MANAGER: MembershipRole.TEAM_MANAGER,
        }.get(role, MembershipRole.EMPLOYEE)

        # Check existing company UserAccount first.
        ua_result = await self.session.execute(
            select(UserAccount).where(
                UserAccount.company_id == self.company_id,
                UserAccount.email == email_lower,
            )
        )
        ua = ua_result.scalar_one_or_none()

        user_result = await self.session.execute(
            select(User).where(User.email_lower == email_lower)
        )
        global_user = user_result.scalar_one_or_none()

        # Protect independent personal accounts not yet in this company.
        if ua is None and global_user is not None:
            mem_res = await self.session.execute(
                select(Membership).where(
                    Membership.user_id == global_user.id,
                    Membership.company_id == self.company_id,
                )
            )
            if mem_res.scalar_one_or_none() is None:
                from app.models.company import Company
                from app.models.organization_invitation import OrganizationInvitation

                comp = await self.session.get(Company, self.company_id)
                comp_name = comp.name if comp else "organisation"
                raw_token = secrets.token_urlsafe(32)
                self.session.add(
                    OrganizationInvitation(
                        company_id=self.company_id,
                        email_lower=email_lower,
                        token_hash=hash_token(raw_token),
                        role=membership_role.value,
                        department_id=department_id,
                        employee_id=employee.id if employee else None,
                        expires_at=datetime.now(UTC) + timedelta(hours=24),
                    )
                )
                await self.session.flush()
                invite_url = (
                    f"/accept-invitation?token={quote(raw_token)}"
                    f"&email={quote(email_lower)}"
                    f"&company={quote(comp_name)}&role={quote(role.value)}"
                )
                return {
                    "generated": False,
                    "existing_account": True,
                    "temporary_password": None,
                    "login_url": "/login",
                    "invitation_url": invite_url,
                    "message": (
                        "This email already has a CyberShield account. Share the invitation link "
                        "so they can join using their existing password."
                    ),
                }

        temp_password = self._make_temp_password()
        pw_hash = hash_password(temp_password)

        if global_user is None:
            global_user = User(
                email=email_lower,
                email_lower=email_lower,
                display_name=name,
                password_hash=pw_hash,
                status=UserStatus.ACTIVE,
                email_verified_at=datetime.now(UTC),
                mfa_enabled=False,
            )
            self.session.add(global_user)
            await self.session.flush()
        else:
            # Update global User password only if user has no active membership in another org.
            other_mem = await self.session.execute(
                select(Membership.id).where(
                    Membership.user_id == global_user.id,
                    Membership.company_id != self.company_id,
                    Membership.status == MembershipStatus.ACTIVE,
                )
            )
            if other_mem.scalar_one_or_none() is None:
                global_user.password_hash = pw_hash
                if global_user.status != UserStatus.ACTIVE:
                    global_user.status = UserStatus.ACTIVE
                    global_user.email_verified_at = datetime.now(UTC)

        if ua is None:
            ua = UserAccount(
                id=global_user.id,
                company_id=self.company_id,
                department_id=department_id,
                role=role,
                name=name,
                email=email_lower,
                password_hash=pw_hash,
                active=True,
            )
            existing_id = await self.session.get(UserAccount, global_user.id)
            if existing_id is not None:
                ua.id = uuid.uuid4()
            self.session.add(ua)
            await self.session.flush()
        else:
            ua.password_hash = pw_hash
            ua.active = True

        # Ensure Membership row exists and is ACTIVE for this org.
        mem_result = await self.session.execute(
            select(Membership).where(
                Membership.user_id == global_user.id,
                Membership.company_id == self.company_id,
            )
        )
        membership = mem_result.scalar_one_or_none()
        if membership is None:
            membership = Membership(
                user_id=global_user.id,
                company_id=self.company_id,
                role=membership_role,
                department_id=department_id,
                employee_id=(employee.id if employee else None),
                status=MembershipStatus.ACTIVE,
                joined_at=datetime.now(UTC),
            )
            self.session.add(membership)
        else:
            membership.status = MembershipStatus.ACTIVE
            membership.role = membership_role
            if department_id is not None:
                membership.department_id = department_id
            if employee is not None:
                membership.employee_id = employee.id

        if employee is not None and employee.user_id is None:
            employee.user_id = global_user.id

        await self.session.flush()
        return {
            "generated": True,
            "existing_account": False,
            "temporary_password": temp_password,
            "login_url": "/login",
            "invitation_url": None,
            "user_account": ua,
            "message": "Temporary credentials generated. User can sign in immediately via /login.",
        }

    async def invite_manager(
        self,
        name: str,
        email: str,
        role: UserRole,
        department_id: uuid.UUID,
    ) -> tuple[UserAccount, str]:
        """Invite a manager: create account + send invitation email (UC-06).

        Returns (user_account, invitation_token).
        """
        from datetime import UTC, datetime, timedelta

        from app.models.password_reset import PasswordResetToken

        # Check email uniqueness
        existing = await self.user_repo.get_by_email(email)
        if existing:
            raise ValueError(f"Email '{email}' already in use in this company")

        # Create user account with random password (must be changed via invitation)
        temp_password = secrets.token_urlsafe(16)
        user = UserAccount(
            company_id=self.company_id,
            department_id=department_id,
            role=role,
            name=name,
            email=email.lower(),
            password_hash=hash_password(temp_password),
            active=True,
        )
        await self.user_repo.add(user)

        # Generate invitation token (24h expiry), stored hashed — reuses the
        # single-use PasswordResetToken table so the existing password-reset
        # confirm endpoint (/auth/password-reset/confirm) can complete setup.
        invitation_token = secrets.token_urlsafe(32)
        token_hash = hash_token(invitation_token)
        session_token = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(UTC) + timedelta(hours=24),
            used=False,
        )
        self.session.add(session_token)
        await self.session.flush()

        # Send invitation email with a set-password link
        from urllib.parse import quote

        from app.core.config import get_settings

        settings = get_settings()
        invitation_url = f"{settings.frontend_url}/reset-password?token={quote(invitation_token)}"
        body = (
            f"Hello {name},\n\n"
            f"You have been invited to join CyberShield as a {role.value.replace('_', ' ')}.\n\n"
            f"Click the link below to set your password:\n{invitation_url}\n\n"
            f"This link expires in 24 hours.\n\n"
            f"Best regards,\nCyberShield Team"
        )
        await self.mailer.send(email, "CyberShield Invitation", body)

        return user, invitation_token

    async def deactivate_manager(self, user_id: uuid.UUID) -> tuple[bool, str | None]:
        """Deactivate a manager account (UC-06). Blocked if has direct reports."""
        user = await self.user_repo.get(user_id)
        if not user:
            return False, "User not found"
        return await self.user_repo.deactivate(user)

    # ------------------------------------------------------------------
    # Employees (UC-07)
    # ------------------------------------------------------------------

    async def create_employee(
        self,
        name: str,
        email: str,
        department_id: uuid.UUID,
        manager_id: uuid.UUID | None = None,
        job_title: str | None = None,
        employee_code: str | None = None,
    ) -> tuple[Employee | None, str | None]:
        """Create an employee (UC-07).

        Returns (employee, error_message). Error if domain not approved or duplicate.
        """
        # Check domain approval
        is_approved, allowed_domains = await self.emp_repo.is_email_domain_approved(email)
        if not is_approved:
            domains_str = ", ".join(allowed_domains) if allowed_domains else "none configured"
            return None, f"Email domain not approved. Allowed domains: {domains_str}"

        # Check duplicate
        existing = await self.emp_repo.get_by_email(email)
        if existing:
            return None, f"Employee with email '{email}' already exists"

        employee = Employee(
            company_id=self.company_id,
            department_id=department_id,
            manager_id=manager_id,
            name=name,
            email=email.lower(),
            employee_code=employee_code,
            job_title=job_title,
            active=True,
            consent_status=ConsentStatus.PENDING,  # Default: pending (US-05 AC1)
        )
        await self.emp_repo.add(employee)
        return employee, None

    # ------------------------------------------------------------------
    # Consent (UC-09)
    # ------------------------------------------------------------------

    async def set_consent(
        self,
        employee_id: uuid.UUID,
        status: ConsentStatus,
        policy_version: str,
    ) -> tuple[Employee | None, str | None]:
        """Set employee consent status (UC-09).

        Returns (employee, error_message).
        """
        employee = await self.emp_repo.get(employee_id)
        if not employee:
            return None, "Employee not found"

        employee = await self.emp_repo.set_consent(employee, status, policy_version)

        # Audit log entry would go here (M15)
        return employee, None

    async def check_target_eligibility(self, employee_id: uuid.UUID) -> tuple[bool, str | None]:
        """Check if employee is eligible for campaign targeting (M6 uses this)."""
        employee = await self.emp_repo.get(employee_id)
        if not employee:
            return False, "Employee not found"
        return await self.emp_repo.is_target_eligible(employee)
