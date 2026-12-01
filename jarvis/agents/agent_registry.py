"""
JARVIS — Agent Registry.

Manages the lifecycle, initialization, and lookup of specialized autonomous agents.
"""

from __future__ import annotations

from typing import Any

import structlog

from jarvis.agents.base import BaseAgent
from jarvis.agents.automation import AutomationAgent
from jarvis.agents.coding import CodingAgent
from jarvis.agents.email import EmailAgent
from jarvis.agents.monitor import MonitorAgent
from jarvis.agents.planning import PlanningAgent
from jarvis.agents.research import ResearchAgent

logger = structlog.get_logger(__name__)


class AgentRegistry:
    """Registry for managing JARVIS autonomous agents."""

    def __init__(self) -> None:
        self._agents: dict[str, BaseAgent] = {}

    async def initialize(self) -> None:
        """Initialize all specialized agents."""
        logger.info("agent_registry_initializing")
        
        # Instantiate agents
        agents_list: list[BaseAgent] = [
            AutomationAgent(),
            CodingAgent(),
            EmailAgent(),
            MonitorAgent(),
            PlanningAgent(),
            ResearchAgent(),
        ]
        
        for agent in agents_list:
            self._agents[agent.name] = agent
            logger.debug("agent_registered", name=agent.name, description=agent.description)
            
        logger.info("agent_registry_initialized", count=len(self._agents))

    def list_agents(self) -> list[dict[str, Any]]:
        """List all registered agents and their metadata."""
        return [
            {
                "name": agent.name,
                "description": agent.description,
            }
            for agent in self._agents.values()
        ]

    def get_agent(self, name: str) -> BaseAgent | None:
        """Retrieve an agent by name."""
        return self._agents.get(name)

    async def shutdown(self) -> None:
        """Shutdown all agents and clean up resources."""
        logger.info("agent_registry_shutdown")
        self._agents.clear()


# Global Agent Registry Singleton
agent_registry = AgentRegistry()
