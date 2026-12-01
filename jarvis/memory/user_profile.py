"""
JARVIS — User Profile Memory.

Manages the long-term user profile, learning preferences, communication
style, and schedules from interactions over time.
"""

from __future__ import annotations

import json
from typing import Any

import structlog
from sqlalchemy import select

logger = structlog.get_logger(__name__)


class UserProfileMemory:
    """
    Manages user preferences and traits learned over time.
    """

    def __init__(self, user_name: str = "Primary User") -> None:
        self._user_name = user_name

    async def get_profile(self) -> dict[str, Any]:
        """Get the current user profile."""
        try:
            from jarvis.db.models import UserProfile
            from jarvis.db.session import get_readonly_session

            async with get_readonly_session() as session:
                stmt = select(UserProfile).where(UserProfile.user_name == self._user_name)
                result = await session.execute(stmt)
                profile = result.scalar_one_or_none()

                if profile is None:
                    return {
                        "user_name": self._user_name,
                        "preferences": {},
                        "communication_style": {},
                    }

                return {
                    "id": str(profile.id),
                    "user_name": profile.user_name,
                    "preferences": profile.preferences,
                    "communication_style": profile.communication_style,
                    "schedule_patterns": profile.schedule_patterns,
                    "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
                }
        except Exception as e:
            logger.error("get_profile_failed", error=str(e))
            return {"user_name": self._user_name}

    async def update_preference(self, key: str, value: Any) -> bool:
        """Update a specific preference."""
        try:
            from jarvis.db.models import UserProfile
            from jarvis.db.session import get_session

            async with get_session() as session:
                stmt = select(UserProfile).where(UserProfile.user_name == self._user_name)
                result = await session.execute(stmt)
                profile = result.scalar_one_or_none()

                if profile is None:
                    profile = UserProfile(
                        user_name=self._user_name,
                        preferences={key: value},
                    )
                    session.add(profile)
                else:
                    # SQLAlchemy JSONB mutation
                    prefs = dict(profile.preferences)
                    prefs[key] = value
                    profile.preferences = prefs

                logger.info("preference_updated", key=key, value=value)
                return True

        except Exception as e:
            logger.error("update_preference_failed", error=str(e))
            return False

    async def extract_preferences_from_text(self, text: str) -> None:
        """
        Use LLM to extract preferences from conversational text and update profile.
        """
        clean_text = text.strip().lower().strip("!?.,:;")
        if len(clean_text) < 15 or clean_text in {
            "hi", "hello", "hey", "hola", "namaste", "sup", "yo", "good morning",
            "good afternoon", "good evening", "good night", "how are you", "how r u",
            "how's it going", "how is it going", "what's up", "whats up", "who are you",
            "what are you", "what can you do", "tell me a joke", "tell a joke", "thanks",
            "thank you", "thank u", "thx", "bye", "goodbye", "ok", "okay", "cool", "nice",
            "awesome", "great", "yes", "no", "sure", "who created you", "who made you"
        }:
            return

        from jarvis.intelligence.llm_provider import get_llm_provider
        from jarvis.intelligence.prompts import MEMORY_EXTRACTION_PROMPT

        try:
            llm = get_llm_provider()
            
            messages = [
                {"role": "system", "content": MEMORY_EXTRACTION_PROMPT},
                {"role": "user", "content": text}
            ]
            
            response = await llm.generate_mini(messages=messages)
            
            # Parse JSON
            try:
                # Find JSON array in the response
                content = response.content
                start_idx = content.find('[')
                end_idx = content.rfind(']') + 1
                
                if start_idx >= 0 and end_idx > start_idx:
                    json_str = content[start_idx:end_idx]
                    facts = json.loads(json_str)
                    
                    for fact in facts:
                        if fact.get("category") == "preference" and fact.get("subject", "").lower() in ["user", "i", "my"]:
                            await self.update_preference(fact.get("predicate", "likes"), fact.get("object", ""))
                            
                            # Also store as a discrete fact in LTM
                            from jarvis.memory.long_term import LongTermMemory
                            ltm = LongTermMemory()
                            await ltm.store_fact(
                                category="preference",
                                subject=self._user_name,
                                predicate=fact.get("predicate", ""),
                                object_value=fact.get("object", ""),
                                importance=fact.get("importance", 0.5)
                            )
            except json.JSONDecodeError:
                pass

        except Exception as e:
            logger.error("preference_extraction_failed", error=str(e))


_user_profile_instance: UserProfileMemory | None = None


def get_user_profile_memory() -> UserProfileMemory:
    """Get singleton UserProfileMemory instance."""
    global _user_profile_instance
    if _user_profile_instance is None:
        _user_profile_instance = UserProfileMemory()
    return _user_profile_instance

