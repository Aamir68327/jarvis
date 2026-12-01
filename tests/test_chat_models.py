"""Tests for typed-chat model selection."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from jarvis.core.gateway import create_app


def _chat_endpoint():
    app = create_app()
    return next(route.endpoint for route in app.routes if getattr(route, "path", "") == "/api/v1/chat")


@pytest.mark.asyncio
async def test_typed_chat_uses_selected_ollama_model() -> None:
    endpoint = _chat_endpoint()
    settings = SimpleNamespace(
        llm=SimpleNamespace(qwen_model="qwen-test", ollama_model="ollama-test")
    )

    with (
        patch("jarvis.core.gateway.get_settings", return_value=settings),
        patch(
            "jarvis.intelligence.reasoner.process_message",
            new_callable=AsyncMock,
            return_value={"response": "done", "conversation_id": "abc", "tools_used": []},
        ) as process_message,
    ):
        result = await endpoint({"content": "Hello", "model": "ollama"})

    process_message.assert_awaited_once_with(
        content="Hello", conversation_id=None, model="ollama-test"
    )
    assert result["model"] == "ollama-test"


@pytest.mark.asyncio
async def test_typed_chat_rejects_unknown_model() -> None:
    result = await _chat_endpoint()({"content": "Hello", "model": "unknown"})

    assert result == {"error": "Model must be either 'qwen' or 'ollama'"}
