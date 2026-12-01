"""
JARVIS — Unified LLM Provider.

Provides a single interface for multiple LLM backends (OpenAI, Ollama).
Handles automatic fallback, streaming, token counting, and cost tracking.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator

import structlog

from jarvis.config.settings import LLMProvider as LLMProviderEnum, get_settings

logger = structlog.get_logger(__name__)


@dataclass
class LLMResponse:
    """Response from an LLM call."""

    content: str
    model: str
    provider: str
    tokens_input: int = 0
    tokens_output: int = 0
    latency_ms: float = 0
    finish_reason: str = "stop"
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    @property
    def total_tokens(self) -> int:
        return self.tokens_input + self.tokens_output


# Global module-level cached SentenceTransformer model and LLMProvider instance
_ST_MODEL = None
_llm_provider_instance: LLMProvider | None = None


class LLMProvider:
    """
    Unified LLM interface for Ollama.

    Tracks token usage and latency for local LLM requests.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._settings = settings.llm
        self._ollama_base_url = settings.llm.ollama_base_url
        self._initialized = False

        # Usage tracking
        self._total_tokens = 0
        self._total_calls = 0
        self._total_cost = 0.0

    async def initialize(self) -> None:
        """Initialize available LLM providers."""
        if self._initialized:
            return
        if self._settings.ollama_enabled:
            try:
                import httpx

                async with httpx.AsyncClient() as client:
                    resp = await client.get(f"{self._ollama_base_url}/api/version", timeout=5.0)
                    if resp.status_code == 200:
                        logger.info("llm_ollama_connected", version=resp.json().get("version"))
                    else:
                        logger.warning("llm_ollama_unhealthy", status=resp.status_code)
            except Exception as e:
                logger.warning("llm_ollama_unreachable", error=str(e))
        self._initialized = True

    def _get_provider_order(self, model: str | None) -> list[str]:
        """Get the list of providers to try in order."""
        return ["ollama"]

    async def generate(
        self,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        """
        Generate a response from the LLM via Ollama.

        Args:
            messages: Chat messages in standard format.
            model: Model override (otherwise uses default).
            temperature: Sampling temperature.
            max_tokens: Maximum output tokens.
            tools: Optional tool definitions for function calling.
            tool_choice: Tool choice strategy.
            json_mode: If True, request JSON output format.

        Returns:
            LLMResponse with generated content and metadata.
        """
        start_time = time.time()

        if self._settings.ollama_enabled:
            try:
                response = await self._generate_ollama(
                    messages=messages,
                    model=model or self._settings.ollama_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    tools=tools,
                )
                response.latency_ms = (time.time() - start_time) * 1000
                self._track_usage(response)
                return response
            except Exception as e:
                logger.error("llm_ollama_generate_failed", error=str(e))

        raise RuntimeError("Ollama LLM provider is not available or disabled")

    async def generate_stream(
        self,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> AsyncGenerator[str, None]:
        """
        Stream a response from the LLM via Ollama.

        Yields text chunks as they are generated.
        """
        if self._settings.ollama_enabled:
            try:
                async for chunk in self._stream_ollama(
                    messages=messages,
                    model=model or self._settings.ollama_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                ):
                    yield chunk
                return
            except Exception as e:
                logger.warning("llm_ollama_stream_failed", error=str(e))

    async def generate_mini(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.3,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> LLMResponse:
        """
        Generate using the configured Ollama model for fast/mini tasks.
        """
        return await self.generate(
            messages=messages,
            model=self._settings.ollama_model,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
        )

    async def embed(
        self,
        texts: list[str],
        model: str | None = None,
    ) -> list[list[float]]:
        """
        Generate embeddings for texts using local sentence-transformers.
        """
        return await self._embed_local(texts)

    # ─── Provider Implementations ────────────────────────────


    async def _generate_ollama(
        self,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float,
        max_tokens: int,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        """Generate using Ollama API."""
        import httpx
        import uuid
        import json

        # Parse stringified arguments in tool_calls back to dicts for Ollama compatibility
        ollama_messages = []
        for msg in messages:
            new_msg = dict(msg)
            if "tool_calls" in new_msg and new_msg["tool_calls"]:
                new_tool_calls = []
                for tc in new_msg["tool_calls"]:
                    new_tc = dict(tc)
                    if "function" in new_tc:
                        new_func = dict(new_tc["function"])
                        if "arguments" in new_func and isinstance(new_func["arguments"], str):
                            try:
                                new_func["arguments"] = json.loads(new_func["arguments"])
                            except Exception:
                                pass
                        new_tc["function"] = new_func
                    new_tool_calls.append(new_tc)
                new_msg["tool_calls"] = new_tool_calls
            ollama_messages.append(new_msg)

        payload: dict[str, Any] = {
            "model": model,
            "messages": ollama_messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        if tools:
            payload["tools"] = tools

        async with httpx.AsyncClient(timeout=300.0) as client:
            response = await client.post(
                f"{self._ollama_base_url}/api/chat",
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        message = data.get("message", {})
        content = message.get("content", "")

        tool_calls_data = []
        if message.get("tool_calls"):
            for tc in message["tool_calls"]:
                tc_id = tc.get("id") or f"call_{uuid.uuid4().hex[:8]}"
                tool_calls_data.append({
                    "id": tc_id,
                    "type": "function",
                    "function": {
                        "name": tc["function"]["name"],
                        "arguments": json.dumps(tc["function"]["arguments"]) if isinstance(tc["function"]["arguments"], dict) else tc["function"]["arguments"],
                    },
                })
        else:
            # Fallback: check if the model generated JSON tool calls in the content text
            tool_calls_data = extract_tool_calls_from_text(content)

        return LLMResponse(
            content=content,
            model=model,
            provider="ollama",
            tokens_input=data.get("prompt_eval_count", 0),
            tokens_output=data.get("eval_count", 0),
            tool_calls=tool_calls_data,
        )

    async def _stream_ollama(
        self,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> AsyncGenerator[str, None]:
        """Stream using Ollama API."""
        import httpx

        # Parse stringified arguments in tool_calls back to dicts for Ollama compatibility
        ollama_messages = []
        for msg in messages:
            new_msg = dict(msg)
            if "tool_calls" in new_msg and new_msg["tool_calls"]:
                new_tool_calls = []
                for tc in new_msg["tool_calls"]:
                    new_tc = dict(tc)
                    if "function" in new_tc:
                        new_func = dict(new_tc["function"])
                        if "arguments" in new_func and isinstance(new_func["arguments"], str):
                            try:
                                new_func["arguments"] = json.loads(new_func["arguments"])
                            except Exception:
                                pass
                        new_tc["function"] = new_func
                    new_tool_calls.append(new_tc)
                new_msg["tool_calls"] = new_tool_calls
            ollama_messages.append(new_msg)

        async with httpx.AsyncClient(timeout=300.0) as client:
            async with client.stream(
                "POST",
                f"{self._ollama_base_url}/api/chat",
                json={
                    "model": model,
                    "messages": ollama_messages,
                    "stream": True,
                    "options": {
                        "temperature": temperature,
                        "num_predict": max_tokens,
                    },
                },
            ) as response:
                import json

                async for line in response.aiter_lines():
                    if line:
                        data = json.loads(line)
                        content = data.get("message", {}).get("content", "")
                        if content:
                            yield content

    async def _embed_local(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings using local sentence-transformers model (cached)."""
        loop = asyncio.get_event_loop()

        def _run():
            global _ST_MODEL
            if _ST_MODEL is None:
                from sentence_transformers import SentenceTransformer
                _ST_MODEL = SentenceTransformer("all-MiniLM-L6-v2")

            embeddings = _ST_MODEL.encode(texts, normalize_embeddings=True)
            return embeddings.tolist()

        return await loop.run_in_executor(None, _run)

    # ─── Usage Tracking ──────────────────────────────────────

    def _track_usage(self, response: LLMResponse) -> None:
        """Track token usage."""
        self._total_tokens += response.total_tokens
        self._total_calls += 1

    @property
    def stats(self) -> dict[str, Any]:
        """Get LLM usage statistics."""
        return {
            "total_tokens": self._total_tokens,
            "total_calls": self._total_calls,
            "primary_provider": self._settings.primary_provider.value,
            "ollama_enabled": self._settings.ollama_enabled,
        }



def extract_tool_calls_from_text(content: str) -> list[dict[str, Any]]:
    """Fallback parser to extract JSON function calls printed as text in the LLM output."""
    import re
    import json
    import uuid

    tool_calls = []
    
    # 1. Try finding JSON blocks inside markdown code blocks first
    code_blocks = re.findall(r"```?:?json?\s*(\{.*?\})\s*```", content, re.DOTALL)
    for block in code_blocks:
        try:
            data = json.loads(block.strip())
            if isinstance(data, dict) and "name" in data:
                if data not in tool_calls:
                    tool_calls.append(data)
        except Exception:
            pass

    # 2. Try finding raw inline JSON objects using brace balancing
    matches = re.finditer(r"\{", content)
    for match in matches:
        text_segment = content[match.start():]
        brace_count = 0
        json_str = ""
        for char in text_segment:
            if char == '{':
                brace_count += 1
            elif char == '}':
                brace_count -= 1
            json_str += char
            if brace_count == 0 and json_str.strip():
                break
        if brace_count == 0 and json_str:
            try:
                data = json.loads(json_str)
                if isinstance(data, dict) and "name" in data:
                    if data not in tool_calls:
                        tool_calls.append(data)
            except Exception:
                pass
                
    # 3. Also support multiple individual JSON lines
    for line in content.splitlines():
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                data = json.loads(line)
                if isinstance(data, dict) and "name" in data:
                    if data not in tool_calls:
                        tool_calls.append(data)
            except Exception:
                pass

    # Format the extracted tool calls to match the standard OpenAI tool_call schema
    formatted_calls = []
    for tc in tool_calls:
        name = tc.get("name")
        params = tc.get("parameters") or tc.get("arguments") or {}
        
        # Ensure name is a valid string
        if not isinstance(name, str):
            continue
            
        formatted_calls.append({
            "id": f"call_{uuid.uuid4().hex[:8]}",
            "type": "function",
            "function": {
                "name": name,
                "arguments": json.dumps(params) if isinstance(params, dict) else str(params)
            }
        })
        
    return formatted_calls


def get_llm_provider() -> LLMProvider:
    """Get singleton LLMProvider instance."""
    global _llm_provider_instance
    if _llm_provider_instance is None:
        _llm_provider_instance = LLMProvider()
    return _llm_provider_instance

