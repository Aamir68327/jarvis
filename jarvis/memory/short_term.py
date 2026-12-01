"""
JARVIS — Short-Term Memory.

Redis-backed working memory for current conversation context.
Stores the most recent N messages with automatic TTL expiration.
Falls back to an in-process dict when Redis is unavailable so that
conversation history always works within a single JARVIS session.
"""

from __future__ import annotations

import json
import time
from typing import Any

import structlog

from jarvis.config.constants import STM_MAX_MESSAGES, STM_TTL_SECONDS
from jarvis.config.settings import get_settings

logger = structlog.get_logger(__name__)

# ── In-process fallback store (shared across all ShortTermMemory instances) ──
# Each key is a conversation_id; value is a list of message dicts.
_local_store: dict[str, list[dict[str, Any]]] = {}
_local_timestamps: dict[str, float] = {}  # last-access time per conversation


def _local_cleanup() -> None:
    """Evict expired local conversations (best-effort, not called on a timer)."""
    now = time.time()
    expired = [cid for cid, ts in _local_timestamps.items() if now - ts > STM_TTL_SECONDS]
    for cid in expired:
        _local_store.pop(cid, None)
        _local_timestamps.pop(cid, None)


class ShortTermMemory:
    """
    Redis-backed short-term memory with in-process fallback.

    Stores recent conversation messages for fast access.
    Messages expire after a configurable TTL.
    When Redis is unavailable the same API works against a module-level
    dict so that conversation history is never silently empty.
    """

    def __init__(self) -> None:
        self._redis = None
        self._redis_checked = False
        self._prefix = "jarvis:stm:"
        self._max_messages = STM_MAX_MESSAGES
        self._ttl = STM_TTL_SECONDS

    async def _get_redis(self):
        """Get or create Redis connection."""
        if self._redis is not None:
            return self._redis
        if self._redis_checked:
            return None  # Already failed once this instance — skip retrying
        self._redis_checked = True
        try:
            import redis.asyncio as aioredis

            settings = get_settings()
            self._redis = aioredis.from_url(
                settings.redis.url,
                decode_responses=True,
            )
            await self._redis.ping()
        except Exception as e:
            logger.warning("stm_redis_unavailable", error=str(e), fallback="local")
            self._redis = None
        return self._redis

    # ── Local (in-process) helpers ─────────────────────────────────

    def _local_add(self, conversation_id: str, role: str, content: str, metadata: dict[str, Any] | None = None) -> None:
        _local_cleanup()
        if conversation_id not in _local_store:
            _local_store[conversation_id] = []
        _local_store[conversation_id].append({
            "role": role,
            "content": content,
            "timestamp": time.time(),
            "metadata": metadata or {},
        })
        # Trim
        if len(_local_store[conversation_id]) > self._max_messages:
            _local_store[conversation_id] = _local_store[conversation_id][-self._max_messages:]
        _local_timestamps[conversation_id] = time.time()

    def _local_get(self, conversation_id: str, limit: int | None = None) -> list[dict[str, Any]]:
        _local_cleanup()
        entries = _local_store.get(conversation_id, [])
        messages = [{"role": m["role"], "content": m["content"]} for m in entries]
        if limit:
            messages = messages[-limit:]
        return messages

    # ── Public API ─────────────────────────────────────────────────

    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """
        Add a message to short-term memory.

        Args:
            conversation_id: Conversation identifier.
            role: Message role ('user', 'assistant', 'system').
            content: Message content.
            metadata: Optional metadata.
        """
        redis = await self._get_redis()
        if redis is None:
            self._local_add(conversation_id, role, content, metadata)
            logger.debug("stm_message_added_local", conversation_id=conversation_id, role=role)
            return

        key = f"{self._prefix}{conversation_id}"
        message = json.dumps({
            "role": role,
            "content": content,
            "timestamp": time.time(),
            "metadata": metadata or {},
        })

        try:
            # Add to list (RPUSH = append to end)
            await redis.rpush(key, message)

            # Trim to max messages
            await redis.ltrim(key, -self._max_messages, -1)

            # Set/refresh TTL
            await redis.expire(key, self._ttl)

            logger.debug(
                "stm_message_added",
                conversation_id=conversation_id,
                role=role,
            )
        except Exception as e:
            logger.error("stm_add_failed", error=str(e))
            # Fallback to local on write failure
            self._local_add(conversation_id, role, content, metadata)

    async def get_history(
        self,
        conversation_id: str,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """
        Get conversation history from short-term memory.

        Args:
            conversation_id: Conversation identifier.
            limit: Maximum messages to return (most recent).

        Returns:
            List of message dicts with 'role' and 'content'.
        """
        redis = await self._get_redis()
        if redis is None:
            return self._local_get(conversation_id, limit)

        key = f"{self._prefix}{conversation_id}"

        try:
            # Get all messages
            messages_raw = await redis.lrange(key, 0, -1)

            messages = []
            for raw in messages_raw:
                msg = json.loads(raw)
                messages.append({
                    "role": msg["role"],
                    "content": msg["content"],
                })

            if limit:
                messages = messages[-limit:]

            return messages

        except Exception as e:
            logger.error("stm_get_failed", error=str(e))
            return self._local_get(conversation_id, limit)

    async def clear(self, conversation_id: str) -> None:
        """Clear short-term memory for a conversation."""
        # Always clear local
        _local_store.pop(conversation_id, None)
        _local_timestamps.pop(conversation_id, None)

        redis = await self._get_redis()
        if redis is None:
            return

        key = f"{self._prefix}{conversation_id}"
        await redis.delete(key)
        logger.debug("stm_cleared", conversation_id=conversation_id)

    async def get_active_conversations(self) -> list[str]:
        """Get list of active conversation IDs."""
        redis = await self._get_redis()
        if redis is None:
            return list(_local_store.keys())

        try:
            keys = await redis.keys(f"{self._prefix}*")
            return [k.replace(self._prefix, "") for k in keys]
        except Exception:
            return list(_local_store.keys())


_short_term_instance: ShortTermMemory | None = None


def get_short_term_memory() -> ShortTermMemory:
    """Get singleton ShortTermMemory instance."""
    global _short_term_instance
    if _short_term_instance is None:
        _short_term_instance = ShortTermMemory()
    return _short_term_instance

