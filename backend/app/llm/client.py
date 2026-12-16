"""Local LLM client — OpenAI-compatible API wrapper (M7).

Spec §2 rule 5: Local AI only. No cloud LLM or external AI API, ever.
Endpoint: http://202.163.113.50:1230/v1 (LAN, OpenAI-compatible).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings


@dataclass
class LLMResponse:
    """Result of an LLM call."""

    content: str
    model: str
    latency_ms: int
    input_tokens: int | None
    output_tokens: int | None
    success: bool
    error_code: str | None = None


class LLMClient:
    """Async client for the local OpenAI-compatible LLM endpoint."""

    def __init__(
        self, base_url: str | None = None, api_key: str | None = None, model: str | None = None
    ):
        settings = get_settings()
        self.base_url = base_url or settings.llm_base_url
        self.api_key = api_key or settings.llm_api_key
        self.model = model or settings.llm_model
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=60.0,
            )
        return self._client

    async def chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        response_format: dict | None = None,
    ) -> LLMResponse:
        """
        Call the local LLM chat completion endpoint.

        Returns LLMResponse with content + telemetry.
        On failure: success=False, error_code set, content="".
        """
        client = await self._get_client()

        payload: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format

        start = time.monotonic()
        try:
            resp = await client.post("/chat/completions", json=payload)
            latency_ms = int((time.monotonic() - start) * 1000)

            if resp.status_code != 200:
                return LLMResponse(
                    content="",
                    model=self.model,
                    latency_ms=latency_ms,
                    input_tokens=None,
                    output_tokens=None,
                    success=False,
                    error_code=f"http_{resp.status_code}",
                )

            data = resp.json()
            msg = data["choices"][0]["message"]
            content = msg.get("content") or msg.get("reasoning_content") or ""
            usage = data.get("usage", {})

            return LLMResponse(
                content=content,
                model=data.get("model", self.model),
                latency_ms=latency_ms,
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
                success=True,
            )

        except httpx.TimeoutException:
            latency_ms = int((time.monotonic() - start) * 1000)
            return LLMResponse(
                content="",
                model=self.model,
                latency_ms=latency_ms,
                input_tokens=None,
                output_tokens=None,
                success=False,
                error_code="timeout",
            )
        except (httpx.ConnectError, httpx.NetworkError) as e:
            latency_ms = int((time.monotonic() - start) * 1000)
            return LLMResponse(
                content="",
                model=self.model,
                latency_ms=latency_ms,
                input_tokens=None,
                output_tokens=None,
                success=False,
                error_code=f"connection_error:{type(e).__name__}",
            )
        except (KeyError, IndexError, ValueError) as e:
            latency_ms = int((time.monotonic() - start) * 1000)
            return LLMResponse(
                content="",
                model=self.model,
                latency_ms=latency_ms,
                input_tokens=None,
                output_tokens=None,
                success=False,
                error_code=f"parse_error:{type(e).__name__}",
            )

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
