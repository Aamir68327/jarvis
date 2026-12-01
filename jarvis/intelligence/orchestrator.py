"""
JARVIS — Task Orchestrator.

Routes tasks to the appropriate specialized agents based on
task type, handles agent lifecycles, and aggregates results.
"""

from __future__ import annotations

from typing import Any

import structlog

logger = structlog.get_logger(__name__)


class Orchestrator:
    """
    Manages specialized agents and routes tasks to them.
    """

    def __init__(self) -> None:
        self._agents: dict[str, Any] = {}
        
    async def initialize(self) -> None:
        """Initialize the orchestrator and discover agents."""
        logger.info("orchestrator_initialized")
        # In Phase 5, we will dynamically load agents from jarvis.agents

    async def execute_task(self, task: dict[str, Any]) -> dict[str, Any]:
        """
        Route a task to the correct agent and execute it.
        
        Args:
            task: Task dictionary from the Planner.
            
        Returns:
            Result of the task execution.
        """
        agent_type = task.get("agent", "reasoner")
        title = task.get("title", "Unknown Task")
        
        logger.info("routing_task", title=title, agent=agent_type)
        
        try:
            # Fallback to general reasoner if agent not found
            if agent_type not in self._agents:
                return await self._execute_with_reasoner(task)
                
            # Here we would route to the specific agent
            # agent = self._agents[agent_type]
            # return await agent.execute(task)
            
            return {"status": "success", "result": "Task executed"}
            
        except Exception as e:
            logger.error("task_execution_failed", title=title, error=str(e))
            return {"status": "error", "error": str(e)}

    async def _execute_with_reasoner(self, task: dict[str, Any]) -> dict[str, Any]:
        """Execute a task using the general reasoner."""
        from jarvis.intelligence.reasoner import process_message
        
        description = task.get("description", "")
        if not description:
            return {"status": "error", "error": "No description provided"}
            
        result = await process_message(f"Please execute this task: {description}")
        
        return {
            "status": "success",
            "result": result.get("response", ""),
            "tools_used": result.get("tools_used", [])
        }
