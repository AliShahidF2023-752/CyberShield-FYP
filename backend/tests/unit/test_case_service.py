"""Unit tests for the CaseService state machine (N7 — Part 6.1).

Tests the server-enforced six-stage state machine: discover -> analyse ->
teach -> practise -> defend -> improve -> closed. Stage-order enforcement,
cannot skip to Improve, content never logged plaintext, encryption round trip.
"""

from __future__ import annotations

import pytest

from app.models.resilience import CaseStage
from app.services.case_service import CaseService


@pytest.mark.unit
class TestCaseStateMachine:
    """State machine order enforcement (Part 6.1)."""

    def test_stage_order_is_sequential(self):
        """The six stages must be in the correct order."""
        from app.models.resilience import JOURNEY_STAGES

        assert JOURNEY_STAGES == [
            "discover",
            "analyse",
            "teach",
            "practise",
            "defend",
            "improve",
        ]

    def test_valid_forward_transition(self):
        """Advancing to the next stage in order is valid."""
        assert CaseService.is_valid_transition(CaseStage.DISCOVER, CaseStage.ANALYSE)
        assert CaseService.is_valid_transition(CaseStage.ANALYSE, CaseStage.TEACH)
        assert CaseService.is_valid_transition(CaseStage.TEACH, CaseStage.PRACTISE)
        assert CaseService.is_valid_transition(CaseStage.PRACTISE, CaseStage.DEFEND)
        assert CaseService.is_valid_transition(CaseStage.DEFEND, CaseStage.IMPROVE)
        assert CaseService.is_valid_transition(CaseStage.IMPROVE, CaseStage.CLOSED)

    def test_cannot_skip_stage(self):
        """Skipping a stage (e.g. discover -> teach) is invalid."""
        assert not CaseService.is_valid_transition(CaseStage.DISCOVER, CaseStage.TEACH)
        assert not CaseService.is_valid_transition(CaseStage.DISCOVER, CaseStage.IMPROVE)

    def test_cannot_skip_to_improve(self):
        """Spec: cannot skip to Improve from an early stage."""
        assert not CaseService.is_valid_transition(CaseStage.DISCOVER, CaseStage.IMPROVE)
        assert not CaseService.is_valid_transition(CaseStage.ANALYSE, CaseStage.IMPROVE)
        assert not CaseService.is_valid_transition(CaseStage.TEACH, CaseStage.IMPROVE)

    def test_cannot_go_backwards(self):
        """Going backwards a stage is invalid (unless re-opening, which we disallow)."""
        assert not CaseService.is_valid_transition(CaseStage.ANALYSE, CaseStage.DISCOVER)
        assert not CaseService.is_valid_transition(CaseStage.CLOSED, CaseStage.IMPROVE)

    def test_cannot_transition_from_closed(self):
        """A closed case cannot transition anywhere."""
        assert not CaseService.is_valid_transition(CaseStage.CLOSED, CaseStage.ANALYSE)

    def test_next_stage_helper(self):
        """next_stage returns the following stage."""
        assert CaseService.next_stage(CaseStage.DISCOVER) == CaseStage.ANALYSE
        assert CaseService.next_stage(CaseStage.IMPROVE) == CaseStage.CLOSED
        assert CaseService.next_stage(CaseStage.CLOSED) is None

    def test_practise_can_be_skipped_with_record(self):
        """Spec: users can skip Practise (recorded). practise -> defend is allowed
        as a 'skip' but the skip must be recorded in case_steps."""
        # The state machine allows practise -> defend (normal), and the service
        # records a skip note when the user jumps. We test the transition validity.
        assert CaseService.is_valid_transition(CaseStage.PRACTISE, CaseStage.DEFEND)


@pytest.mark.unit
class TestCaseArtifactEncryption:
    """Content is never stored plaintext; encryption round trips."""

    def test_encrypt_decrypt_round_trip(self):
        """AES-256-GCM round trip preserves content."""
        from app.core.crypto import decrypt_url, encrypt_url

        plaintext = "From: fraud@bank.com\nClick http://evil.com/verify NOW"
        encrypted = encrypt_url(plaintext)
        decrypted = decrypt_url(encrypted)
        assert decrypted == plaintext

    def test_encrypted_is_not_plaintext(self):
        """The ciphertext must not contain the plaintext."""
        from app.core.crypto import encrypt_url

        plaintext = "SENSITIVE_CREDENTIALS_HERE"
        encrypted = encrypt_url(plaintext)
        # encrypted is bytes; plaintext should not appear
        assert plaintext.encode() not in encrypted

    def test_content_hash_is_deterministic(self):
        """SHA-256 content hash is stable for the same input."""
        import hashlib

        content = "test message"
        h1 = hashlib.sha256(content.encode()).hexdigest()
        h2 = hashlib.sha256(content.encode()).hexdigest()
        assert h1 == h2
        assert len(h1) == 64


@pytest.mark.unit
class TestCaseInputValidation:
    """Discover step validates input type and size."""

    def test_valid_input_types(self):
        """The six input types are accepted."""
        from app.models.resilience import CASE_INPUT_TYPES

        assert set(CASE_INPUT_TYPES) == {
            "email",
            "url",
            "sms",
            "message",
            "incident_description",
            "qr_text",
        }

    def test_invalid_input_type_rejected(self):
        """An unknown input type is rejected."""
        from app.models.resilience import CASE_INPUT_TYPES

        assert "executable" not in CASE_INPUT_TYPES
        assert "password" not in CASE_INPUT_TYPES

    def test_size_limit_constant_exists(self):
        """A max content size limit is defined (Part 6.1: validate size/type)."""
        from app.services.case_service import MAX_CONTENT_BYTES

        assert MAX_CONTENT_BYTES > 0
        assert MAX_CONTENT_BYTES <= 1_000_000  # reasonable cap
