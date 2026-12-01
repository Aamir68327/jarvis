"""
JARVIS — Memory Manager.

Unified facade for all memory subsystems. Routes storage and recall
requests to the appropriate memory store based on content type.
"""

from __future__ import annotations

import asyncio
from typing import Any

import structlog

logger = structlog.get_logger(__name__)


class MemoryManager:
    """
    Central memory management facade.

    Coordinates across:
    - Short-term memory (Redis) — current conversation context
    - Long-term memory (PostgreSQL) — conversations, facts, profiles
    - Semantic memory (Qdrant) — vector similarity search
    - Episodic memory — experience-based recall
    """

    def __init__(self) -> None:
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize all memory subsystems."""
        self._initialized = True
        logger.info("memory_manager_initialized")

    async def store(
        self,
        content: str,
        content_type: str = "fact",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """
        Store content in the appropriate memory system.

        Args:
            content: The content to store.
            content_type: Type of content ('message', 'fact', 'episode', 'document').
            metadata: Additional metadata.

        Returns:
            ID of the stored memory.
        """
        metadata = metadata or {}
        memory_id = ""

        # Store in semantic memory for retrieval
        try:
            from jarvis.memory.semantic import SemanticMemory

            semantic = SemanticMemory()
            memory_id = await semantic.store(
                content=content,
                metadata={**metadata, "type": content_type},
            )
        except Exception as e:
            logger.debug("semantic_store_skipped", error=str(e))

        logger.debug("memory_stored", type=content_type, id=memory_id)
        return memory_id

    async def recall(
        self,
        query: str,
        limit: int = 5,
        filters: dict[str, Any] | None = None,
        current_conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Recall memories relevant to a query.

        Searches across memory stores (semantic vector search,
        long-term facts, past conversation messages, and conversation summaries)
        and merges results ranked by relevance. Optimized for fast local LLM evaluation.

        Args:
            query: Search query.
            limit: Maximum results.
            filters: Optional filters (type, date range, etc.).
            current_conversation_id: Optional ID of the active conversation to exclude.

        Returns:
            List of memory entries with content and metadata.
        """
        query_strip = query.strip()
        query_lower = query_strip.lower()

        # Fast bypass for quick app/system commands, tiny greetings, or simple conversational chat
        if len(query_strip) < 4 or any(
            query_lower.startswith(prefix) for prefix in [
                "open ", "launch ", "close ", "kill ", "press ", "type ", "click ", "visit ", "go to "
            ]
        ) or query_lower.strip("!?.,:;") in {
            "hi", "hello", "hey", "hola", "namaste", "sup", "yo", "good morning",
            "good afternoon", "good evening", "good night", "how are you", "how r u",
            "how's it going", "how is it going", "what's up", "whats up", "who are you",
            "what are you", "what can you do", "tell me a joke", "tell a joke", "thanks",
            "thank you", "thank u", "thx", "bye", "goodbye", "ok", "okay", "cool", "nice",
            "awesome", "great", "yes", "no", "sure", "who created you", "who made you"
        }:
            return []

        results = []

        # Check for explicit memory/past-chat query triggers
        past_chat_triggers = [
            "previous conversation", "previous chat", "last chat",
            "earlier conversation", "past chat", "we discussed", "we talked",
            "last time", "details from", "what did we", "our previous", "remember",
            "nickname", "nicknames", "our chat", "my secret", "secret", "recall"
        ]
        is_past_chat_query = any(tr in query_lower for tr in past_chat_triggers)

        # Search semantic memory if active
        try:
            from jarvis.memory.semantic import SemanticMemory

            semantic = SemanticMemory()
            semantic_results = await semantic.search(query=query, limit=3)
            results.extend(semantic_results)
        except Exception as e:
            logger.debug("semantic_search_skipped", error=str(e))

        # Search long-term memory
        try:
            from jarvis.memory.long_term import LongTermMemory

            ltm = LongTermMemory()
            fact_results = await ltm.search_facts(query=query, limit=3)
            results.extend(fact_results)

            if is_past_chat_query:
                matched_convs = await ltm.find_matching_conversations(
                    query=query,
                    limit=3,
                    exclude_conversation_id=current_conversation_id,
                )
                results.extend(matched_convs)

        except Exception as e:
            logger.debug("ltm_search_skipped", error=str(e))

        # Deduplicate, trim content length to avoid prompt bloat, and sort by score
        seen = set()
        unique_results = []
        for r in results:
            content = r.get("content", "").strip()
            if content and content not in seen:
                seen.add(content)
                if len(content) > 250:
                    content = content[:250] + "..."
                unique_results.append({**r, "content": content})

        unique_results.sort(key=lambda x: x.get("score", 0), reverse=True)
        return unique_results[:limit]

    async def get_context(
        self,
        conversation_id: str,
        query: str | None = None,
        max_messages: int = 20,
    ) -> list[dict[str, Any]]:
        """
        Build full context for a conversation.

        Combines short-term history with semantically relevant
        long-term memories.

        Args:
            conversation_id: Current conversation ID.
            query: Optional query for semantic memory search.
            max_messages: Maximum conversation messages.

        Returns:
            List of context messages.
        """
        context = []

        # Get conversation history
        try:
            from jarvis.memory.short_term import ShortTermMemory

            stm = ShortTermMemory()
            history = await stm.get_history(conversation_id, limit=max_messages)
            context.extend(history)
        except Exception:
            pass

        # Add relevant memories
        if query:
            memories = await self.recall(query=query, limit=5, current_conversation_id=conversation_id)
            if memories:
                memory_text = "Relevant context from memory:\n"
                for mem in memories:
                    memory_text += f"- {mem.get('content', '')}\n"
        return context


_memory_manager_instance: MemoryManager | None = None


def get_memory_manager() -> MemoryManager:
    """Get singleton MemoryManager instance."""
    global _memory_manager_instance
    if _memory_manager_instance is None:
        _memory_manager_instance = MemoryManager()
    return _memory_manager_instance

