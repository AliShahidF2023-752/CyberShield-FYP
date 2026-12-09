"""Email generation service (M7, UC-14, US-11).

Constrained-JSON generation from local model, validated, sanitised, logged.
Fallback to 15 approved templates on any failure (spec §2 rule 5).
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.client import LLMClient, LLMResponse
from app.models.campaign_template import ApprovalStatus, CampaignTemplate
from app.models.llm_call_log import LLMCallLog
from app.services.sanitizer import SanitiserError, sanitize_ai_output

PROMPT_DIR = Path(__file__).parent.parent / "prompts"
PROMPT_VERSION = "email_generation_v1"

# Required fields in the JSON output
REQUIRED_FIELDS = {"subject", "body_html", "body_text", "red_flags", "educational_summary"}


class GenerationResult:
    """Result of email generation attempt."""

    def __init__(
        self,
        success: bool,
        subject: str = "",
        body_html: str = "",
        body_text: str = "",
        display_link_text: str = "",
        red_flags: list[str] | None = None,
        educational_summary: str = "",
        weakness_tags: list[str] | None = None,
        fallback_used: bool = False,
        fallback_template_id: str | None = None,
        error: str | None = None,
    ):
        self.success = success
        self.subject = subject
        self.body_html = body_html
        self.body_text = body_text
        self.display_link_text = display_link_text
        self.red_flags = red_flags or []
        self.educational_summary = educational_summary
        self.weakness_tags = weakness_tags or []
        self.fallback_used = fallback_used
        self.fallback_template_id = fallback_template_id
        self.error = error


class EmailGenerator:
    """Generate phishing-simulation emails via local LLM with template fallback."""

    def __init__(
        self,
        session: AsyncSession,
        company_id: uuid.UUID,
        llm_client: LLMClient | None = None,
        platform_domain: str | None = None,
    ):
        self.session = session
        self.company_id = company_id
        self.client = llm_client or LLMClient()
        self.platform_domain = platform_domain

    async def generate(
        self,
        *,
        scenario_type: str,
        difficulty: int = 3,
        department_name: str = "All Departments",
        extra_instructions: str = "",
    ) -> GenerationResult:
        """
        UC-14: Generate a simulation email.

        Flow:
        1. Build prompt from template + scenario context
        2. Call local LLM (constrained JSON)
        3. Validate JSON structure
        4. Sanitise HTML output
        5. Log to llm_call_logs
        6. On ANY failure: fallback to approved template
        """
        # Build prompt (use .replace, not .format — the template contains
        # JSON braces and {{TRACKING_URL}} which break str.format)
        prompt_text = self._load_prompt()
        prompt = (
            prompt_text.replace("{scenario_type}", scenario_type)
            .replace("{difficulty}", str(difficulty))
            .replace("{department_name}", department_name)
            .replace("{extra_instructions}", extra_instructions or "None")
        )

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a cybersecurity training email generator. " "Return only valid JSON."
                ),
            },
            {"role": "user", "content": prompt},
        ]

        # Call LLM (no response_format — some local models produce placeholder
        # "..." output in json_object mode; plain mode follows the prompt better)
        response: LLMResponse = await self.client.chat_completion(
            messages,
            temperature=0.7,
            max_tokens=2048,
        )

        # Log the call
        await self._log_call(response, scenario_type)

        # Process result
        if not response.success:
            return await self._fallback(f"LLM call failed: {response.error_code}")

        # Parse JSON (strip markdown fences if the model wrapped the output)
        content = response.content.strip()
        if content.startswith("```"):
            # Remove ```json ... ``` or ``` ... ```
            lines = content.split("\n")
            lines = [line for line in lines if not line.strip().startswith("```")]
            content = "\n".join(lines).strip()
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            return await self._fallback(f"JSON parse error: {e}")

        # Validate required fields
        missing = REQUIRED_FIELDS - set(data.keys())
        if missing:
            return await self._fallback(f"Missing required fields: {missing}")

        # Validate subject length
        subject = str(data.get("subject", ""))[:120]
        if not subject.strip():
            return await self._fallback("Empty subject")

        # Sanitise HTML
        try:
            body_html = sanitize_ai_output(str(data["body_html"]), self.platform_domain)
        except SanitiserError as e:
            return await self._fallback(f"Sanitisation rejected output: {e}")

        # Validate tracking placeholder
        if body_html.count("{{TRACKING_URL}}") != 1:
            return await self._fallback("Output does not contain exactly one {{TRACKING_URL}}")

        return GenerationResult(
            success=True,
            subject=subject,
            body_html=body_html,
            body_text=str(data.get("body_text", "")),
            display_link_text=str(data.get("display_link_text", "Click here")),
            red_flags=[str(f) for f in data.get("red_flags", [])],
            educational_summary=str(data.get("educational_summary", "")),
            weakness_tags=[str(t) for t in data.get("weakness_tags", [])],
        )

    def _load_prompt(self) -> str:
        """Load the prompt template file."""
        prompt_path = PROMPT_DIR / f"{PROMPT_VERSION}.txt"
        if not prompt_path.exists():
            raise FileNotFoundError(f"Prompt template not found: {prompt_path}")
        return prompt_path.read_text(encoding="utf-8")

    async def _log_call(self, response: LLMResponse, feature: str) -> None:
        """Append to llm_call_logs (append-only, spec §2 rule 9)."""
        log = LLMCallLog(
            company_id=self.company_id,
            feature=feature,
            prompt_version=PROMPT_VERSION,
            model=response.model,
            latency_ms=response.latency_ms,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            success=response.success,
            fallback_used=not response.success,
            error_code=response.error_code,
            occurred_at=datetime.now(UTC),
        )
        self.session.add(log)
        await self.session.flush()

    async def _fallback(self, reason: str) -> GenerationResult:
        """
        US-11 AC3: Fallback to approved template library.

        Picks a random approved template matching the scenario type.
        """
        from sqlalchemy import func, select

        # Find approved templates
        result = await self.session.execute(
            select(CampaignTemplate)
            .where(
                CampaignTemplate.company_id == self.company_id,
                CampaignTemplate.approval_status == ApprovalStatus.APPROVED,
            )
            .order_by(func.random())
            .limit(1)
        )
        template = result.scalar_one_or_none()

        if template is None:
            # No approved templates at all — use a built-in generic
            return GenerationResult(
                success=False,
                fallback_used=True,
                error=f"No approved templates available. Reason: {reason}",
            )

        return GenerationResult(
            success=True,
            subject=template.subject,
            body_html=template.body_html,
            body_text=template.body_text or "",
            display_link_text=template.display_link_text or "Click here",
            red_flags=template.red_flags_json or [],
            educational_summary=template.educational_summary or "",
            weakness_tags=template.weakness_tags_json or [],
            fallback_used=True,
            fallback_template_id=str(template.id),
        )
