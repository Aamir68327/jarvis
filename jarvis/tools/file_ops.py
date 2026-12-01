"""
JARVIS — File Operations Tools.

Tools for reading, writing, and searching the local file system.
"""

from __future__ import annotations

import os
from pathlib import Path

import aiofiles
import structlog

from jarvis.tools.registry import register_tool

logger = structlog.get_logger(__name__)


@register_tool(
    name="read_file",
    description="Read the contents of a file.",
    parameters={
        "type": "object",
        "properties": {
            "filepath": {
                "type": "string",
                "description": "Absolute or relative path to the file."
            }
        },
        "required": ["filepath"]
    }
)
async def read_file(filepath: str) -> str:
    """Read contents of a local file."""
    path = Path(filepath)
    if not path.exists():
        return f"Error: File not found: {filepath}"
    if not path.is_file():
        return f"Error: Path is not a file: {filepath}"
        
    try:
        async with aiofiles.open(path, mode='r', encoding='utf-8') as f:
            content = await f.read()
            return content
    except UnicodeDecodeError:
        return f"Error: File is binary or not UTF-8 encoded: {filepath}"
    except Exception as e:
        return f"Error reading file: {str(e)}"


@register_tool(
    name="write_file",
    description="Write content to a file, overwriting existing content.",
    parameters={
        "type": "object",
        "properties": {
            "filepath": {
                "type": "string",
                "description": "Absolute or relative path to the file."
            },
            "content": {
                "type": "string",
                "description": "Text content to write. If instructed to write a summary or search results, you MUST generate the full, readable text YOURSELF right here inside this JSON field. DO NOT use placeholders like '[insert text here]'. You must provide the actual detailed text directly in this parameter."
            }
        },
        "required": ["filepath", "content"]
    }
)
async def write_file(filepath: str, content: str) -> str:
    """Write contents to a local file."""
    path = Path(filepath)
    
    # Create parent directories if needed
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        return f"Error creating directories: {str(e)}"
        
    try:
        async with aiofiles.open(path, mode='w', encoding='utf-8') as f:
            await f.write(content)
            return f"Successfully wrote to {filepath}"
    except Exception as e:
        return f"Error writing file: {str(e)}"


@register_tool(
    name="list_directory",
    description="List files and folders in a directory.",
    parameters={
        "type": "object",
        "properties": {
            "dir_path": {
                "type": "string",
                "description": "Path to the directory to list."
            }
        },
        "required": ["dir_path"]
    }
)
async def list_directory(dir_path: str) -> str:
    """List contents of a directory."""
    path = Path(dir_path)
    if not path.exists() or not path.is_dir():
        return f"Error: Directory not found: {dir_path}"
        
    try:
        items = []
        for item in path.iterdir():
            type_str = "DIR" if item.is_dir() else "FILE"
            size_str = f"{item.stat().st_size} bytes" if item.is_file() else ""
            items.append(f"[{type_str}] {item.name} {size_str}")
            
        if not items:
            return "Directory is empty."
            
        return "\n".join(items)
    except Exception as e:
        return f"Error listing directory: {str(e)}"
