"""
JARVIS — Terminal Logger Subsystem.

Stores real-time command execution history, STDOUT/STDERR logs, and system events
for display in the JARVIS Desktop UI Terminal window.
"""

from __future__ import annotations

import re
import sys
from datetime import datetime
from typing import Any

_MAX_LOGS = 500
_ANSI_REGEX = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
_is_intercepting = False

_TERMINAL_LOGS: list[dict[str, Any]] = [
    {
        "id": "init-1",
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "command": "jarvis --init-core",
        "output": "JARVIS System Core Terminal Active. Monitoring shell commands, startup logs, and console output.",
        "returncode": 0,
        "type": "system",
    }
]


def add_terminal_log(
    command: str,
    output: str,
    returncode: int = 0,
    log_type: str = "command",
) -> dict[str, Any]:
    """Record a command execution or system log entry."""
    entry = {
        "id": f"log-{len(_TERMINAL_LOGS) + 1}",
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "command": command,
        "output": output,
        "returncode": returncode,
        "type": log_type,
    }
    _TERMINAL_LOGS.append(entry)
    if len(_TERMINAL_LOGS) > _MAX_LOGS:
        _TERMINAL_LOGS.pop(0)
    return entry


def get_terminal_logs() -> list[dict[str, Any]]:
    """Get all cached terminal logs."""
    return list(_TERMINAL_LOGS)


def clear_terminal_logs() -> None:
    """Clear cached terminal logs."""
    _TERMINAL_LOGS.clear()
    add_terminal_log(
        command="clear",
        output="Terminal history cleared by user.",
        returncode=0,
        log_type="system",
    )


class TerminalStreamInterceptor:
    """Interceptor that writes to standard streams and mirrors clean output into terminal logs."""

    def __init__(self, original_stream: Any, name: str = "stdout"):
        self.original_stream = original_stream
        self.name = name

    def write(self, text: str) -> int:
        res = self.original_stream.write(text)
        if text:
            clean = _ANSI_REGEX.sub('', text)
            if clean.strip():
                try:
                    add_terminal_log(
                        command=f"system:{self.name}",
                        output=clean.strip(),
                        returncode=0 if self.name == "stdout" else 1,
                        log_type="system",
                    )
                except Exception:
                    pass
        return res

    def flush(self) -> None:
        try:
            self.original_stream.flush()
        except Exception:
            pass

    def isatty(self) -> bool:
        return getattr(self.original_stream, "isatty", lambda: False)()

    def __getattr__(self, item: str) -> Any:
        return getattr(self.original_stream, item)


def start_stream_interceptor() -> None:
    """Intercept sys.stdout and sys.stderr to capture startup console output, ASCII banner, and logs."""
    global _is_intercepting
    if _is_intercepting:
        return
    _is_intercepting = True
    sys.stdout = TerminalStreamInterceptor(sys.stdout, "stdout")
    sys.stderr = TerminalStreamInterceptor(sys.stderr, "stderr")
