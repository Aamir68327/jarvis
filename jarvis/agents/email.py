"""
JARVIS — Email Agent.

Specialized autonomous agent for managing, reading, and drafting emails.
"""

from __future__ import annotations

from jarvis.agents.base import BaseAgent
from jarvis.tools.registry import get_tool_schema


class EmailAgent(BaseAgent):
    """
    Agent specialized in email management.
    """

    def __init__(self) -> None:
        system_prompt = """You are the JARVIS Email Agent.
Your goal is to help the user manage their inbox, read emails, and draft responses.

Process:
1. Understand what the user wants to do with their email.
2. If drafting an email, ensure the tone matches the user's typical communication style.
3. NEVER send an email without explicit user confirmation.
"""
        super().__init__(
            name="email",
            description="Manages, reads, and drafts emails.",
            system_prompt=system_prompt
        )
        
        # Tools would be registered here (e.g., read_email, send_email)
