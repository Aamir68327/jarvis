"""
JARVIS — System Status and Info Tools.
"""

from __future__ import annotations
import platform
import subprocess
import structlog
from typing import Any
import psutil

from jarvis.tools.registry import register_tool

logger = structlog.get_logger(__name__)

def get_cpu_name() -> str:
    """Get the processor name on the host system."""
    if platform.system() == "Windows":
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            return str(name).strip()
        except Exception:
            pass
    return platform.processor()

def get_gpu_names() -> list[str]:
    """Get list of active video controllers on Windows."""
    gpus = []
    if platform.system() == "Windows":
        try:
            # Query WMI for GPU names
            out = subprocess.check_output("wmic path win32_VideoController get name", shell=True)
            lines = out.decode("utf-8", errors="ignore").strip().split("\r\n")
            for line in lines:
                line = line.strip()
                if line and line.lower() != "name":
                    gpus.append(line)
        except Exception:
            pass
    return gpus

@register_tool(
    name="get_system_info",
    description="Retrieve real-time hardware specifications and resource usage (CPU, RAM, GPU, OS, disk space). Always use this when the user asks about system status, specs, memory, or hardware details.",
    parameters={
        "type": "object",
        "properties": {}
    }
)
async def get_system_info() -> dict[str, Any]:
    """Retrieve detailed system information and current resource usage."""
    logger.info("retrieving_system_info")
    
    # OS Info
    os_name = platform.system()
    os_release = platform.release()
    os_version = platform.version()
    
    # CPU
    cpu_model = get_cpu_name()
    cpu_cores_physical = psutil.cpu_count(logical=False)
    cpu_cores_logical = psutil.cpu_count(logical=True)
    cpu_usage = psutil.cpu_percent(interval=0.1)
    
    # RAM
    mem = psutil.virtual_memory()
    ram_total_gb = round(mem.total / (1024**3), 2)
    ram_available_gb = round(mem.available / (1024**3), 2)
    ram_usage_percent = mem.percent
    
    # Disk
    disk = psutil.disk_usage('C:\\' if os_name == "Windows" else '/')
    disk_total_gb = round(disk.total / (1024**3), 2)
    disk_free_gb = round(disk.free / (1024**3), 2)
    disk_usage_percent = disk.percent
    
    # GPU
    gpus = get_gpu_names()
    
    return {
        "os": f"{os_name} {os_release} (Version: {os_version})",
        "cpu": {
            "model": cpu_model,
            "physical_cores": cpu_cores_physical,
            "logical_cores": cpu_cores_logical,
            "current_usage_percent": cpu_usage
        },
        "ram": {
            "total_gb": ram_total_gb,
            "available_gb": ram_available_gb,
            "usage_percent": ram_usage_percent
        },
        "gpu": gpus if gpus else ["Not detected or integrated only"],
        "disk": {
            "total_gb": disk_total_gb,
            "free_gb": disk_free_gb,
            "usage_percent": disk_usage_percent
        }
    }


@register_tool(
    name="shutdown_jarvis",
    description="Gracefully shut down the JARVIS application process. Use this when the user explicitly asks to shutdown, turn off, exit, or quit JARVIS.",
    parameters={
        "type": "object",
        "properties": {}
    }
)
async def shutdown_jarvis() -> dict[str, Any]:
    """Gracefully initiate JARVIS system shutdown."""
    import asyncio
    import os
    import signal

    logger.info("shutdown_jarvis_tool_called")

    def _trigger_shutdown():
        # Trigger SIGINT to Uvicorn main process after a brief delay
        os.kill(os.getpid(), signal.SIGINT)

    loop = asyncio.get_running_loop()
    loop.call_later(1.5, _trigger_shutdown)

    return {
        "status": "shutting_down",
        "message": "JARVIS process shutdown initiated cleanly."
    }

