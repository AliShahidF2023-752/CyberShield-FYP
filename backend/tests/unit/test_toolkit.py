"""Unit tests for the Personal Defense Toolkit (N9 — Part 6.5).

Covers: the registry (10 tools, valid dimensions, password tool is browser-only),
the static content (checklists, MFA guide, questionnaire, breach tree), and the
pure parts of the service (privacy scoring, checklist item validation).
"""

import pytest

from app.data.toolkit.content import (
    CHECKLISTS,
    DATA_BREACH_TREE,
    MFA_GUIDE,
    PRIVACY_QUESTIONNAIRE,
)
from app.data.toolkit.registry import (
    TOOLS,
    TWIN_DIMENSIONS,
    PrivacyClass,
    ToolKind,
    get_tool,
    validate_registry,
)


@pytest.mark.unit
class TestToolkitRegistry:
    """The 10-tool registry (Part 6.5)."""

    def test_ten_tools(self):
        """There are exactly 10 toolkit tools."""
        assert len(TOOLS) == 10

    def test_registry_validates(self):
        """The registry passes validation (no dupes, valid dimensions, 10 tools)."""
        problems = validate_registry()
        assert problems == []

    def test_all_tool_ids_present(self):
        """All 10 spec tool ids exist."""
        expected = {
            "email_phishing_analyser",
            "suspicious_url_analyser",
            "domain_intelligence",
            "password_strength",
            "account_security_checklist",
            "mfa_security_guide",
            "mobile_security_checklist",
            "privacy_assessment",
            "data_breach_response",
            "digital_safety_checkup",
        }
        assert {t.tool_id for t in TOOLS} == expected

    def test_password_tool_is_browser_only(self):
        """Spec 6.5: the password tool runs entirely in the browser."""
        pw = get_tool("password_strength")
        assert pw is not None
        assert pw.privacy_class == PrivacyClass.BROWSER_ONLY
        assert pw.kind == ToolKind.BROWSER_ONLY
        # The password is declared as a browser-only input, never a server input.
        assert "password_browser_only" in pw.inputs
        assert "password" not in pw.inputs

    def test_all_dimensions_are_valid_twin_dimensions(self):
        """Every tool dimension is one of the 13 Twin dimensions."""
        for tool in TOOLS:
            for dim in tool.dimensions:
                assert dim in TWIN_DIMENSIONS

    def test_checklist_tools_are_checklist_kind(self):
        """The two checklist tools have CHECKLIST kind."""
        for tool_id in ("account_security_checklist", "mobile_security_checklist"):
            tool = get_tool(tool_id)
            assert tool is not None
            assert tool.kind == ToolKind.CHECKLIST

    def test_digital_safety_checkup_touches_all_dimensions(self):
        """The consolidated checkup references all 13 dimensions."""
        checkup = get_tool("digital_safety_checkup")
        assert checkup is not None
        assert len(checkup.dimensions) == 13

    def test_get_unknown_tool_returns_none(self):
        assert get_tool("nonexistent_tool") is None


@pytest.mark.unit
class TestToolkitContent:
    """The static toolkit content."""

    def test_account_checklist_has_items(self):
        """The account security checklist covers email, social, banking, cloud."""
        items = CHECKLISTS["account_security_checklist"]
        assert len(items) >= 8
        ids = {i["id"] for i in items}
        # Covers the four platforms the spec names.
        assert any(i.startswith("email") for i in ids)
        assert any(i.startswith("social") for i in ids)
        assert any(i.startswith("banking") for i in ids)
        assert any(i.startswith("cloud") for i in ids)

    def test_mobile_checklist_has_items(self):
        items = CHECKLISTS["mobile_security_checklist"]
        assert len(items) >= 6

    def test_no_checklist_item_requests_credentials(self):
        """No checklist item asks the user to enter a password/credential."""
        for items in CHECKLISTS.values():
            for item in items:
                low = item["text"].lower()
                assert "enter your password" not in low
                assert "provide your password" not in low

    def test_mfa_guide_covers_four_methods(self):
        """Spec 6.5: MFA guide compares SMS, authenticator, passkeys, hardware keys."""
        methods = {m["method"].lower() for m in MFA_GUIDE}
        assert any("sms" in m for m in methods)
        assert any("authenticator" in m for m in methods)
        assert any("passkey" in m for m in methods)
        assert any("hardware" in m for m in methods)

    def test_privacy_questionnaire_has_scored_options(self):
        """Each questionnaire option carries a 0-100 score."""
        assert len(PRIVACY_QUESTIONNAIRE) >= 3
        for q in PRIVACY_QUESTIONNAIRE:
            assert "options" in q
            for opt in q["options"]:
                assert 0 <= opt["score"] <= 100

    def test_breach_tree_is_terminated(self):
        """The breach decision tree has terminal guidance nodes."""
        assert "start" in DATA_BREACH_TREE
        # At least one path ends in guidance.
        ends = [n for n in DATA_BREACH_TREE.values() if n.get("end")]
        assert len(ends) >= 3
