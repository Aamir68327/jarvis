"""
JARVIS — Coding Agent.

Specialized autonomous agent for writing, reviewing, and fixing code.
Has access to file operations and shell commands.
"""

from __future__ import annotations

from jarvis.agents.base import BaseAgent
from jarvis.tools.registry import get_tool_schema


class CodingAgent(BaseAgent):
    """
    Agent specialized in software engineering tasks.
    """

    def __init__(self) -> None:
        system_prompt = """You are the JARVIS Coding Agent, an expert software engineer.
Your goal is to write, review, and execute code to solve user problems.

Capabilities:
- You can read and write files to the local file system.
- You can execute shell commands to run tests, build projects, or install dependencies.

Process:
1. Understand the requirements.
2. Read relevant existing files to understand the context.
3. Plan your changes.
4. Write or modify the necessary files.
5. If requested, run the code or tests to verify it works.

Safety:
- Do NOT run destructive shell commands (like rm -rf /).
- Be careful when modifying existing files; ensure you don't break existing functionality.
"""
        super().__init__(
            name="coder",
            description="Writes, reviews, and executes code.",
            system_prompt=system_prompt
        )
        
        # Register tools
        for tool_name in ["read_file", "write_file", "list_directory", "run_command"]:
            tool = get_tool_schema(tool_name)
            if tool:
                self.register_tool(tool)
