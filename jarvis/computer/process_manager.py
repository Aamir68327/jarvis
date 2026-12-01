"""
JARVIS — Process Manager.

Retrieves and manages running system processes.
"""

from __future__ import annotations

from typing import Any
import psutil  # type: ignore[import-untyped]
import structlog

logger = structlog.get_logger(__name__)


async def list_processes(limit: int = 50) -> list[dict[str, Any]]:
    """
    List running processes on the host.

    Args:
        limit: Maximum number of processes to return.

    Returns:
        List of processes with metadata.
    """
    processes = []
    try:
        # psutil.process_iter is synchronous but we can run it or yield
        for proc in psutil.process_iter(['pid', 'name', 'username', 'cpu_percent', 'memory_percent']):
            try:
                # get info
                info = proc.info
                processes.append({
                    "pid": info.get('pid', 0),
                    "name": info.get('name', 'unknown'),
                    "username": info.get('username', 'unknown'),
                    "cpu_percent": info.get('cpu_percent', 0.0),
                    "memory_percent": info.get('memory_percent', 0.0)
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
    except Exception as e:
        logger.error("list_processes_failed", error=str(e))
        return []

    # Sort by cpu_percent descending, then limit
    processes.sort(key=lambda p: p.get("cpu_percent") or 0.0, reverse=True)
    return processes[:limit]
