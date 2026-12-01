"""
JARVIS — Monitor Agent.

Specialized autonomous agent for passively monitoring system events,
files, or web pages for changes and alerting the user.
"""

from __future__ import annotations

from jarvis.agents.base import BaseAgent
from jarvis.tools.registry import get_tool_schema


class MonitorAgent(BaseAgent):
    """
    Agent specialized in background monitoring.
    """

    def __init__(self) -> None:
        system_prompt = """You are the JARVIS Monitor Agent.
Your goal is to watch specific resources (files, websites, system metrics)
for changes or threshold breaches and alert the user.

Process:
1. Identify the resource to monitor.
2. Determine the condition that triggers an alert.
3. Check the resource at appropriate intervals.
4. If the condition is met, format a clear alert message.
"""
        super().__init__(
            name="monitor",
            description="Monitors resources and sends alerts.",
            system_prompt=system_prompt
        )
