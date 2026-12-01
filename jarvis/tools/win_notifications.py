"""
JARVIS — Windows Notification Helpers.

Uses Windows Task Scheduler (schtasks.exe) to create scheduled tasks that
fire PowerShell toast notifications at a specified time, and provides
helpers for immediate toast notifications.

All scheduled tasks are prefixed with "JARVIS_" for easy identification
and cleanup.
"""

from __future__ import annotations

import asyncio
import ctypes
import json
from pathlib import Path
import re
import subprocess
from datetime import datetime, timezone
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

_TASK_PREFIX = "JARVIS_"


def _sanitise_task_name(label: str) -> str:
    """Convert a human label into a valid schtasks task name."""
    clean = re.sub(r"[^\w\s\-]", "", label).strip()
    clean = re.sub(r"\s+", "_", clean)
    if not clean:
        clean = "Task"
    return f"{_TASK_PREFIX}{clean}"


def _get_system_date_format() -> str:
    """Get strftime format string matching current Windows user's locale short date format."""
    try:
        buf = ctypes.create_unicode_buffer(100)
        # LOCALE_USER_DEFAULT = 0x0400, LOCALE_SSHORTDATE = 0x0000001F
        ctypes.windll.kernel32.GetLocaleInfoW(0x0400, 0x1F, buf, 100)
        pattern = buf.value
        if pattern:
            fmt = pattern
            fmt = re.sub(r"d+", "%d", fmt)
            fmt = re.sub(r"M+", "%m", fmt)
            fmt = re.sub(r"y+", "%Y", fmt)
            return fmt
    except Exception:
        pass
    return "%d/%m/%Y"


async def show_toast_now(title: str, message: str) -> bool:
    """Show a Windows toast notification immediately using PowerShell.

    Returns True on success, False on failure.
    """
    ps_script = f"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom, ContentType = WindowsRuntime] | Out-Null

$template = @"
<toast duration="long">
  <visual>
    <binding template="ToastGeneric">
      <text>⏰ {title}</text>
      <text>{message}</text>
    </binding>
  </visual>
  <audio src="ms-winsoundevent:Notification.Reminder"/>
</toast>
"@

$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml($template)
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("JARVIS").Show($toast)
"""

    try:
        proc = await asyncio.to_thread(
            subprocess.run,
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0:
            logger.warning("toast_notification_failed", stderr=proc.stderr[:200])
            return await _show_toast_fallback(title, message)
        logger.info("toast_shown", title=title)
        return True
    except Exception as e:
        logger.warning("toast_notification_error", error=str(e))
        return await _show_toast_fallback(title, message)


async def _show_toast_fallback(title: str, message: str) -> bool:
    """Fallback toast using .NET Windows.Forms MessageBox."""
    ps_cmd = (
        f'Add-Type -AssemblyName System.Windows.Forms; '
        f'[System.Windows.Forms.MessageBox]::Show("{message}", "JARVIS - {title}", '
        f'"OK", "Information")'
    )
    try:
        proc = await asyncio.to_thread(
            subprocess.run,
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return proc.returncode == 0
    except Exception as e:
        logger.error("toast_fallback_failed", error=str(e))
        return False


async def create_scheduled_notification(
    label: str,
    title: str,
    message: str,
    trigger_time: datetime,
) -> tuple[bool, str]:
    """Create a Windows scheduled task that fires a toast notification at trigger_time.

    Saves notification payload into data/notifications/<task_name>.json so that
    schtasks /TR command remains well below the 261 character limit of Windows.

    Args:
        label: Human-readable label for the timer/alarm.
        title: Notification title text.
        message: Notification body text.
        trigger_time: When to fire (timezone-aware datetime).

    Returns:
        Tuple of (success, task_name_or_error_message).
    """
    task_name = _sanitise_task_name(label)

    # Convert to local time for schtasks (it uses local time by default)
    local_trigger = trigger_time.astimezone()
    date_fmt = _get_system_date_format()
    date_str = local_trigger.strftime(date_fmt)
    time_str = local_trigger.strftime("%H:%M:%S")

    script_path = Path(__file__).resolve().parent / "notify.ps1"
    notify_dir = Path(__file__).resolve().parent.parent.parent / "data" / "notifications"
    notify_dir.mkdir(parents=True, exist_ok=True)

    json_file = notify_dir / f"{task_name}.json"
    json_payload = {
        "title": title,
        "message": message,
    }
    json_file.write_text(json.dumps(json_payload, ensure_ascii=False), encoding="utf-8")

    # Command for schtasks /TR — calling notify.ps1 with TaskName parameter
    ps_action = f'powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{script_path}" -TaskName "{task_name}"'

    # Create the scheduled task
    cmd = [
        "schtasks", "/Create",
        "/TN", task_name,
        "/TR", ps_action,
        "/SC", "ONCE",
        "/SD", date_str,
        "/ST", time_str,
        "/F",  # Force overwrite if task exists
        "/RL", "LIMITED",
    ]

    try:
        proc = await asyncio.to_thread(
            subprocess.run,
            cmd,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0:
            logger.info(
                "scheduled_notification_created",
                task_name=task_name,
                trigger=local_trigger.isoformat(),
            )
            return True, task_name
        else:
            error = proc.stderr.strip() or proc.stdout.strip()
            logger.error("schtasks_create_failed", error=error)
            return False, error
    except Exception as e:
        logger.error("schtasks_create_error", error=str(e))
        return False, str(e)


async def cancel_scheduled_notification(label: str) -> tuple[bool, str]:
    """Cancel/delete a JARVIS scheduled task by label.

    If label is 'all', cancels all JARVIS_ prefixed tasks.

    Returns:
        Tuple of (success, message).
    """
    if label.lower() in ("all", "everything", ""):
        return await _cancel_all_jarvis_tasks()

    task_name = _sanitise_task_name(label)

    # Clean up JSON payload file if present
    _cleanup_json(task_name)

    cmd = ["schtasks", "/Delete", "/TN", task_name, "/F"]

    try:
        proc = await asyncio.to_thread(
            subprocess.run,
            cmd,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0:
            logger.info("scheduled_notification_cancelled", task_name=task_name)
            return True, task_name
        else:
            return await _cancel_fuzzy_match(label)
    except Exception as e:
        logger.error("schtasks_delete_error", error=str(e))
        return False, str(e)


def _cleanup_json(task_name: str) -> None:
    """Clean up json notification file."""
    try:
        notify_dir = Path(__file__).resolve().parent.parent.parent / "data" / "notifications"
        json_file = notify_dir / f"{task_name}.json"
        if json_file.exists():
            json_file.unlink()
    except Exception:
        pass


async def _cancel_all_jarvis_tasks() -> tuple[bool, str]:
    """Cancel all scheduled tasks with JARVIS_ prefix."""
    tasks = await list_scheduled_notifications()
    if not tasks:
        return True, "No active JARVIS timers to cancel."

    cancelled = 0
    for task in tasks:
        _cleanup_json(task["name"])
        cmd = ["schtasks", "/Delete", "/TN", task["name"], "/F"]
        try:
            proc = await asyncio.to_thread(
                subprocess.run, cmd, capture_output=True, text=True, timeout=10
            )
            if proc.returncode == 0:
                cancelled += 1
        except Exception:
            pass

    return True, f"Cancelled {cancelled} JARVIS timer(s)."


async def _cancel_fuzzy_match(label: str) -> tuple[bool, str]:
    """Try to find and cancel a task whose name contains the label."""
    tasks = await list_scheduled_notifications()
    label_lower = label.lower()
    matched = [t for t in tasks if label_lower in t["name"].lower()]

    if not matched:
        return False, f"No active timer matching '{label}' was found."

    cancelled = 0
    names = []
    for task in matched:
        _cleanup_json(task["name"])
        cmd = ["schtasks", "/Delete", "/TN", task["name"], "/F"]
        try:
            proc = await asyncio.to_thread(
                subprocess.run, cmd, capture_output=True, text=True, timeout=10
            )
            if proc.returncode == 0:
                cancelled += 1
                names.append(task["name"])
        except Exception:
            pass

    if cancelled > 0:
        return True, f"Cancelled: {', '.join(names)}"
    return False, f"Failed to cancel timer matching '{label}'."


async def list_scheduled_notifications() -> list[dict[str, str]]:
    """List all active JARVIS_ prefixed scheduled tasks.

    Returns a list of dicts with 'name', 'next_run', 'status' keys.
    """
    cmd = ["schtasks", "/Query", "/FO", "CSV", "/NH"]

    try:
        proc = await asyncio.to_thread(
            subprocess.run,
            cmd,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0:
            return []

        tasks = []
        for line in proc.stdout.strip().splitlines():
            # CSV format: "TaskName","Next Run Time","Status"
            parts = [p.strip('"') for p in line.split('","')]
            if len(parts) >= 3 and _TASK_PREFIX in parts[0]:
                # Strip folder prefix if present (e.g. \JARVIS_Timer)
                name = parts[0].lstrip("\\")
                tasks.append({
                    "name": name,
                    "next_run": parts[1],
                    "status": parts[2],
                })
        return tasks
    except Exception as e:
        logger.error("schtasks_query_error", error=str(e))
        return []


async def open_clock_app() -> None:
    """Open the Windows Clock app."""
    try:
        await asyncio.to_thread(
            subprocess.Popen,
            ["explorer.exe", "ms-clock:"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as e:
        logger.debug("open_clock_app_failed", error=str(e))
