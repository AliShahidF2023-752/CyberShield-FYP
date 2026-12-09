"""Unit tests for the LLM email generator (M7, UC-14, US-11).

Tests use a mocked LLM client — no real model calls.
"""

import json
import uuid
from dataclasses import dataclass

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.llm.client import LLMResponse
from app.llm.generator import EmailGenerator, GenerationResult

TEST_DATABASE_URL = "postgresql+asyncpg://cybershield@localhost:5432/cybershield_test"


@pytest_asyncio.fixture
async def session():
    """Async session against the test database."""
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@dataclass
class MockLLMClient:
    """Mock LLM client that returns configurable responses."""

    response: LLMResponse

    async def chat_completion(self, messages, **kwargs) -> LLMResponse:  # noqa: ARG002
        return self.response

    async def close(self):
        pass


def make_success_response(content: dict) -> LLMResponse:
    """Create a successful LLM response with valid JSON content."""
    return LLMResponse(
        content=json.dumps(content),
        model="qwen-test",
        latency_ms=150,
        input_tokens=100,
        output_tokens=200,
        success=True,
    )


def make_failure_response(error_code: str = "timeout") -> LLMResponse:
    """Create a failed LLM response."""
    return LLMResponse(
        content="",
        model="qwen-test",
        latency_ms=60000,
        input_tokens=None,
        output_tokens=None,
        success=False,
        error_code=error_code,
    )


VALID_EMAIL_JSON = {
    "subject": "Urgent: Account verification required",
    "body_html": (
        '<p>Dear Employee, please <a href="{{TRACKING_URL}}">'
        "verify your account</a> within 24 hours.</p>"
    ),
    "body_text": "Dear Employee, please verify your account within 24 hours.",
    "display_link_text": "Verify Account",
    "red_flags": ["Urgency language", "Suspicious link", "Threat of account closure"],
    "educational_summary": (
        "This simulates a credential-harvesting phishing email using urgency pressure."
    ),
    "weakness_tags": ["urgency", "authority"],
}


class TestEmailGeneratorSuccess:
    """Happy path: LLM returns valid JSON."""

    @pytest.mark.asyncio
    async def test_valid_generation(self, session):
        """Valid LLM output → success result."""
        mock_client = MockLLMClient(make_success_response(VALID_EMAIL_JSON))
        generator = EmailGenerator(
            session, uuid.uuid4(), llm_client=mock_client
        )

        result = await generator.generate(scenario_type="credential_harvest")

        assert result.success is True
        assert result.fallback_used is False
        assert result.subject == "Urgent: Account verification required"
        assert "{{TRACKING_URL}}" in result.body_html
        assert len(result.red_flags) == 3

    @pytest.mark.asyncio
    async def test_html_sanitised(self, session):
        """Output HTML is sanitised (script tags cause rejection → fallback)."""
        malicious = VALID_EMAIL_JSON.copy()
        malicious["body_html"] = (
            '<p>Hello</p><script>alert(1)</script><a href="{{TRACKING_URL}}">link</a>'
        )
        mock_client = MockLLMClient(make_success_response(malicious))
        generator = EmailGenerator(session, uuid.uuid4(), llm_client=mock_client)

        result = await generator.generate(scenario_type="malicious_link")

        # Script tag causes SanitiserError → fallback is used
        assert result.fallback_used is True
        assert "<script" not in result.body_html.lower()


class TestEmailGeneratorFallback:
    """US-11 AC3: fallback on any failure."""

    @pytest.mark.asyncio
    async def test_llm_timeout_falls_back(self, session):
        """LLM timeout → fallback to template."""
        mock_client = MockLLMClient(make_failure_response("timeout"))
        generator = EmailGenerator(session, uuid.uuid4(), llm_client=mock_client)

        result = await generator.generate(scenario_type="credential_harvest")

        assert result.fallback_used is True
        # Success depends on whether approved templates exist in test DB

    @pytest.mark.asyncio
    async def test_invalid_json_falls_back(self, session):
        """Non-JSON LLM output → fallback."""
        bad_response = LLMResponse(
            content="This is not JSON at all",
            model="qwen-test",
            latency_ms=200,
            input_tokens=50,
            output_tokens=30,
            success=True,
        )
        mock_client = MockLLMClient(bad_response)
        generator = EmailGenerator(session, uuid.uuid4(), llm_client=mock_client)

        result = await generator.generate(scenario_type="malicious_link")

        assert result.fallback_used is True

    @pytest.mark.asyncio
    async def test_missing_fields_falls_back(self, session):
        """JSON missing required fields → fallback."""
        incomplete = {"subject": "Test"}  # Missing body_html, etc.
        mock_client = MockLLMClient(make_success_response(incomplete))
        generator = EmailGenerator(session, uuid.uuid4(), llm_client=mock_client)

        result = await generator.generate(scenario_type="qr_code")

        assert result.fallback_used is True

    @pytest.mark.asyncio
    async def test_no_tracking_placeholder_falls_back(self, session):
        """Output without {{TRACKING_URL}} → fallback."""
        no_placeholder = VALID_EMAIL_JSON.copy()
        no_placeholder["body_html"] = "<p>No link here at all</p>"
        mock_client = MockLLMClient(make_success_response(no_placeholder))
        generator = EmailGenerator(session, uuid.uuid4(), llm_client=mock_client)

        result = await generator.generate(scenario_type="banking_scam")

        assert result.fallback_used is True

    @pytest.mark.asyncio
    async def test_connection_error_falls_back(self, session):
        """Network error → fallback."""
        mock_client = MockLLMClient(make_failure_response("connection_error:ConnectError"))
        generator = EmailGenerator(session, uuid.uuid4(), llm_client=mock_client)

        result = await generator.generate(scenario_type="otp_scam")

        assert result.fallback_used is True


class TestGenerationResult:
    """GenerationResult dataclass behaviour."""

    def test_success_result(self):
        r = GenerationResult(
            success=True,
            subject="Test",
            body_html="<p>Hi</p>",
        )
        assert r.success is True
        assert r.fallback_used is False
        assert r.error is None

    def test_fallback_result(self):
        r = GenerationResult(
            success=True,
            subject="Fallback Template",
            fallback_used=True,
            fallback_template_id="abc-123",
        )
        assert r.fallback_used is True
        assert r.fallback_template_id == "abc-123"

    def test_failure_result(self):
        r = GenerationResult(
            success=False,
            error="No approved templates available",
        )
        assert r.success is False
        assert r.error is not None
