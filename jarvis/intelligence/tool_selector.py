"""
JARVIS — Tool Selector.

Uses LLM to dynamically select the best tools for a given query
from the available tool ecosystem, preventing context window bloat.
"""

from __future__ import annotations

import json
from typing import Any

import structlog

logger = structlog.get_logger(__name__)


class ToolSelector:
    """
    Selects the most appropriate tools for a task.
    """

    async def select_tools(self, query: str, available_tools: list[dict[str, Any]], max_tools: int = 5) -> list[dict[str, Any]]:
        """
        Select a subset of tools to pass to the reasoner.
        
        Args:
            query: The user's query or task description.
            available_tools: List of all tool definitions.
            max_tools: Maximum number of tools to select.
            
        Returns:
            List of selected tool definitions.
        """
        # If we have few tools, just return them all
        if len(available_tools) <= max_tools:
            return available_tools

        try:
            from jarvis.intelligence.llm_provider import LLMProvider
            from jarvis.intelligence.prompts import TOOL_SELECTOR_PROMPT
            
            # Create a simplified tool list for the LLM to choose from
            tool_descriptions = []
            for t in available_tools:
                name = t.get("function", {}).get("name", "unknown")
                desc = t.get("function", {}).get("description", "No description")
                tool_descriptions.append(f"- {name}: {desc}")
                
            prompt = TOOL_SELECTOR_PROMPT.format(tools="\n".join(tool_descriptions))
            
            messages = [
                {"role": "system", "content": prompt},
                {"role": "user", "content": f"Query: {query}"}
            ]
            
            llm = LLMProvider()
            response = await llm.generate_mini(messages=messages, json_mode=True)
            
            # Parse response
            try:
                content = response.content
                start_idx = content.find('{')
                end_idx = content.rfind('}') + 1
                
                if start_idx >= 0 and end_idx > start_idx:
                    json_str = content[start_idx:end_idx]
                    selection = json.loads(json_str)
                    
                    selected_names = selection.get("tools", [])
                    
                    # Map names back to definitions
                    selected_tools = [
                        t for t in available_tools 
                        if t.get("function", {}).get("name") in selected_names
                    ]
                    
                    if selected_tools:
                        return selected_tools[:max_tools]
            except json.JSONDecodeError:
                pass
                
        except Exception as e:
            logger.error("tool_selection_failed", error=str(e))
            
        # Fallback: return the first max_tools
        return available_tools[:max_tools]
