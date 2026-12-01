"""
JARVIS — Tool Registry.

Manages the registration and execution of tools (functions) that
agents and the reasoning engine can use to interact with the world.
"""

from __future__ import annotations

import inspect
from typing import Any, Callable, Awaitable

import structlog

logger = structlog.get_logger(__name__)

# Global registry of available tools
_TOOLS: dict[str, dict[str, Any]] = {}
_TOOL_IMPLEMENTATIONS: dict[str, Callable[..., Awaitable[Any]]] = {}


def register_tool(
    name: str, 
    description: str, 
    parameters: dict[str, Any]
) -> Callable:
    """
    Decorator to register a function as a JARVIS tool.
    
    Args:
        name: Function name exposed to LLM.
        description: Description of what the tool does.
        parameters: JSON schema of parameters.
    """
    def decorator(func: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        _TOOLS[name] = {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": parameters
            }
        }
        _TOOL_IMPLEMENTATIONS[name] = func
        logger.debug("tool_registered", name=name)
        return func
    return decorator


def get_all_tools() -> list[dict[str, Any]]:
    """Get the JSON schema definitions for all registered tools."""
    return list(_TOOLS.values())


def get_tool_schema(name: str) -> dict[str, Any] | None:
    """Get the JSON schema for a specific tool."""
    return _TOOLS.get(name)


async def execute_tool(name: str, args: dict[str, Any]) -> Any:
    """
    Execute a registered tool by name with arguments.
    
    Args:
        name: Name of the tool to execute.
        args: Dictionary of arguments.
        
    Returns:
        The result of the tool execution.
    """
    if name not in _TOOL_IMPLEMENTATIONS:
        raise ValueError(f"Tool '{name}' is not registered.")
        
    func = _TOOL_IMPLEMENTATIONS[name]
    
    try:
        # Check if the function expects a **kwargs style unpacking
        # or specific named arguments
        sig = inspect.signature(func)
        
        # Filter args to only those accepted by the function
        # (in case LLM hallucinates extra arguments)
        valid_args = {}
        has_kwargs = False
        
        for param in sig.parameters.values():
            if param.kind == inspect.Parameter.VAR_KEYWORD:
                has_kwargs = True
                break
                
        if has_kwargs:
            valid_args = args
        else:
            for k, v in args.items():
                if k in sig.parameters:
                    valid_args[k] = v
                    
        # Execute the async tool
        result = await func(**valid_args)
        return result
        
    except Exception as e:
        logger.error("tool_execution_failed", tool=name, error=str(e))
        raise RuntimeError(f"Error executing {name}: {str(e)}")
