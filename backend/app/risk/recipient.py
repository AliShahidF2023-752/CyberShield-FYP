"""Risk alert recipient rules (M10, BR-06).

SPEC RULE 8: managers see awareness data only. Risk alert emails go to
employee + their direct manager. Critical tier + credential submission
ALSO notifies company admin (separate message).
"""

from __future__ import annotations


def risk_recipient_role(tier: str, credential_submitted: bool) -> str:
    """
    Return the recipient role for a risk alert.

    - Tier Critical + credential_form_submitted → 'company_admin' (also employee)
    - Otherwise → 'department_manager' (employee always gets their own)
    """
    if tier == "Critical" and credential_submitted:
        return "company_admin"
    return "department_manager"


def should_notify_managers(tier: str) -> bool:
    """Manager notification applies for Critical and High Risk tiers."""
    return tier in ("Critical", "High Risk")
