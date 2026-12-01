"""
JARVIS — Internal Event Bus.

Redis-backed pub/sub event system for inter-module communication.
All subsystems communicate through events rather than direct coupling.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Coroutine

import structlog

logger = structlog.get_logger(__name__)

# Event subscribers run application work and must never be able to block the
# publisher indefinitely. Long-running work should be spawned by the handler
# instead of being awaited from the event bus.
EVENT_HANDLER_TIMEOUT_SECONDS = 30.0


def _json_safe(obj: Any) -> Any:
    """Convert non-serializable types (e.g., numpy scalars) to Python natives."""
    try:
        import numpy as np
        if isinstance(obj, (np.integer,)):
            return int(obj)
        if isinstance(obj, (np.floating,)):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
    except ImportError:
        pass
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


# ─── Event Types ─────────────────────────────────────────────────


class EventType(str, Enum):
    """All event types in the JARVIS system."""

    # Voice events
    VOICE_WAKE = "voice.wake"
    VOICE_LISTENING = "voice.listening"
    VOICE_TRANSCRIPT = "voice.transcript"
    VOICE_TRANSCRIPT_PARTIAL = "voice.transcript.partial"
    VOICE_TTS_START = "voice.tts.start"
    VOICE_TTS_END = "voice.tts.end"
    VOICE_INTERRUPTED = "voice.interrupted"
    VOICE_SLEEP = "voice.sleep"

    # Chat events
    CHAT_MESSAGE = "chat.message"
    CHAT_RESPONSE = "chat.response"
    CHAT_RESPONSE_CHUNK = "chat.response.chunk"
    CHAT_RESPONSE_DONE = "chat.response.done"

    # Agent events
    AGENT_STARTED = "agent.started"
    AGENT_PROGRESS = "agent.progress"
    AGENT_COMPLETE = "agent.complete"
    AGENT_ERROR = "agent.error"

    # Memory events
    MEMORY_STORED = "memory.stored"
    MEMORY_RECALLED = "memory.recalled"
    MEMORY_COMPRESSED = "memory.compressed"

    # Vision events
    VISION_CAPTURE = "vision.capture"
    VISION_ANALYSIS = "vision.analysis"

    # Security events
    SECURITY_ALERT = "security.alert"
    SECURITY_CONFIRMATION = "security.confirmation"
    SECURITY_CONFIRMED = "security.confirmed"
    SECURITY_DENIED = "security.denied"

    # System events
    SYSTEM_STARTUP = "system.startup"
    SYSTEM_SHUTDOWN = "system.shutdown"
    SYSTEM_ERROR = "system.error"
    SYSTEM_NOTIFICATION = "system.notification"

    # Goal events
    GOAL_CREATED = "goal.created"
    GOAL_UPDATED = "goal.updated"
    GOAL_COMPLETED = "goal.completed"


@dataclass
class Event:
    """
    An event in the JARVIS event bus.

    Events are the primary communication mechanism between subsystems.
    Each event has a type, payload, and metadata.
    """

    type: EventType
    data: dict[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize event to dictionary."""
        return {
            "event_id": self.event_id,
            "type": self.type.value,
            "data": self.data,
            "timestamp": self.timestamp,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Event:
        """Deserialize event from dictionary."""
        return cls(
            event_id=d.get("event_id", str(uuid.uuid4())),
            type=EventType(d["type"]),
            data=d.get("data", {}),
            timestamp=d.get("timestamp", time.time()),
            source=d.get("source", ""),
        )

    def to_json(self) -> str:
        """Serialize event to JSON string."""
        return json.dumps(self.to_dict(), default=_json_safe)

    @classmethod
    def from_json(cls, s: str) -> Event:
        """Deserialize event from JSON string."""
        return cls.from_dict(json.loads(s))


# Type alias for event handlers
EventHandler = Callable[[Event], Coroutine[Any, Any, None]]


class EventBus:
    """
    Central event bus for JARVIS.

    Supports both local (in-process) and Redis-backed pub/sub.
    In local mode, events are dispatched via asyncio.
    In Redis mode, events are published/subscribed via Redis channels.
    """

    def __init__(self) -> None:
        self._handlers: dict[EventType, list[EventHandler]] = {}
        self._redis: Any = None
        self._pubsub: Any = None
        self._listener_task: asyncio.Task | None = None
        self._running = False
        self._recent_event_ids: set[str] = set()  # Prevent double-dispatch

    async def connect_redis(self, redis_url: str) -> None:
        """
        Connect to Redis for distributed event bus.

        Args:
            redis_url: Redis connection URL.
        """
        try:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(redis_url, decode_responses=True)
            await self._redis.ping()
            logger.info("event_bus_redis_connected", url=redis_url)

            # Start Redis listener
            self._pubsub = self._redis.pubsub()
            await self._pubsub.subscribe("jarvis:events")
            self._running = True
            self._listener_task = asyncio.create_task(self._redis_listener())

        except Exception as e:
            logger.warning(
                "event_bus_redis_failed",
                error=str(e),
                fallback="local",
            )
            self._redis = None
            self._pubsub = None

    async def disconnect(self) -> None:
        """Disconnect from Redis and stop listener."""
        self._running = False

        if self._listener_task:
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass

        if self._pubsub:
            await self._pubsub.unsubscribe("jarvis:events")
            await self._pubsub.close()
            self._pubsub = None

        if self._redis:
            await self._redis.close()
            self._redis = None

        logger.info("event_bus_disconnected")

    def subscribe(self, event_type: EventType, handler: EventHandler) -> None:
        """
        Subscribe a handler to an event type.

        Args:
            event_type: The event type to listen for.
            handler: Async function to call when event fires.
        """
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)
        logger.debug("event_subscribed", type=event_type.value, handler=handler.__name__)

    def unsubscribe(self, event_type: EventType, handler: EventHandler) -> None:
        """Remove a handler subscription."""
        if event_type in self._handlers:
            self._handlers[event_type] = [
                h for h in self._handlers[event_type] if h != handler
            ]

    async def emit(self, event: Event) -> None:
        """
        Emit an event to all subscribers.

        If Redis is connected, publishes to Redis channel for cross-process.
        Otherwise dispatches locally.

        Args:
            event: The event to emit.
        """
        logger.debug("event_emitted", type=event.type.value, source=event.source)

        # Event delivery is deliberately non-blocking. A subscriber or a Redis
        # connection must not be able to pause the voice/TTS pipeline.
        await self._dispatch_local(event)

        # Track this event so Redis listener doesn't double-dispatch it.
        self._recent_event_ids.add(event.event_id)
        # Cap the set size to prevent memory leak.
        if len(self._recent_event_ids) > 500:
            self._recent_event_ids = set(list(self._recent_event_ids)[-250:])

        # Cross-process delivery is best-effort and must never block the
        # originating operation (especially VOICE_TTS_START/END).
        if self._redis:
            asyncio.create_task(self._publish_redis(event))

    async def emit_simple(
        self,
        event_type: EventType,
        source: str = "",
        **data: Any,
    ) -> None:
        """
        Convenience method to emit an event with keyword data.

        Args:
            event_type: The event type.
            source: Source module name.
            **data: Event payload as keyword arguments.
        """
        event = Event(type=event_type, data=data, source=source)
        await self.emit(event)

    async def _dispatch_local(self, event: Event) -> None:
        """Dispatch event to local handlers."""
        handlers = self._handlers.get(event.type, [])
        if not handlers:
            return

        # Run handlers independently. Waiting for them here used to let a
        # stalled subscriber freeze the publisher at `event_emitted`.
        for handler in handlers:
            asyncio.create_task(self._safe_handler(handler, event))

        # Give newly scheduled lightweight handlers one event-loop turn to
        # begin state transitions without waiting for their full work.
        await asyncio.sleep(0)

    async def _publish_redis(self, event: Event) -> None:
        """Best-effort Redis publication isolated from the event publisher."""
        try:
            await asyncio.wait_for(
                self._redis.publish("jarvis:events", event.to_json()),
                timeout=2.0,
            )
        except asyncio.TimeoutError:
            logger.warning("event_redis_publish_timeout", type=event.type.value)
        except Exception as e:
            logger.error("event_redis_publish_failed", error=str(e))

    async def _safe_handler(self, handler: EventHandler, event: Event) -> None:
        """Execute a handler with error isolation."""
        try:
            await asyncio.wait_for(
                handler(event),
                timeout=EVENT_HANDLER_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            logger.error(
                "event_handler_timeout",
                handler=handler.__name__,
                event_type=event.type.value,
                timeout_seconds=EVENT_HANDLER_TIMEOUT_SECONDS,
            )
        except Exception as e:
            logger.error(
                "event_handler_error",
                handler=handler.__name__,
                event_type=event.type.value,
                error=str(e),
            )

    async def _redis_listener(self) -> None:
        """Listen for events from Redis pub/sub."""
        logger.info("event_bus_redis_listener_started")
        try:
            while self._running:
                pubsub = self._pubsub
                if pubsub is None:
                    break
                message = await pubsub.get_message(
                    ignore_subscribe_messages=True,
                    timeout=1.0,
                )
                if message and message["type"] == "message":
                    try:
                        event = Event.from_json(message["data"])
                        # Skip events we emitted ourselves (already dispatched locally)
                        if event.event_id in self._recent_event_ids:
                            self._recent_event_ids.discard(event.event_id)
                            continue
                        await self._dispatch_local(event)
                    except Exception as e:
                        logger.error("event_redis_parse_error", error=str(e))
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("event_redis_listener_error", error=str(e))


# ─── Global Event Bus Singleton ──────────────────────────────────

event_bus = EventBus()


# ─── Convenience Decorators ──────────────────────────────────────


def on_event(event_type: EventType) -> Callable[[EventHandler], EventHandler]:
    """
    Decorator to subscribe a function to an event type.

    Usage:
        @on_event(EventType.VOICE_WAKE)
        async def handle_wake(event: Event):
            print("Wake word detected!")
    """

    def decorator(func: EventHandler) -> EventHandler:
        event_bus.subscribe(event_type, func)
        return func

    return decorator
