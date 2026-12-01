"""
JARVIS — Base Agent Framework.

Provides the foundational classes for creating specialized, 
goal-oriented autonomous agents.
"""

from __future__ import annotations

import uuid
from typing import Any, Callable, Awaitable

import structlog

from jarvis.intelligence.llm_provider import LLMResponse

logger = structlog.get_logger(__name__)


class BaseAgent:
    """
    Abstract base class for specialized agents.
    
    Agents are instantiated with a specific goal and context,
    and use their specialized prompts and tools to achieve it.
    """

    def __init__(self, name: str, description: str, system_prompt: str) -> None:
        self.id = str(uuid.uuid4())
        self.name = name
        self.description = description
        self.system_prompt = system_prompt
        self.tools: list[dict[str, Any]] = []
        
        # In a full LangChain/LangGraph implementation, this would
        # house the agent's internal memory and execution state.
        self.state: dict[str, Any] = {}

    def register_tool(self, tool_def: dict[str, Any]) -> None:
        """Register a tool schema that this agent can use."""
        self.tools.append(tool_def)

    async def execute(self, task: dict[str, Any], context: dict[str, Any] | None = None) -> dict[str, Any]:
        """
        Execute a task using the agent's specialized capabilities.
        
        Args:
            task: Task definition containing instructions.
            context: Optional shared state or memory context.
            
        Returns:
            Result of the execution.
        """
        from jarvis.intelligence.llm_provider import LLMProvider
        
        logger.info("agent_executing_task", agent=self.name, task_title=task.get("title"))
        
        try:
            llm = LLMProvider()
            await llm.initialize()
            
            # 1. Build context
            instruction = task.get("description", "")
            
            context_str = ""
            if context:
                context_str = "\n\nContext:\n"
                for k, v in context.items():
                    context_str += f"- {k}: {v}\n"
                    
            # 2. Build messages
            messages: list[dict[str, Any]] = [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": f"Task: {instruction}{context_str}"}
            ]
            
            # 3. Agent Execution Loop (simplified ReAct loop)
            max_iterations = 5
            
            for i in range(max_iterations):
                # Generate step
                response = await llm.generate(
                    messages=messages,
                    tools=self.tools if self.tools else None,
                    temperature=0.2,
                )
                
                # Add response to history
                messages.append({"role": "assistant", "content": response.content, "tool_calls": response.tool_calls})
                
                # Check for tool calls
                if not response.tool_calls:
                    # Task is complete
                    return {
                        "status": "success",
                        "result": response.content,
                        "agent": self.name,
                        "iterations": i + 1
                    }
                    
                # Execute tool calls
                from jarvis.tools.registry import execute_tool
                
                for tc in response.tool_calls:
                    tool_name = tc["function"]["name"]
                    import json
                    try:
                        args = json.loads(tc["function"]["arguments"])
                    except json.JSONDecodeError:
                        args = {}
                        
                    logger.debug("agent_calling_tool", agent=self.name, tool=tool_name)
                    
                    try:
                        tool_result = await execute_tool(tool_name, args)
                    except Exception as e:
                        tool_result = f"Error executing tool: {str(e)}"
                        
                    # Add tool result to history
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "name": tool_name,
                        "content": str(tool_result)
                    })
            
            # Max iterations reached without completion
            return {
                "status": "partial",
                "result": messages[-1].get("content", "Max iterations reached before completion."),
                "agent": self.name,
                "iterations": max_iterations
            }
            
        except Exception as e:
            logger.error("agent_execution_failed", agent=self.name, error=str(e))
            return {
                "status": "error",
                "error": str(e),
                "agent": self.name
            }
