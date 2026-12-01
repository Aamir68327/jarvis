"""
JARVIS — Security & Audit Log.

Ensures all actions are logged and dangerous commands are intercepted
for user confirmation.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import structlog

from jarvis.config.settings import get_settings

logger = structlog.get_logger(__name__)


class SecurityManager:
    """Manages permissions and audit logging."""

    def __init__(self) -> None:
        settings = get_settings()
        self._audit_dir = settings.data_path / "audit"
        self._audit_dir.mkdir(parents=True, exist_ok=True)
        
        # Determine current log file based on date
        self._current_log_file = self._get_log_filepath()

    def _get_log_filepath(self) -> Path:
        date_str = datetime.now().strftime("%Y-%m-%d")
        return self._audit_dir / f"audit_{date_str}.jsonl"

    async def log_action(self, action: str, source: str, details: dict[str, Any]) -> None:
        """
        Log an action to the secure audit trail.
        """
        log_file = self._get_log_filepath()
        
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action,
            "source": source,
            "details": details
        }
        
        try:
            import aiofiles
            async with aiofiles.open(log_file, mode='a', encoding='utf-8') as f:
                await f.write(json.dumps(entry) + "\n")
        except Exception as e:
            logger.error("audit_log_failed", error=str(e))

    def requires_confirmation(self, tool_name: str, args: dict[str, Any]) -> bool:
        """
        Determine if a tool execution requires explicit user confirmation.
        """
        # Always require confirmation for shell commands and closing applications
        if tool_name in ["run_command", "close_app"]:
            return True
            
        # Write operations to sensitive areas
        if tool_name == "write_file":
            filepath = args.get("filepath", "")
            sensitive_paths = ["C:\\Windows", "/etc", "~/.ssh", ".env"]
            for path in sensitive_paths:
                if path in filepath:
                    return True
                    
        return False
