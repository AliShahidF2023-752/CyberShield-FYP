"""Unit tests for the Ollama native provider (N6 — Part 6.6).

Spec 6.6: "Local provider support: OpenAI-compatible endpoint AND Ollama
native (/api/chat with a JSON schema in `format`, /api/embed); provider
chosen in settings; connection test; model name configurable; never
blocks the app when down."
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.llm.ollama import OllamaClient


def _mock_client(handler) -> httpx.AsyncClient:
    # Include base_url so relative paths like /api/chat resolve correctly
    return httpx.AsyncClient(
        base_url="http://fake:11434",
        transport=httpx.MockTransport(handler),
    )


@pytest.mark.unit
class TestOllamaClient:
    """Ollama native API client (/api/chat, /api/embed, /api/tags)."""

    @pytest.mark.asyncio
    async def test_chat_completion_success(self):
        """POST /api/chat returns content."""

        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/api/chat"
            body = json.loads(request.content)
            assert body["model"] == "llama3"
            assert "messages" in body
            return httpx.Response(
                200,
                json={
                    "model": "llama3",
                    "message": {"role": "assistant", "content": "Hello!"},
                    "done": True,
                },
            )

        client = OllamaClient(base_url="http://fake:11434", model="llama3")
        client._client = _mock_client(handler)
        result = await client.chat([{"role": "user", "content": "hi"}])
        assert result.success
        assert result.content == "Hello!"
        await client.close()

    @pytest.mark.asyncio
    async def test_chat_with_json_format(self):
        """JSON schema in `format` forces structured output."""

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            assert "format" in body  # Ollama native: format = JSON schema
            return httpx.Response(
                200,
                json={
                    "model": "llama3",
                    "message": {"role": "assistant", "content": '{"verdict": "safe"}'},
                    "done": True,
                },
            )

        client = OllamaClient(base_url="http://fake:11434", model="llama3")
        client._client = _mock_client(handler)
        schema = {"type": "object", "properties": {"verdict": {"type": "string"}}}
        result = await client.chat(
            [{"role": "user", "content": "analyse"}], format=schema
        )
        assert result.success
        await client.close()

    @pytest.mark.asyncio
    async def test_chat_connection_error_does_not_raise(self):
        """When Ollama is down, return success=False (never blocks the app)."""

        def handler(_request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection refused")

        client = OllamaClient(base_url="http://fake:11434", model="llama3")
        client._client = _mock_client(handler)
        result = await client.chat([{"role": "user", "content": "hi"}])
        assert not result.success
        assert "connection" in (result.error_code or "").lower() or result.error_code
        await client.close()

    @pytest.mark.asyncio
    async def test_connection_test(self):
        """Connection test hits /api/tags and reports ok."""

        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"models": [{"name": "llama3"}]})

        client = OllamaClient(base_url="http://fake:11434", model="llama3")
        client._client = _mock_client(handler)
        ok = await client.connection_test()
        assert ok is True
        await client.close()

    @pytest.mark.asyncio
    async def test_embed_success(self):
        """/api/embed returns embeddings."""

        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/api/embed"
            return httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3]]})

        client = OllamaClient(base_url="http://fake:11434", model="nomic-embed-text")
        client._client = _mock_client(handler)
        vectors = await client.embed(["hello"])
        assert vectors == [[0.1, 0.2, 0.3]]
        await client.close()

    @pytest.mark.unit
    def test_provider_config_default(self):
        """Default provider should be openai_compatible (existing behaviour)."""
        from app.core.config import Settings

        s = Settings()
        assert s.llm_provider == "openai_compatible"

    @pytest.mark.unit
    def test_ollama_settings_present(self):
        """Ollama settings should exist (base URL, model configurable)."""
        from app.core.config import Settings

        s = Settings()
        assert hasattr(s, "ollama_base_url")
        assert hasattr(s, "ollama_model")
        assert s.ollama_base_url  # has a default
