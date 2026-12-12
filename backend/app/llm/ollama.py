"""Ollama native provider client (N6 — Part 6.6).

Spec 6.6: "Ollama native (/api/chat with a JSON schema in `format`,
/api/embed); provider chosen in settings; connection test; model name
configurable; never blocks the app when down."

This is a SEPARATE client from the OpenAI-compatible LLMClient
(app/llm/client.py). The provider is chosen in settings
(LLM_PROVIDER = "openai_compatible" | "ollama").
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class OllamaResponse:
    """Result of an Ollama call."""

    content: str
    model: str
    latency_ms: int
    success: bool
    error_code: str | None = None


class OllamaClient:
    """Async client for the Ollama native API (/api/chat, /api/embed)."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = base_url or settings.ollama_base_url
        self.model = model or settings.ollama_model
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=120.0,
            )
        return self._client

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        format: dict | None = None,
        options: dict | None = None,
    ) -> OllamaResponse:
        """
        Call Ollama /api/chat.

        `format` accepts a JSON schema dict to force structured output
        (Ollama native: the schema goes in the `format` field).

        On failure: success=False, error_code set, content="".
        Never raises — the app must not block when Ollama is down.
        """
        client = await self._get_client()
        payload: dict = {
            "model": model or self.model,
            "messages": messages,
            "stream": False,
        }
        if format is not None:
            payload["format"] = format
        if options is not None:
            payload["options"] = options

        start = time.monotonic()
        try:
            resp = await client.post("/api/chat", json=payload)
            latency_ms = int((time.monotonic() - start) * 1000)

            if resp.status_code != 200:
                return OllamaResponse(
                    content="",
                    model=self.model,
                    latency_ms=latency_ms,
                    success=False,
                    error_code=f"http_{resp.status_code}",
                )

            data = resp.json()
            content = data.get("message", {}).get("content", "")
            return OllamaResponse(
                content=content,
                model=data.get("model", self.model),
                latency_ms=latency_ms,
                success=True,
            )

        except httpx.TimeoutException:
            latency_ms = int((time.monotonic() - start) * 1000)
            return OllamaResponse(
                content="",
                model=self.model,
                latency_ms=latency_ms,
                success=False,
                error_code="timeout",
            )
        except (httpx.ConnectError, httpx.NetworkError) as e:
            latency_ms = int((time.monotonic() - start) * 1000)
            return OllamaResponse(
                content="",
                model=self.model,
                latency_ms=latency_ms,
                success=False,
                error_code=f"connection_error:{type(e).__name__}",
            )
        except (KeyError, IndexError, ValueError) as e:
            latency_ms = int((time.monotonic() - start) * 1000)
            return OllamaResponse(
                content="",
                model=self.model,
                latency_ms=latency_ms,
                success=False,
                error_code=f"parse_error:{type(e).__name__}",
            )

    async def embed(
        self,
        texts: list[str],
        *,
        model: str | None = None,
    ) -> list[list[float]]:
        """
        Call Ollama /api/embed. Returns list of embedding vectors.

        On failure returns empty list (never raises).
        """
        from app.core.config import get_settings

        settings = get_settings()
        client = await self._get_client()
        payload = {
            "model": model or settings.ollama_embed_model,
            "input": texts,
        }
        try:
            resp = await client.post("/api/embed", json=payload)
            if resp.status_code != 200:
                logger.warning("Ollama embed failed: http_%s", resp.status_code)
                return []
            data = resp.json()
            embeddings: list[list[float]] = data.get("embeddings", [])
            return embeddings
        except Exception as e:
            logger.warning("Ollama embed error: %s", e)
            return []

    async def connection_test(self) -> bool:
        """
        Test connectivity by hitting /api/tags.

        Returns True if Ollama is reachable, False otherwise.
        Never raises.
        """
        client = await self._get_client()
        try:
            resp = await client.get("/api/tags", timeout=5.0)
            return resp.status_code == 200
        except Exception:
            return False

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None


def get_llm_provider_client() -> OllamaClient | None:
    """
    Return the configured LLM provider client.

    Returns OllamaClient if LLM_PROVIDER == "ollama", else None
    (caller falls back to the OpenAI-compatible LLMClient).
    """
    settings = get_settings()
    if settings.llm_provider == "ollama":
        return OllamaClient()
    return None
