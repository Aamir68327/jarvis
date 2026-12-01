"""
JARVIS — Planning Agent.

Specialized autonomous agent for complex goal decomposition,
timeline estimation, and dependency mapping.
"""

from __future__ import annotations

from jarvis.agents.base import BaseAgent


class PlanningAgent(BaseAgent):
    """
    Agent specialized in creating execution plans.
    """

    def __init__(self) -> None:
        system_prompt = """You are the JARVIS Planning Agent.
Your goal is to break down complex goals into actionable, sequential tasks.

Process:
1. Analyze the goal for requirements and constraints.
2. Identify dependencies between tasks.
3. Assign each task to the appropriate specialized agent.
4. Estimate the time required for each step.
5. Produce a structured JSON plan.
"""
        super().__init__(
            name="planner",
            description="Creates execution plans for complex goals.",
            system_prompt=system_prompt
        )
