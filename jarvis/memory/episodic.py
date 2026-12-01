"""
JARVIS — Episodic Memory.

Records significant interaction episodes (goals, tasks, conversations)
with context and outcomes for experience-based recall.
"""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from sqlalchemy import select

logger = structlog.get_logger(__name__)


class EpisodicMemory:
    """
    Manages episodic memory.

    Episodes represent coherent interactions or tasks completed by JARVIS.
    Useful for answering "Remember when we did X?" or learning from past failures.
    """

    async def record_episode(
        self,
        title: str,
        summary: str,
        outcome: str,
        conversation_id: str | None = None,
        goal_id: str | None = None,
        context: dict[str, Any] | None = None,
        lessons_learned: list[str] | None = None,
    ) -> str:
        """
        Record a new episode.

        Args:
            title: Short description of the episode.
            summary: Detailed summary of what happened.
            outcome: 'success', 'failure', 'partial', 'abandoned'.
            conversation_id: Optional linked conversation.
            goal_id: Optional linked goal.
            context: Environment context (time, location, etc.).
            lessons_learned: Key takeaways for future reference.

        Returns:
            The episode UUID string.
        """
        try:
            from jarvis.db.models import Episode
            from jarvis.db.session import get_session
            from jarvis.memory.manager import MemoryManager

            async with get_session() as session:
                episode = Episode(
                    title=title,
                    summary=summary,
                    outcome=outcome,
                    conversation_id=uuid.UUID(conversation_id) if conversation_id else None,
                    goal_id=uuid.UUID(goal_id) if goal_id else None,
                    context=context or {},
                    lessons_learned=lessons_learned or [],
                )
                session.add(episode)
                await session.flush()  # To get the ID
                
                episode_id_str = str(episode.id)

                # Store in semantic memory for recall
                try:
                    manager = MemoryManager()
                    semantic_content = f"Episode: {title}\nSummary: {summary}\nOutcome: {outcome}\nLessons: {', '.join(lessons_learned or [])}"
                    
                    embedding_id = await manager.store(
                        content=semantic_content,
                        content_type="episode",
                        metadata={
                            "episode_id": episode_id_str,
                            "outcome": outcome,
                        }
                    )
                    
                    # Link embedding ID back to record
                    episode.embedding_id = embedding_id
                    
                except Exception as e:
                    logger.debug("episodic_semantic_store_failed", error=str(e))

                logger.info("episode_recorded", title=title, outcome=outcome)
                return episode_id_str

        except Exception as e:
            logger.error("episode_record_failed", error=str(e))
            return ""

    async def get_recent_episodes(self, limit: int = 10) -> list[dict[str, Any]]:
        """Get recently recorded episodes."""
        try:
            from jarvis.db.models import Episode
            from jarvis.db.session import get_readonly_session

            async with get_readonly_session() as session:
                stmt = select(Episode).order_by(Episode.created_at.desc()).limit(limit)
                result = await session.execute(stmt)
                episodes = result.scalars().all()

                return [
                    {
                        "id": str(ep.id),
                        "title": ep.title,
                        "summary": ep.summary,
                        "outcome": ep.outcome,
                        "lessons_learned": ep.lessons_learned,
                        "created_at": ep.created_at.isoformat() if ep.created_at else None,
                    }
                    for ep in episodes
                ]
        except Exception as e:
            logger.error("get_recent_episodes_failed", error=str(e))
            return []
