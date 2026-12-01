"""
JARVIS — System Control.

Handles system-level operations like reading clipboard, checking processes,
and getting system metrics.
"""

from __future__ import annotations

import structlog
from typing import Any

logger = structlog.get_logger(__name__)


class SystemController:
    """Controls and monitors the host operating system."""

    def __init__(self) -> None:
        pass

    def get_clipboard(self) -> str:
        """Get the current clipboard text."""
        try:
            import pyperclip
            text = pyperclip.paste()
            return text
        except ImportError:
            logger.warning("pyperclip_not_available")
            return ""
        except Exception as e:
            logger.error("get_clipboard_failed", error=str(e))
            return ""

    def set_clipboard(self, text: str) -> bool:
        """Set the clipboard text."""
        try:
            import pyperclip
            pyperclip.copy(text)
            return True
        except ImportError:
            logger.warning("pyperclip_not_available")
            return False
        except Exception as e:
            logger.error("set_clipboard_failed", error=str(e))
            return False

    def get_system_metrics(self) -> dict[str, Any]:
        """Get CPU, Memory, and Disk usage."""
        try:
            import psutil
            
            cpu_percent = psutil.cpu_percent(interval=0.1)
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage('/')
            
            return {
                "cpu_percent": cpu_percent,
                "memory_percent": mem.percent,
                "memory_available_gb": round(mem.available / (1024**3), 2),
                "disk_percent": disk.percent,
                "disk_free_gb": round(disk.free / (1024**3), 2)
            }
            
        except ImportError:
            logger.warning("psutil_not_available")
            return {}
        except Exception as e:
            logger.error("get_metrics_failed", error=str(e))
            return {}
