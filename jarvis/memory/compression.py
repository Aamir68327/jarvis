"""
JARVIS — Memory Compression.

Handles LLM-based summarization of old or long conversations
to save space and token context while preserving key facts.
"""

from __future__ import annotations

import structlog

logger = structlog.get_logger(__name__)


class MemoryCompressor:
    """
    Compresses conversation history.
    """

    async def compress_conversation(self, conversation_id: str) -> bool:
        """
        Summarize a long conversation and extract its final facts.
        
        Args:
            conversation_id: ID of the conversation to compress.
            
        Returns:
            True if successful.
        """
        try:
            from jarvis.db.models import Conversation
            from jarvis.db.session import get_session
            from jarvis.memory.long_term import LongTermMemory
            from jarvis.intelligence.llm_provider import LLMProvider

            ltm = LongTermMemory()
            conv = await ltm.get_conversation(conversation_id)
            
            if not conv or not conv.get("messages"):
                return False
                
            messages = conv["messages"]
            
            # Format history for LLM
            history_text = ""
            for m in messages:
                role = "JARVIS" if m["role"] == "assistant" else "User"
                history_text += f"{role}: {m['content']}\n\n"

            # Generate summary
            llm = LLMProvider()
            prompt = (
                "Summarize the following conversation in 3-5 sentences. "
                "Focus on the main topics discussed, decisions made, and actions taken.\n\n"
                f"{history_text}"
            )
            
            response = await llm.generate_mini([{"role": "user", "content": prompt}])
            summary = response.content

            # Update database
            async with get_session() as session:
                import uuid
                from sqlalchemy import select
                
                stmt = select(Conversation).where(Conversation.id == uuid.UUID(conversation_id))
                result = await session.execute(stmt)
                db_conv = result.scalar_one_or_none()
                
                if db_conv:
                    db_conv.summary = summary
                    
            logger.info("conversation_compressed", id=conversation_id)
            return True

        except Exception as e:
            logger.error("compression_failed", error=str(e))
            return False
