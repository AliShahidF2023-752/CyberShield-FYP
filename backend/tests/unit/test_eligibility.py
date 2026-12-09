"""Unit tests for the eligibility engine (M6, UC-13) — pure function, no DB."""

import uuid
from dataclasses import dataclass

from app.models.employee import ConsentStatus
from app.services.campaign import check_eligibility


@dataclass
class MockEmployee:
    """Lightweight mock — the eligibility function only reads these fields."""

    id: uuid.UUID
    company_id: uuid.UUID
    department_id: uuid.UUID | None
    active: bool
    consent_status: ConsentStatus
    email: str


def make_employee(
    *,
    company_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    active: bool = True,
    consent: ConsentStatus = ConsentStatus.GRANTED,
    email: str = "user@approved.com",
) -> MockEmployee:
    """Create a mock employee for testing."""
    return MockEmployee(
        id=uuid.uuid4(),
        company_id=company_id or uuid.uuid4(),
        department_id=department_id,
        active=active,
        consent_status=consent,
        email=email,
    )


class TestEligibilityEngine:
    """UC-13: every reason branch must be tested."""

    def test_fully_eligible(self):
        company_id = uuid.uuid4()
        dept_id = uuid.uuid4()
        emp = make_employee(company_id=company_id, department_id=dept_id)

        ok, reason = check_eligibility(
            employee=emp,
            company_id=company_id,
            caller_company_id=company_id,
            caller_scope_department_ids=[dept_id],
            approved_domains=["approved.com"],
            recent_campaign_count=0,
            frequency_policy={"max_campaigns_per_employee_per_days": 14, "max_campaigns": 1},
        )

        assert ok is True
        assert reason is None

    def test_wrong_company_rejected(self):
        """Tenant isolation: employee from different company."""
        emp = make_employee(company_id=uuid.uuid4())
        caller_company = uuid.uuid4()

        ok, reason = check_eligibility(
            employee=emp,
            company_id=emp.company_id,
            caller_company_id=caller_company,
            caller_scope_department_ids=None,
            approved_domains=["approved.com"],
            recent_campaign_count=0,
            frequency_policy={},
        )

        assert ok is False
        assert "different organisation" in reason.lower()

    def test_out_of_scope_rejected(self):
        """Department scoping: employee outside caller's scope."""
        company_id = uuid.uuid4()
        emp = make_employee(company_id=company_id, department_id=uuid.uuid4())
        caller_scope = [uuid.uuid4()]  # Different department

        ok, reason = check_eligibility(
            employee=emp,
            company_id=company_id,
            caller_company_id=company_id,
            caller_scope_department_ids=caller_scope,
            approved_domains=["approved.com"],
            recent_campaign_count=0,
            frequency_policy={},
        )

        assert ok is False
        assert "scope" in reason.lower()

    def test_inactive_employee_rejected(self):
        emp = make_employee(active=False)
        company_id = emp.company_id

        ok, reason = check_eligibility(
            employee=emp,
            company_id=company_id,
            caller_company_id=company_id,
            caller_scope_department_ids=None,
            approved_domains=["approved.com"],
            recent_campaign_count=0,
            frequency_policy={},
        )

        assert ok is False
        assert "deactivated" in reason.lower()

    def test_pending_consent_rejected(self):
        emp = make_employee(consent=ConsentStatus.PENDING)
        company_id = emp.company_id

        ok, reason = check_eligibility(
            employee=emp,
            company_id=company_id,
            caller_company_id=company_id,
            caller_scope_department_ids=None,
            approved_domains=["approved.com"],
            recent_campaign_count=0,
            frequency_policy={},
        )

        assert ok is False
        assert "consent" in reason.lower()

    def test_revoked_consent_rejected(self):
        emp = make_employee(consent=ConsentStatus.REVOKED)
        company_id = emp.company_id

        ok, reason = check_eligibility(
            employee=emp,
            company_id=company_id,
            caller_company_id=company_id,
            caller_scope_department_ids=None,
            approved_domains=["approved.com"],
            recent_campaign_count=0,
            frequency_policy={},
        )

        assert ok is False
        assert "consent" in reason.lower()

    def test_unapproved_domain_rejected(self):
        emp = make_employee(email="user@evil.com")
        company_id = emp.company_id

        ok, reason = check_eligibility(
            employee=emp,
            company_id=company_id,
            caller_company_id=company_id,
            caller_scope_department_ids=None,
            approved_domains=["approved.com"],
            recent_campaign_count=0,
            frequency_policy={},
        )

        assert ok is False
        assert "domain" in reason.lower()

    def test_frequency_limit_reached(self):
        emp = make_employee()
        company_id = emp.company_id

        ok, reason = check_eligibility(
            employee=emp,
            company_id=company_id,
            caller_company_id=company_id,
            caller_scope_department_ids=None,
            approved_domains=["approved.com"],
            recent_campaign_count=1,  # Already targeted once
            frequency_policy={"max_campaigns_per_employee_per_days": 14, "max_campaigns": 1},
        )

        assert ok is False
        assert "targeted" in reason.lower()

    def test_no_scope_restriction_allows_all_departments(self):
        """company_admin with no department scope can target all departments."""
        company_id = uuid.uuid4()
        emp = make_employee(company_id=company_id, department_id=uuid.uuid4())

        ok, reason = check_eligibility(
            employee=emp,
            company_id=company_id,
            caller_company_id=company_id,
            caller_scope_department_ids=None,  # No restriction
            approved_domains=["approved.com"],
            recent_campaign_count=0,
            frequency_policy={},
        )

        assert ok is True

    def test_case_insensitive_domain_match(self):
        emp = make_employee(email="user@APPROVED.COM")
        company_id = emp.company_id

        ok, reason = check_eligibility(
            employee=emp,
            company_id=company_id,
            caller_company_id=company_id,
            caller_scope_department_ids=None,
            approved_domains=["approved.com"],
            recent_campaign_count=0,
            frequency_policy={},
        )

        assert ok is True
