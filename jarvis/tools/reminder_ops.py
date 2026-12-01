"""
JARVIS — Reminder, Timer, and Alarm Tools.

Provides system notifications, DB record history tracking, and native interactive
desktop popup timer UI windows with full voice command control (pause, resume, repeat, cancel).
"""

from __future__ import annotations

import structlog
from datetime import datetime, timedelta, timezone
from sqlalchemy import select

from jarvis.tools.registry import register_tool
from jarvis.db.session import get_session, get_readonly_session
from jarvis.db.models import Notification
from jarvis.tools.win_notifications import (
    create_scheduled_notification,
    cancel_scheduled_notification,
    list_scheduled_notifications,
    open_clock_app,
    show_toast_now,
)
from jarvis.tools.timer_widget import timer_widget_manager

logger = structlog.get_logger(__name__)


def _format_duration(seconds: int) -> str:
    """Format seconds into a human-readable duration string."""
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    parts = []
    if h > 0:
        parts.append(f"{h}h")
    if m > 0:
        parts.append(f"{m}m")
    if s > 0:
        parts.append(f"{s}s")
    return " ".join(parts) if parts else "0s"


@register_tool(
    name="set_reminder",
    description="Set a reminder to alert the user at a specific time or after a delay. Creates a real Windows notification with sound.",
    parameters={
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Title of the reminder (e.g. 'Meeting', 'Take medicine')."
            },
            "message": {
                "type": "string",
                "description": "Additional details or message for the reminder."
            },
            "delay_seconds": {
                "type": "integer",
                "description": "Number of seconds from now to trigger the reminder (use for 'in X minutes/hours').",
                "default": 0
            },
            "time_str": {
                "type": "string",
                "description": "Absolute date/time to trigger in YYYY-MM-DD HH:MM:SS format (use for 'at 6:30 PM')."
            }
        },
        "required": ["title", "message"]
    }
)
async def set_reminder(
    title: str,
    message: str,
    delay_seconds: int = 0,
    time_str: str | None = None,
) -> str:
    """Create a reminder with a real Windows notification."""
    try:
        now = datetime.now(timezone.utc)
        if time_str:
            try:
                local_dt = datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S")
                trigger_time = local_dt.astimezone(timezone.utc)
            except ValueError:
                return "Error: Invalid time_str format. Use YYYY-MM-DD HH:MM:SS."
        elif delay_seconds > 0:
            trigger_time = now + timedelta(seconds=delay_seconds)
        else:
            return "Error: You must provide either delay_seconds or time_str to schedule a reminder."

        if trigger_time <= now:
            return "Error: Reminder trigger time must be in the future."

        # Store in database for history
        async with get_session() as session:
            notif = Notification(
                title=title,
                message=message,
                trigger_time=trigger_time,
                type="reminder",
                is_read=False
            )
            session.add(notif)
            await session.flush()

        # Create real Windows scheduled notification
        success, task_info = await create_scheduled_notification(
            label=f"Reminder_{title}",
            title=f"Reminder: {title}",
            message=message,
            trigger_time=trigger_time,
        )

        # Launch visual Desktop Reminder Popup UI
        duration_sec = int((trigger_time - now).total_seconds())
        timer_widget_manager.create_reminder(
            title=title,
            message=message,
            duration_seconds=duration_sec,
        )

        trigger_local = trigger_time.astimezone().strftime("%Y-%m-%d %I:%M:%S %p")
        return (
            f"✅ Reminder '{title}' set for {trigger_local}.\n"
            f"An interactive reminder popup card has been created on your desktop."
        )

    except Exception as e:
        logger.error("set_reminder_failed", error=str(e))
        return f"Error setting reminder: {str(e)}"


@register_tool(
    name="set_timer",
    description="Set a countdown timer for a specific duration. Opens an interactive Timer Popup window with live countdown, pause/resume, cancel, and repeat controls.",
    parameters={
        "type": "object",
        "properties": {
            "duration_seconds": {
                "type": "integer",
                "description": "Duration of the timer in seconds (e.g. 300 for 5 minutes)."
            },
            "label": {
                "type": "string",
                "description": "Optional label for the timer (e.g. 'eggs', 'exercise').",
                "default": "Timer"
            }
        },
        "required": ["duration_seconds"]
    }
)
async def set_timer(duration_seconds: int, label: str = "Timer") -> str:
    """Create a countdown timer with native Popup UI and sound alert."""
    if duration_seconds <= 0:
        return "Error: Timer duration must be greater than zero."

    try:
        now = datetime.now(timezone.utc)
        trigger_time = now + timedelta(seconds=duration_seconds)
        duration_desc = _format_duration(duration_seconds)

        # Store in database for history
        async with get_session() as session:
            notif = Notification(
                title=label,
                message=f"Your {duration_desc} timer has completed.",
                trigger_time=trigger_time,
                type="timer",
                is_read=False
            )
            session.add(notif)
            await session.flush()

        # Launch interactive Desktop Timer Popup Window
        timer_widget_manager.create_timer(label, duration_seconds)

        return (
            f"✅ Timer set for {duration_desc} ('{label}'). "
            f"An interactive popup timer window is now open on your desktop."
        )

    except Exception as e:
        logger.error("set_timer_failed", error=str(e))
        return f"Error setting timer: {str(e)}"


@register_tool(
    name="pause_timer",
    description="Pause a running countdown timer by label or name (e.g. 'pause timer', 'pause eggs timer').",
    parameters={
        "type": "object",
        "properties": {
            "label": {
                "type": "string",
                "description": "Optional label of the timer to pause. Omit to pause all running timers.",
                "default": ""
            }
        }
    }
)
async def pause_timer(label: str = "") -> str:
    """Pause active timer(s)."""
    success, msg = timer_widget_manager.pause_timer(label)
    return f"⏸ {msg}"


@register_tool(
    name="resume_timer",
    description="Resume a paused countdown timer by label or name (e.g. 'resume timer', 'unpause timer').",
    parameters={
        "type": "object",
        "properties": {
            "label": {
                "type": "string",
                "description": "Optional label of the timer to resume. Omit to resume all paused timers.",
                "default": ""
            }
        }
    }
)
async def resume_timer(label: str = "") -> str:
    """Resume active timer(s)."""
    success, msg = timer_widget_manager.resume_timer(label)
    return f"▶ {msg}"


@register_tool(
    name="repeat_timer",
    description="Repeat, restart, or reset a countdown timer back to its initial duration (e.g. 'repeat timer', 'restart timer').",
    parameters={
        "type": "object",
        "properties": {
            "label": {
                "type": "string",
                "description": "Optional label of the timer to repeat. Omit to repeat all active timers.",
                "default": ""
            }
        }
    }
)
async def repeat_timer(label: str = "") -> str:
    """Repeat/restart active timer(s)."""
    success, msg = timer_widget_manager.repeat_timer(label)
    return f"🔁 {msg}"


@register_tool(
    name="set_alarm",
    description="Set an alarm for a specific time (e.g. '6:30 AM', '2:00 PM'). Creates a real Windows notification with sound at that time.",
    parameters={
        "type": "object",
        "properties": {
            "time_str": {
                "type": "string",
                "description": "The alarm time in YYYY-MM-DD HH:MM:SS format."
            },
            "label": {
                "type": "string",
                "description": "Optional label for the alarm (e.g. 'Wake up', 'Workout').",
                "default": "Alarm"
            }
        },
        "required": ["time_str"]
    }
)
async def set_alarm(time_str: str, label: str = "Alarm") -> str:
    """Set an alarm at a specific time with a Windows notification."""
    try:
        try:
            local_dt = datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S")
            trigger_time = local_dt.astimezone(timezone.utc)
        except ValueError:
            return "Error: Invalid time format. Use YYYY-MM-DD HH:MM:SS."

        now = datetime.now(timezone.utc)
        if trigger_time <= now:
            return "Error: Alarm time must be in the future."

        duration_seconds = int((trigger_time - now).total_seconds())

        # Store in database
        async with get_session() as session:
            notif = Notification(
                title=f"Alarm: {label}",
                message=f"Alarm: {label}",
                trigger_time=trigger_time,
                type="alarm",
                is_read=False
            )
            session.add(notif)
            await session.flush()

        # Launch visual Desktop Popup Card for Alarm
        trigger_local = trigger_time.astimezone().strftime("%I:%M %p")
        timer_widget_manager.create_alarm(
            label=label,
            duration_seconds=duration_seconds,
            target_time_str=trigger_local,
        )

        return (
            f"✅ Alarm '{label}' set for {trigger_local}. "
            f"JARVIS will play an alert and speak aloud when it rings."
        )

    except Exception as e:
        logger.error("set_alarm_failed", error=str(e))
        return f"Error setting alarm: {str(e)}"


@register_tool(
    name="list_active_reminders",
    description="Retrieve a list of all active/pending reminders, timers, and alarms.",
    parameters={
        "type": "object",
        "properties": {}
    }
)
async def list_active_reminders() -> str:
    """List pending reminders, timers, and alarms from both DB and Windows."""
    try:
        results = ["Active Reminders, Timers & Alarms:"]
        found_any = False

        # 1. Check Windows scheduled tasks
        win_tasks = await list_scheduled_notifications()
        if win_tasks:
            found_any = True
            results.append("\n📋 Windows Scheduled Notifications:")
            for i, task in enumerate(win_tasks):
                results.append(
                    f"  {i+1}. {task['name']} — Next run: {task['next_run']} "
                    f"(Status: {task['status']})"
                )

        # 2. Check database records
        now = datetime.now(timezone.utc)
        async with get_readonly_session() as session:
            stmt = select(Notification).where(
                Notification.is_read == False
            ).order_by(Notification.trigger_time.asc())
            result = await session.execute(stmt)
            notifs = result.scalars().all()

            if notifs:
                found_any = True
                results.append("\n📝 Database Records:")
                for i, n in enumerate(notifs):
                    local_time = n.trigger_time.astimezone().strftime("%I:%M:%S %p")
                    status = "DUE" if n.trigger_time <= now else "PENDING"
                    results.append(
                        f"  {i+1}. [{n.type.upper()}] '{n.title}': {n.message} "
                        f"(Trigger: {local_time}, Status: {status})"
                    )

        if not found_any:
            return "You have no active reminders, timers, or alarms, sir."

        return "\n".join(results)

    except Exception as e:
        logger.error("list_active_reminders_failed", error=str(e))
        return f"Error listing active reminders: {str(e)}"


@register_tool(
    name="dismiss_timer",
    description="Dismiss, cancel, or stop active, ringing, or pending timers, alarms, and reminders.",
    parameters={
        "type": "object",
        "properties": {
            "label": {
                "type": "string",
                "description": "Optional label, title, or keyword of the timer/reminder/alarm to dismiss (e.g. 'eggs', 'meeting'). If omitted or 'all', dismisses all active timers/alarms."
            }
        }
    }
)
async def dismiss_timer(label: str | None = None) -> str:
    """Dismiss or cancel active/pending timers, alarms, and reminders."""
    try:
        dismissed_count = 0
        dismissed_labels = []

        # 1. Cancel interactive Timer Popup UI window(s)
        timer_widget_manager.cancel_timer(label)

        # 2. Cancel Windows scheduled task(s)
        search_label = label if label and label.strip() else "all"
        win_success, win_msg = await cancel_scheduled_notification(search_label)

        # 3. Mark database records as read
        async with get_session() as session:
            stmt = select(Notification).where(Notification.is_read == False)
            result = await session.execute(stmt)
            notifs = list(result.scalars().all())

            for n in notifs:
                should_dismiss = False
                if not label or label.strip().lower() in (
                    "all", "timer", "timers", "alarm", "alarms",
                    "reminder", "reminders", "everything", ""
                ):
                    should_dismiss = True
                elif label.strip().lower() in n.title.lower() or label.strip().lower() in n.message.lower():
                    should_dismiss = True

                if should_dismiss:
                    n.is_read = True
                    dismissed_count += 1
                    dismissed_labels.append(n.title)

        # 4. Stop any currently playing TTS
        try:
            from jarvis.voice.tts import _tts_instance
            if _tts_instance and _tts_instance.is_speaking:
                _tts_instance.stop()
        except Exception:
            pass

        return f"✅ Cancelled timer '{label or 'all'}'."

    except Exception as e:
        logger.error("dismiss_timer_failed", error=str(e))
        return f"Error dismissing timer: {str(e)}"


@register_tool(
    name="snooze_alarm",
    description="Snooze an active or ringing alarm by 5 minutes.",
    parameters={
        "type": "object",
        "properties": {
            "label": {
                "type": "string",
                "description": "Optional label of the alarm to snooze (e.g. 'wake up')."
            }
        }
    }
)
async def snooze_alarm(label: str | None = None) -> str:
    """Snooze active/ringing alarm for 5 minutes."""
    try:
        success, msg = timer_widget_manager.snooze_alarm(label)
        return f"💤 {msg}"
    except Exception as e:
        logger.error("snooze_alarm_failed", error=str(e))
        return f"Error snoozing alarm: {str(e)}"


@register_tool(
    name="clear_reminders",
    description="Clear, delete, or dismiss all active or pending reminders, timers, and alarms.",
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Optional keyword or title to clear specific reminders. If omitted or 'all', clears all reminders.",
                "default": "all"
            }
        }
    }
)
async def clear_reminders(query: str = "all") -> str:
    """Clear all active reminders and notifications from DB, scheduled tasks, and GUI popups."""
    try:
        timer_widget_manager.cancel_timer(query)
        await cancel_scheduled_notification(query)
        
        cleared_count = 0
        clean_q = query.lower().strip()
        async with get_session() as session:
            stmt = select(Notification).where(Notification.is_read == False)
            result = await session.execute(stmt)
            notifs = list(result.scalars().all())
            for n in notifs:
                if clean_q in ("all", "", "everything", "reminders", "timer", "alarm") or clean_q in n.title.lower() or clean_q in n.message.lower():
                    n.is_read = True
                    cleared_count += 1
                    
        return f"✅ Cleared {cleared_count} active reminder(s)/notification(s)."
    except Exception as e:
        logger.error("clear_reminders_failed", error=str(e))
        return f"Error clearing reminders: {str(e)}"
