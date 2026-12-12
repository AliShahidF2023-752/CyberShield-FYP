"""Unit tests for the Incident Companion workflow (N8 — Part 6.4).

Tests the eight-state workflow machine, the 11 playbooks validate, no step
requests credentials, and the N-6 disclaimer is present.
"""

from __future__ import annotations

import pytest

from app.data.playbooks.incident_playbooks_v1 import (
    INCIDENT_CATEGORIES,
    INCIDENT_DISCLAIMER,
    PLAYBOOKS,
    WORKFLOW_STATES,
    get_playbook,
    validate_playbooks,
)
from app.services.incident_service import IncidentService


@pytest.mark.unit
class TestIncidentPlaybooks:
    """The 11 authored playbooks (Part 6.4)."""

    def test_eleven_playbooks_one_per_category(self):
        """There are exactly 11 playbooks covering the 11 categories."""
        assert len(PLAYBOOKS) == 11
        assert len(INCIDENT_CATEGORIES) == 11
        categories = {pb["category"] for pb in PLAYBOOKS}
        assert categories == set(INCIDENT_CATEGORIES)

    def test_playbooks_validate(self):
        """All playbooks pass schema validation (no missing keys, no credential requests)."""
        problems = validate_playbooks()
        assert problems == []

    def test_no_step_requests_credentials(self):
        """Spec 6.4: no step contains a request for credentials."""
        for pb in PLAYBOOKS:
            all_steps = pb["containment_steps"] + pb["verification_checks"] + pb["what_not_to_do"]
            for step in all_steps:
                low = step.lower()
                assert "enter your password" not in low
                assert "provide your password" not in low
                assert "give me your password" not in low

    def test_every_playbook_has_disclaimer(self):
        """Every playbook carries the N-6 disclaimer."""
        for pb in PLAYBOOKS:
            assert pb["disclaimer"] == INCIDENT_DISCLAIMER
            assert "not a replacement" in pb["disclaimer"].lower()

    def test_get_playbook_by_category(self):
        """get_playbook returns the right playbook."""
        pb = get_playbook("suspected_ransomware")
        assert pb is not None
        assert pb["category"] == "suspected_ransomware"
        assert pb["urgency"] == "critical"

    def test_get_unknown_playbook_returns_none(self):
        assert get_playbook("nonexistent_category") is None

    def test_ransomware_says_do_not_pay(self):
        """The ransomware playbook explicitly says do not pay."""
        pb = get_playbook("suspected_ransomware")
        assert any(
            "do not pay" in s.lower() or "not pay" in s.lower() for s in pb["what_not_to_do"]
        )


@pytest.mark.unit
class TestIncidentWorkflow:
    """The eight-state workflow machine."""

    def test_workflow_states_in_order(self):
        assert WORKFLOW_STATES == [
            "understand",
            "assess",
            "prioritise",
            "guide",
            "secure",
            "verify",
            "document",
            "educate",
        ]

    def test_valid_forward_transition(self):
        assert IncidentService.is_valid_transition("understand", "assess")
        assert IncidentService.is_valid_transition("document", "educate")

    def test_cannot_skip_state(self):
        assert not IncidentService.is_valid_transition("understand", "guide")
        assert not IncidentService.is_valid_transition("assess", "educate")

    def test_cannot_go_backwards(self):
        assert not IncidentService.is_valid_transition("guide", "assess")

    def test_cannot_transition_from_educate(self):
        """educate is terminal."""
        assert not IncidentService.is_valid_transition("educate", "understand")
        assert IncidentService.next_state("educate") is None

    def test_next_state_helper(self):
        assert IncidentService.next_state("understand") == "assess"
        assert IncidentService.next_state("secure") == "verify"
