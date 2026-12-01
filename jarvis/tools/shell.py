"""
JARVIS — Shell Execution Tool.

Tool for running local system commands.
"""

from __future__ import annotations

import asyncio
import os
import structlog

from jarvis.tools.registry import register_tool

logger = structlog.get_logger(__name__)


@register_tool(
    name="run_command",
    description="Run a shell command on the host OS. Use with caution.",
    parameters={
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "The command string to execute."
            },
            "timeout": {
                "type": "integer",
                "description": "Timeout in seconds (default 30)."
            }
        },
        "required": ["command"]
    }
)
async def run_command(command: str, timeout: int = 30) -> str:
    """Execute a shell command and return its output."""
    logger.info("executing_shell_command", command=command)
    
    try:
        # Create subprocess
        process = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        
        try:
            # Wait with timeout
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            # Kill process if it times out
            process.kill()
            return f"Error: Command timed out after {timeout} seconds."
            
        out_str = stdout.decode('utf-8', errors='replace').strip()
        err_str = stderr.decode('utf-8', errors='replace').strip()
        
        result = []
        if process.returncode == 0:
            result.append(f"Command succeeded (Exit code: 0)")
        else:
            result.append(f"Command failed (Exit code: {process.returncode})")
            
        if out_str:
            result.append(f"\nSTDOUT:\n{out_str}")
        if err_str:
            result.append(f"\nSTDERR:\n{err_str}")
            
        final_output = "\n".join(result)

        try:
            from jarvis.core.terminal_logger import add_terminal_log
            add_terminal_log(command=command, output=final_output, returncode=process.returncode or 0)
        except Exception:
            pass

        return final_output

    except Exception as e:
        err_msg = f"Error executing command: {str(e)}"
        try:
            from jarvis.core.terminal_logger import add_terminal_log
            add_terminal_log(command=command, output=err_msg, returncode=1)
        except Exception:
            pass
        return err_msg

