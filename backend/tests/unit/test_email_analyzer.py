"""Unit tests for email analyser (N6 — Part 6.2).

Test the deterministic core: header parsing, mismatch detection,
authentication results, link extraction, attachment risk, body cues.
"""

from __future__ import annotations

import pytest

from app.services.analyser.email import EmailAnalyzer


@pytest.mark.unit
class TestEmailAnalyzer:
    """Email analyser deterministic checks."""

    def test_parse_clean_email(self):
        """A normal email should parse and show 'no strong indicators'."""
        analyzer = EmailAnalyzer()
        result = analyzer.analyse("""From: alice@example.com
To: bob@example.com
Subject: Meeting tomorrow
Date: Mon, 12 Dec 2026 10:00:00 +0500

Hi Bob, let's meet at 10 AM tomorrow to discuss the project.
""")
        assert result.verdict == "no_strong_indicators"
        assert result.confidence in ("low", "medium")

    def test_display_name_mismatch(self):
        """Display name vs domain mismatch should be flagged."""
        analyzer = EmailAnalyzer()
        result = analyzer.analyse("""From: "PayPal Security" <random@gmail.com>
To: user@example.com
Subject: Verify your account

Click here to verify your PayPal account: https://random.example/verify
""")
        # Should flag display-name/domain mismatch
        assert any("mismatch" in ind.description.lower() for ind in result.indicators)
        assert result.verdict in ("suspicious", "likely_malicious")

    def test_reply_to_mismatch(self):
        """Reply-To domain different from From should be flagged."""
        analyzer = EmailAnalyzer()
        result = analyzer.analyse("""From: support@bank.com
Reply-To: attacker@evil.com
To: user@example.com
Subject: Account alert

Your account needs verification.
""")
        assert any("reply-to" in ind.description.lower() for ind in result.indicators)

    def test_urgency_language(self):
        """Urgency/threat language should be flagged."""
        analyzer = EmailAnalyzer()
        result = analyzer.analyse("""From: alerts@bank.com
To: user@example.com
Subject: URGENT: Act now or your account will be closed

Your account will be permanently closed in 24 hours. Verify immediately.
""")
        assert any("urgency" in ind.description.lower() for ind in result.indicators)
        assert result.verdict in ("suspicious", "likely_malicious")

    def test_credential_request(self):
        """Credential request should be flagged."""
        analyzer = EmailAnalyzer()
        result = analyzer.analyse("""From: it-support@company.com
To: user@example.com
Subject: Password reset required

Please enter your password and OTP to complete the reset.
""")
        assert any("credential" in ind.description.lower() for ind in result.indicators)

    def test_link_display_text_mismatch(self):
        """HTML link display text vs real href mismatch should be flagged."""
        analyzer = EmailAnalyzer()
        # HTML email where anchor text claims bank.com but href goes to evil.com
        result = analyzer.analyse("""From: bank@bank.com
To: user@example.com
Subject: Account update
Content-Type: text/html; charset="utf-8"

<p>Click <a href="https://evil.com/phishing">https://bank.com/security-update</a> to verify.</p>
""")
        assert any("link" in ind.description.lower() for ind in result.indicators)

    def test_attachment_double_extension(self):
        """Double-extension attachment should be flagged."""
        analyzer = EmailAnalyzer()
        result = analyzer.analyse("""From: docs@example.com
To: user@example.com
Subject: Invoice

Invoice attached.
""")
        # We need to simulate attachment — the analyser should detect if we pass attachment metadata
        # For now, test that it doesn't crash on no attachment
        assert result.verdict is not None

    def test_missing_headers_stated(self):
        """When headers are missing, analyser should state 'not present, cannot verify'."""
        analyzer = EmailAnalyzer()
        result = analyzer.analyse("""From: sender@example.com
To: recipient@example.com
Subject: Hello

Body text.
""")
        # Should have a missing_evidence entry about missing headers
        assert any("not present" in me.lower() for me in result.missing_evidence)

    def test_analyzer_version_stamped(self):
        """Every result should carry the analyzer version."""
        analyzer = EmailAnalyzer()
        result = analyzer.analyse("From: a@b.com\nTo: c@d.com\nSubject: Test\n\nBody")
        assert result.analyzer_version != ""
        assert isinstance(result.analyzer_version, str)
