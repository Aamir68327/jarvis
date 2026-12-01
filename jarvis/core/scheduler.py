"""
JARVIS — Background Scheduler and Notification Service.

Periodically polls the database for due reminders, triggers, and calendar alerts,
broadcasting them to active WebSocket sessions and speaking them aloud.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import structlog
from sqlalchemy import select

from jarvis.core.event_bus import EventType, event_bus
from jarvis.db.session import get_session
from jarvis.db.models import Notification

logger = structlog.get_logger(__name__)

_scheduler_task: asyncio.Task | None = None
_running = False


async def start_scheduler() -> None:
    """Start the background scheduler."""
    global _scheduler_task, _running
    if _running:
        return

    _running = True
    _scheduler_task = asyncio.create_task(_scheduler_loop())
    logger.info("scheduler_started")


async def stop_scheduler() -> None:
    """Stop the background scheduler."""
    global _scheduler_task, _running
    _running = False
    if _scheduler_task:
        _scheduler_task.cancel()
        try:
            await _scheduler_task
        except asyncio.CancelledError:
            pass
        _scheduler_task = None
        logger.info("scheduler_stopped")


async def _scheduler_loop() -> None:
    """Core loop checking for due notifications every 2 seconds."""
    while _running:
        try:
            await asyncio.sleep(2.0)
            await _check_due_notifications()
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error("scheduler_loop_error", error=str(e))


async def _check_due_notifications() -> None:
    """Query database for due unread notifications and trigger them."""
    now = datetime.now(timezone.utc)
    due_notifications: list[Notification] = []

    try:
        async with get_session() as session:
            stmt = select(Notification).where(
                Notification.is_read == False,
                Notification.trigger_time <= now,
                Notification.type != "timer",
                Notification.type != "alarm",
            )
            result = await session.execute(stmt)
            due_notifications = list(result.scalars().all())

            # Mark all as read immediately in DB so they don't fire twice
            for notif in due_notifications:
                notif.is_read = True
                logger.info("notification_triggered", id=str(notif.id), title=notif.title)
    except Exception as e:
        logger.error("scheduler_db_query_failed", error=str(e))
        return

    # Trigger actions for each due notification
    for notif in due_notifications:
        # 1. Emit on local Event Bus
        try:
            await event_bus.emit_simple(
                EventType.SYSTEM_NOTIFICATION,
                source="scheduler",
                notification={
                    "id": str(notif.id),
                    "title": notif.title,
                    "message": notif.message,
                    "type": notif.type
                }
            )
        except Exception as e:
            logger.error("notification_emit_failed", error=str(e))

        # 2. Broadcast to all WebSocket clients (FastAPI frontend/app)
        try:
            from jarvis.core.gateway import ws_manager
            await ws_manager.broadcast({
                "type": "notification",
                "data": {
                    "id": str(notif.id),
                    "title": notif.title,
                    "message": notif.message,
                    "type": notif.type
                }
            })
        except Exception as e:
            logger.error("notification_broadcast_failed", error=str(e))

        # 2.5 Play native Windows alert sound (if on Windows)
        try:
            import platform
            if platform.system() == "Windows":
                import winsound
                # Play standard asterisk alert sound
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception as e:
            logger.error("winsound_alert_failed", error=str(e))

        # 3. Speak the notification aloud using TTS (non-blocking)
        try:
            from jarvis.voice.tts import speak
            announcement = f"Notification alert: {notif.title}. {notif.message}"
            asyncio.create_task(speak(announcement, mode="gentle"))
        except Exception as e:
            logger.error("notification_speak_failed", error=str(e))
