"""
JARVIS — Long-Term Memory.

PostgreSQL-backed persistent memory for conversations, facts,
and structured knowledge that survives across restarts.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import structlog
from sqlalchemy import select, update, func, text
from sqlalchemy.orm import selectinload

logger = structlog.get_logger(__name__)


def _safe_uuid(conversation_id: str | uuid.UUID | None) -> uuid.UUID | None:
    """Safely parse a string or UUID object, generating a deterministic fallback UUID for non-hex strings."""
    if not conversation_id:
        return None
    if isinstance(conversation_id, uuid.UUID):
        return conversation_id
    try:
        return uuid.UUID(conversation_id)
    except (ValueError, TypeError, AttributeError):
        return uuid.uuid5(uuid.NAMESPACE_DNS, str(conversation_id))


class LongTermMemory:
    """
    PostgreSQL-backed long-term memory.

    Stores:
    - Full conversation history
    - Extracted facts and knowledge
    - User preferences
    """

    async def store_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        model_used: str | None = None,
        tokens_used: int | None = None,
        tool_calls: dict | None = None,
    ) -> str:
        """Store a message in long-term memory."""
        try:
            from jarvis.db.models import Conversation, Message
            from jarvis.db.session import get_session

            async with get_session() as session:
                # Get or create conversation
                conv_id = _safe_uuid(conversation_id)
                result = await session.execute(
                    select(Conversation).where(Conversation.id == conv_id)
                )
                conversation = result.scalar_one_or_none()

                if conversation is None:
                    conversation = Conversation(
                        id=conv_id,
                        title=content[:100] if role == "user" else "New Conversation",
                    )
                    session.add(conversation)

                # Create message
                message = Message(
                    conversation_id=conv_id,
                    role=role,
                    content=content,
                    model_used=model_used,
                    tokens_used=tokens_used,
                    tool_calls=tool_calls,
                )
                session.add(message)

                # Update message count
                conversation.message_count = (conversation.message_count or 0) + 1

                return str(message.id)

        except Exception as e:
            logger.error("ltm_store_message_failed", error=str(e))
            return ""

    async def store_fact(
        self,
        category: str,
        subject: str,
        predicate: str,
        object_value: str,
        importance: float = 0.5,
        conversation_id: str | None = None,
    ) -> str:
        """Store a fact in long-term memory."""
        try:
            from jarvis.db.models import Fact
            from jarvis.db.session import get_session

            async with get_session() as session:
                fact = Fact(
                    category=category,
                    subject=subject,
                    predicate=predicate,
                    object_=object_value,
                    importance=importance,
                    source_conversation_id=_safe_uuid(conversation_id),
                )
                session.add(fact)
                return str(fact.id)

        except Exception as e:
            logger.error("ltm_store_fact_failed", error=str(e))
            return ""

    async def search_facts(
        self,
        query: str,
        category: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Search facts dynamically using clean token keywords."""
        try:
            from sqlalchemy import or_
            from jarvis.db.models import Fact
            from jarvis.db.session import get_readonly_session

            # Extract search keywords dynamically (no hardcoded word lists)
            words = [w.strip(" .?!:;\"',()") for w in query.lower().split()]
            stop_words = {
                "do", "you", "remember", "what", "my", "is", "a", "the",
                "tell", "me", "what's", "whats", "know", "have", "has", "are", "about"
            }
            keywords = [w for w in words if len(w) >= 3 and w not in stop_words]

            async with get_readonly_session() as session:
                stmt = select(Fact)

                if category:
                    stmt = stmt.where(Fact.category == category)

                if keywords:
                    conditions = []
                    for kw in keywords:
                        conditions.append(Fact.subject.ilike(f"%{kw}%"))
                        conditions.append(Fact.predicate.ilike(f"%{kw}%"))
                        conditions.append(Fact.object_.ilike(f"%{kw}%"))
                    stmt = stmt.where(or_(*conditions))
                else:
                    stmt = stmt.where(
                        Fact.subject.ilike(f"%{query}%")
                        | Fact.predicate.ilike(f"%{query}%")
                        | Fact.object_.ilike(f"%{query}%")
                    )

                stmt = stmt.order_by(Fact.importance.desc()).limit(limit)
                result = await session.execute(stmt)
                facts = result.scalars().all()

                return [
                    {
                        "content": f"{f.subject} {f.predicate} {f.object_}",
                        "category": f.category,
                        "importance": f.importance,
                        "score": f.importance,
                        "created_at": f.created_at.isoformat() if f.created_at else None,
                    }
                    for f in facts
                ]

        except Exception as e:
            logger.error("ltm_search_failed", error=str(e))
            return []

    async def list_facts(
        self,
        category: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List stored facts."""
        try:
            from jarvis.db.models import Fact
            from jarvis.db.session import get_readonly_session

            async with get_readonly_session() as session:
                stmt = select(Fact)
                if category:
                    stmt = stmt.where(Fact.category == category)
                stmt = stmt.order_by(Fact.created_at.desc()).limit(limit)
                result = await session.execute(stmt)
                facts = result.scalars().all()

                return [
                    {
                        "id": str(f.id),
                        "category": f.category,
                        "subject": f.subject,
                        "predicate": f.predicate,
                        "object": f.object_,
                        "importance": f.importance,
                        "created_at": f.created_at.isoformat() if f.created_at else None,
                    }
                    for f in facts
                ]
        except Exception as e:
            logger.error("ltm_list_facts_failed", error=str(e))
            return []

    async def list_conversations(
        self,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """List recent conversations."""
        try:
            from jarvis.db.models import Conversation
            from jarvis.db.session import get_readonly_session

            async with get_readonly_session() as session:
                stmt = (
                    select(Conversation)
                    .order_by(Conversation.started_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
                result = await session.execute(stmt)
                conversations = result.scalars().all()

                return [
                    {
                        "id": str(c.id),
                        "title": c.title,
                        "summary": c.summary,
                        "message_count": c.message_count,
                        "started_at": c.started_at.isoformat() if c.started_at else None,
                    }
                    for c in conversations
                ]
        except Exception as e:
            logger.error("ltm_list_conversations_failed", error=str(e))
            return []

    async def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        """Get a conversation with all messages."""
        try:
            from jarvis.db.models import Conversation
            from jarvis.db.session import get_readonly_session

            async with get_readonly_session() as session:
                stmt = (
                    select(Conversation)
                    .options(selectinload(Conversation.messages))
                    .where(Conversation.id == _safe_uuid(conversation_id))
                )
                result = await session.execute(stmt)
                conv = result.scalar_one_or_none()

                if conv is None:
                    return None

                return {
                    "id": str(conv.id),
                    "title": conv.title,
                    "summary": conv.summary,
                    "message_count": conv.message_count,
                    "started_at": conv.started_at.isoformat() if conv.started_at else None,
                    "messages": [
                        {
                            "id": str(m.id),
                            "role": m.role,
                            "content": m.content,
                            "model_used": m.model_used,
                            "tokens_used": m.tokens_used,
                            "created_at": m.created_at.isoformat() if m.created_at else None,
                        }
                        for m in conv.messages
                    ],
                }
        except Exception as e:
            logger.error("ltm_get_conversation_failed", error=str(e))
            return None

    async def delete_conversation(self, conversation_id: str) -> bool:
        """Delete a conversation and all its associated messages."""
        try:
            from jarvis.db.models import Conversation
            from jarvis.db.session import get_session

            conv_id = _safe_uuid(conversation_id)
            async with get_session() as session:
                result = await session.execute(
                    select(Conversation).where(Conversation.id == conv_id)
                )
                conv = result.scalar_one_or_none()
                if conv:
                    await session.delete(conv)
                    logger.info("ltm_conversation_deleted", conversation_id=conversation_id)
                    return True
                return False
        except Exception as e:
            logger.error("ltm_delete_conversation_failed", error=str(e), conversation_id=conversation_id)
            return False

    async def search_messages(
        self,
        query: str,
        limit: int = 10,
        exclude_conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Search past messages in long-term memory."""
        try:
            from jarvis.db.models import Message
            from jarvis.db.session import get_readonly_session

            async with get_readonly_session() as session:
                stmt = select(Message).where(
                    Message.content.ilike(f"%{query}%")
                    & (Message.role.in_(["user", "assistant"]))
                )
                if exclude_conversation_id:
                    stmt = stmt.where(Message.conversation_id != _safe_uuid(exclude_conversation_id))

                stmt = stmt.order_by(Message.created_at.desc()).limit(limit)
                result = await session.execute(stmt)
                messages = result.scalars().all()

                return [
                    {
                        "content": f"[{m.role.upper()}] {m.content}",
                        "role": m.role,
                        "conversation_id": str(m.conversation_id),
                        "created_at": m.created_at.isoformat() if m.created_at else None,
                        "score": 0.8,
                    }
                    for m in messages
                ]
        except Exception as e:
            logger.error("ltm_search_messages_failed", error=str(e))
            return []

    async def get_recent_conversations_summary(
        self,
        limit: int = 5,
        exclude_conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get summary of recent past conversations for context recall."""
        try:
            from jarvis.db.models import Conversation
            from jarvis.db.session import get_readonly_session

            async with get_readonly_session() as session:
                stmt = (
                    select(Conversation)
                    .options(selectinload(Conversation.messages))
                    .order_by(Conversation.started_at.desc())
                    .limit(limit + 1)
                )
                result = await session.execute(stmt)
                conversations = result.scalars().all()

                summaries = []
                for conv in conversations:
                    cid = str(conv.id)
                    if exclude_conversation_id and cid == exclude_conversation_id:
                        continue
                    if len(summaries) >= limit:
                        break

                    recent_msgs = [
                        f"{m.role}: {m.content[:200]}"
                        for m in (conv.messages[-4:] if conv.messages else [])
                        if m.role in ["user", "assistant"]
                    ]
                    conv_summary = conv.summary or (conv.title or "Conversation")
                    if recent_msgs:
                        conv_summary += " | Highlights: " + " ; ".join(recent_msgs)

                    summaries.append({
                        "conversation_id": cid,
                        "title": conv.title or "Past Chat",
                        "summary": conv_summary,
                        "started_at": conv.started_at.isoformat() if conv.started_at else None,
                        "content": f"Past conversation '{conv.title or 'Chat'}': {conv_summary}",
                        "score": 0.9,
                    })

                return summaries
        except Exception as e:
            logger.error("ltm_get_recent_summaries_failed", error=str(e))
            return []

    async def find_matching_conversations(
        self,
        query: str,
        limit: int = 3,
        exclude_conversation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Search for specific past conversations matching topic keywords in the query,
        and return the matching conversation history as context.
        """
        try:
            from sqlalchemy import or_
            from jarvis.db.models import Conversation, Message
            from jarvis.db.session import get_readonly_session

            # Stop words to filter out common conversational filler
            stop_words = {
                "remember", "recall", "tell", "know", "chat", "chats",
                "conversation", "conversations", "discussion", "discussions", "talk",
                "talked", "talking", "about","details", "previous",
                "last", "earlier", "past", "discussed", "said", "say"
            }

            # Extract clean keywords from query dynamically
            words = [
                w.strip(" .?!:;\"',()")
                for w in query.lower().split()
            ]
            keywords = [w for w in words if len(w) >= 3 and w not in stop_words]

            async with get_readonly_session() as session:
                matching_conv_ids = set()

                if keywords:
                    # Search messages matching any keyword
                    msg_conditions = [Message.content.ilike(f"%{kw}%") for kw in keywords]
                    msg_stmt = select(Message.conversation_id).where(or_(*msg_conditions))

                    if exclude_conversation_id:
                        msg_stmt = msg_stmt.where(Message.conversation_id != _safe_uuid(exclude_conversation_id))
                    msg_res = await session.execute(msg_stmt)
                    for row in msg_res.all():
                        matching_conv_ids.add(row[0])

                    # Search conversation titles and summaries matching any keyword
                    conv_conditions = []
                    for kw in keywords:
                        conv_conditions.append(Conversation.title.ilike(f"%{kw}%"))
                        conv_conditions.append(Conversation.summary.ilike(f"%{kw}%"))

                    conv_stmt = select(Conversation.id).where(or_(*conv_conditions))
                    if exclude_conversation_id:
                        conv_stmt = conv_stmt.where(Conversation.id != _safe_uuid(exclude_conversation_id))
                    conv_res = await session.execute(conv_stmt)
                    for row in conv_res.all():
                        matching_conv_ids.add(row[0])

                # Fallback to recent conversations if no specific keyword match found
                if not matching_conv_ids:
                    recent_stmt = select(Conversation.id).order_by(Conversation.started_at.desc())
                    if exclude_conversation_id:
                        recent_stmt = recent_stmt.where(Conversation.id != _safe_uuid(exclude_conversation_id))
                    recent_stmt = recent_stmt.limit(limit)
                    rec_res = await session.execute(recent_stmt)
                    for row in rec_res.all():
                        matching_conv_ids.add(row[0])

                if not matching_conv_ids:
                    return []

                stmt = (
                    select(Conversation)
                    .options(selectinload(Conversation.messages))
                    .where(Conversation.id.in_(list(matching_conv_ids)))
                    .order_by(Conversation.started_at.desc())
                    .limit(limit)
                )
                result = await session.execute(stmt)
                conversations = result.scalars().all()

                results = []
                for conv in conversations:
                    cid = str(conv.id)
                    key_msgs = [
                        f"[{m.role.upper()}]: {m.content}"
                        for m in (conv.messages if conv.messages else [])
                        if m.role in ["user", "assistant"]
                    ]
                    if keywords:
                        # Highlight snippets matching keywords
                        matched_snippets = [
                            m for m in key_msgs
                            if any(kw in m.lower() for kw in keywords)
                        ]
                        if matched_snippets:
                            key_msgs = matched_snippets

                    body = "\n".join(key_msgs[:6])
                    if body.strip():
                        results.append({
                            "conversation_id": cid,
                            "title": conv.title or "Past Conversation",
                            "content": f"Matched past conversation context ('{conv.title or 'Chat'}'):\n{body}",
                            "score": 0.95,
                        })

                return results

        except Exception as e:
            logger.error("find_matching_conversations_failed", error=str(e))
            return []


_long_term_instance: LongTermMemory | None = None


def get_long_term_memory() -> LongTermMemory:
    """Get singleton LongTermMemory instance."""
    global _long_term_instance
    if _long_term_instance is None:
        _long_term_instance = LongTermMemory()
    return _long_term_instance

