"""Browser extension service (M13, UC-39/40; US-37).

SPEC RULE 7: extension sends only a salted domain hash, never URLs or history.
domain_hash = SHA-256(salt + registrable domain).
Policy from company settings; cross-tenant isolation enforced.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.browser import (
    BrowserEnrollment,
    BrowserEventType,
    BrowserSecurityEvent,
    PolicyAction,
)
from app.models.employee import Employee


def compute_domain_hash(salt: str, domain: str) -> str:
    """
    Compute the salted domain hash (spec rule 7).

    The extension computes this client-side; the salt is distributed
    at enrolment. Server-side verification uses the same function.
    """
    return hashlib.sha256(f"{salt}{domain.lower()}".encode()).hexdigest()


def hash_enrollment_token(raw_token: str) -> str:
    """SHA-256 hash of the enrolment token (hash-only storage)."""
    return hashlib.sha256(raw_token.encode()).hexdigest()


def generate_enrollment_token() -> str:
    """Generate a cryptographically random enrolment token (32 hex chars).

    The raw token is returned to the caller ONCE (shown in the employee
    dashboard); only its SHA-256 hash is ever stored (spec: enrollment
    tokens stored hashed only, same rule as tracking/assignment tokens).
    """
    import secrets

    return secrets.token_hex(16)


class BrowserService:
    """Enrolment, policy, verdict queries, event batching."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def enrol(
        self,
        employee_id: uuid.UUID,
        raw_token: str,
        extension_instance_id: str,
        extension_version: str | None = None,
        consent_confirmed: bool = False,
    ) -> tuple[BrowserEnrollment | None, str | None]:
        """
        Enrol the extension for an employee.

        US-37 AC1: consent declined → nothing stored, no data collected.
        Returns (enrollment, error_reason).
        """
        # Verify employee exists + get company/salt context
        emp_result = await self.session.execute(select(Employee).where(Employee.id == employee_id))
        employee = emp_result.scalar_one_or_none()
        if employee is None:
            return None, "Employee not found"

        # Verify token (lookup by hash)
        token_hash = hash_enrollment_token(raw_token)
        existing = await self.session.execute(
            select(BrowserEnrollment).where(BrowserEnrollment.enrollment_token_hash == token_hash)
        )
        enrollment_row = existing.scalar_one_or_none()

        if enrollment_row is not None:
            # Already enrolled — update instance
            if not consent_confirmed:
                # Consent declined on re-enrol → nothing stored
                return None, "Consent not confirmed — nothing stored"
            enrollment_row.extension_instance_id = extension_instance_id
            enrollment_row.consent_confirmed = True
            enrollment_row.enabled = True
            enrollment_row.last_seen_at = datetime.now(UTC)
            enrollment_row.extension_version = extension_version
            await self.session.flush()
            return enrollment_row, None

        # US-37 AC1: consent declined → nothing stored
        if not consent_confirmed:
            return None, "Consent not confirmed — nothing stored"

        # Employee-issued tokens (dashboard "Get protection token"): the raw
        # token is shown once; only its hash is stored. If this employee has
        # a current issued token, it must match — otherwise reject.
        issued = await self.session.execute(
            select(BrowserEnrollment).where(
                BrowserEnrollment.employee_id == employee_id,
                BrowserEnrollment.issued_token_hash.isnot(None),
            )
        )
        issued_row = issued.scalar_one_or_none()
        if issued_row is not None and issued_row.issued_token_hash != token_hash:
            return None, "Invalid or expired enrolment token"

        if issued_row is not None:
            # Enrol against the employee's issued-token row
            issued_row.extension_instance_id = extension_instance_id
            issued_row.enrollment_token_hash = token_hash
            issued_row.consent_confirmed = True
            issued_row.enabled = True
            issued_row.last_seen_at = datetime.now(UTC)
            issued_row.extension_version = extension_version
            await self.session.flush()
            return issued_row, None

        # First-time enrolment with a free-form token (create the row)
        enrollment = BrowserEnrollment(
            company_id=employee.company_id,
            employee_id=employee_id,
            extension_instance_id=extension_instance_id,
            enrollment_token_hash=token_hash,
            consent_confirmed=True,
            enabled=True,
            last_seen_at=datetime.now(UTC),
            extension_version=extension_version,
        )
        self.session.add(enrollment)
        await self.session.flush()
        return enrollment, None

    async def issue_enrollment_token(self, employee_id: uuid.UUID) -> tuple[str, str | None]:
        """
        Issue a one-time enrolment token for an employee (dashboard flow).

        Returns (raw_token, error). The raw token is shown ONCE in the
        dashboard; only its SHA-256 hash is stored (spec: enrollment tokens
        stored hashed only). Re-issuing replaces the previous token.
        """
        emp_result = await self.session.execute(select(Employee).where(Employee.id == employee_id))
        employee = emp_result.scalar_one_or_none()
        if employee is None:
            return "", "Employee not found"

        raw_token = generate_enrollment_token()
        token_hash = hash_enrollment_token(raw_token)

        # Reuse the employee's existing enrollment row if present, else create
        # a placeholder row carrying only the issued-token hash.
        existing = await self.session.execute(
            select(BrowserEnrollment).where(BrowserEnrollment.employee_id == employee_id)
        )
        row = existing.scalar_one_or_none()
        if row is not None:
            row.issued_token_hash = token_hash
        else:
            row = BrowserEnrollment(
                company_id=employee.company_id,
                employee_id=employee_id,
                extension_instance_id="pending",
                enrollment_token_hash=hash_enrollment_token("placeholder:" + str(employee_id)),
                issued_token_hash=token_hash,
                consent_confirmed=False,
                enabled=False,
            )
            self.session.add(row)
        await self.session.flush()
        return raw_token, None

    async def get_policy(self, company_id: uuid.UUID) -> dict:
        """
        Fetch the extension policy for a company (cross-tenant isolated).

        Policy: deny-list domains → BLOCK, allow-list → ALLOW, else WARN.
        Salt for domain hashing distributed here (at enrolment/policy fetch).
        """
        # Company salt from company settings (per-company salt)
        # For now derive from company_id (production: company_settings table)
        salt = hashlib.sha256(f"browser-salt:{company_id}".encode()).hexdigest()[:32]

        return {
            "salt": salt,
            "policy": {
                "deny_list": [],  # Seeded per company in production
                "allow_list": [],
                "default_action": "warn",
            },
            "batch_interval_seconds": 30,
            "batch_max_events": 10,
        }

    async def query_verdict(
        self,
        company_id: uuid.UUID,
        domain_hash: str,
    ) -> dict:
        """
        Query a domain verdict by hash (spec rule 7: hash only, no URL).

        Returns cached verdict if available, else "unknown".
        """
        # Check prior events for this domain hash (reputation cache)
        result = await self.session.execute(
            select(BrowserSecurityEvent)
            .where(
                BrowserSecurityEvent.company_id == company_id,
                BrowserSecurityEvent.domain_hash == domain_hash,
                BrowserSecurityEvent.event_type.in_(
                    (BrowserEventType.THREAT_REPORTED, BrowserEventType.WARNING_IGNORED)
                ),
            )
            .order_by(BrowserSecurityEvent.occurred_at.desc())
            .limit(1)
        )
        last_event = result.scalar_one_or_none()

        if last_event is None:
            return {"verdict": "unknown", "action": "warn"}

        # Warning/display and safe-decision events are telemetry, not verdicts.
        # Only explicit threat reports and ignored warnings can establish a
        # cached verdict; otherwise later telemetry would erase a report.
        if last_event.event_type == BrowserEventType.THREAT_REPORTED:
            return {"verdict": "malicious", "action": "block"}
        if last_event.event_type == BrowserEventType.WARNING_IGNORED:
            return {"verdict": "high_risk", "action": "warn"}

        return {"verdict": "unknown", "action": "warn"}

    async def record_event_batch(
        self,
        company_id: uuid.UUID,
        employee_id: uuid.UUID,
        extension_instance_id: str,
        events: list[dict],
    ) -> int:
        """
        Record a batch of extension events (append-only).

        Each event: {event_type, domain_hash, risk_category?, policy_action?}
        SECURITY: payloads contain ONLY domain hashes — never URLs.
        """
        recorded = 0
        now = datetime.now(UTC)

        for evt in events:
            event_type = BrowserEventType(evt["event_type"])
            domain_hash = evt["domain_hash"]

            # SECURITY CHECK: reject any payload with URL-like fields
            forbidden_keys = {
                "url",
                "path",
                "query",
                "full_url",
                "href",
                "link",
                "uri",
                "original_url",
                "target_url",
                "destination",
                "redirect",
            }
            if forbidden_keys & set(evt.keys()):
                raise ValueError("Event payload contains forbidden URL-like fields")

            event = BrowserSecurityEvent(
                company_id=company_id,
                employee_id=employee_id,
                extension_instance_id=extension_instance_id,
                event_type=event_type,
                domain_hash=domain_hash,
                risk_category=evt.get("risk_category"),
                policy_action=PolicyAction(evt["policy_action"])
                if evt.get("policy_action")
                else None,
                occurred_at=now,
                metadata_json=evt.get("metadata"),
            )
            self.session.add(event)
            recorded += 1

        await self.session.flush()
        return recorded
