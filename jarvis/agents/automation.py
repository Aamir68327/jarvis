"""
JARVIS — Automation Agent.

Specialized autonomous agent for executing multi-step workflows
across various applications.
"""

from __future__ import annotations

from jarvis.agents.base import BaseAgent
from jarvis.tools.registry import get_tool_schema


class AutomationAgent(BaseAgent):
    """
    Agent specialized in automating workflows.
    """

    def __init__(self) -> None:
        system_prompt = """You are the JARVIS Automation Agent.
Your goal is to execute repetitive or multi-step workflows on behalf of the user.

Process:
1. Understand the full workflow.
2. Ensure you have the necessary tools to complete each step.
3. Execute the steps sequentially, verifying success at each stage.
4. Report back the final outcome.
"""
        super().__init__(
            name="automator",
            description="Executes multi-step workflows.",
            system_prompt=system_prompt
        )
        
        # Register tools
        for tool_name in ["open_app", "close_app", "type_text", "press_hotkey", "mouse_click"]:
            tool = get_tool_schema(tool_name)
            if tool:
                self.register_tool(tool)
