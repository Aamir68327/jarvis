"""
JARVIS — Personality Engine.

Manages JARVIS's tone, communication style, and contextual responses.
"""

from __future__ import annotations

import structlog

logger = structlog.get_logger(__name__)


class PersonalityEngine:
    """Manages dynamic personality adjustments based on context."""

    def __init__(self) -> None:
        self.current_mode = "professional"  # professional, casual, focused, alert
        self._modes = {
            "professional": "composed, professional, and mildly witty",
            "casual": "relaxed, friendly, and conversational",
            "focused": "extremely concise, direct, data-driven",
            "alert": "urgent, clear, prioritizing critical information"
        }

    def get_system_prompt_modifier(self) -> str:
        """Get the personality modifier for the system prompt."""
        mode_desc = self._modes.get(self.current_mode, self._modes["professional"])
        return f"\n[Personality Mode: {self.current_mode.upper()} - Be {mode_desc}]\n"

    def set_mode(self, mode: str) -> bool:
        """Change the active personality mode."""
        if mode in self._modes:
            self.current_mode = mode
            logger.info("personality_mode_changed", mode=mode)
            return True
        return False
