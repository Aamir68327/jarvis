"""
JARVIS — Application Lifecycle Management.

Handles startup initialization and graceful shutdown of all subsystems.
Ensures services are started in the correct dependency order and
stopped cleanly with state persistence.
"""

from __future__ import annotations

import time
from typing import Any

import structlog
from fastapi import FastAPI

from jarvis.config.settings import get_settings
from jarvis.core.event_bus import EventType, event_bus
from jarvis.core.service_registry import ServiceStatus, registry

logger = structlog.get_logger(__name__)


async def startup(app: FastAPI) -> None:
    """
    Initialize all JARVIS subsystems in dependency order.

    Startup sequence:
    1. Configuration & logging
    2. Database connections (PostgreSQL)
    3. Cache connections (Redis)
    4. Vector database (Qdrant)
    5. Memory system
    6. Intelligence (LLM providers)
    7. Voice system
    8. Vision system
    9. Computer control
    10. Agent system
    11. Smart home (optional)
    12. Health checks

    Args:
        app: FastAPI application instance.
    """
    try:
        from jarvis.core.terminal_logger import start_stream_interceptor
        start_stream_interceptor()
    except Exception:
        pass

    settings = get_settings()
    app.state.start_time = time.monotonic()

    # ─── 1. Database ─────────────────────────────────────────
    registry.register("database")
    try:
        from jarvis.db.session import init_db

        await init_db(settings.database)
        registry.update_status("database", ServiceStatus.HEALTHY)
        logger.info("database_connected")
    except Exception as e:
        registry.update_status("database", ServiceStatus.UNHEALTHY, str(e))
        logger.error("database_connection_failed", error=str(e))
        # Database is critical — log but continue (some features will be degraded)

    # ─── 2. Redis ────────────────────────────────────────────
    registry.register("redis")
    try:
        await event_bus.connect_redis(settings.redis.url)
        registry.update_status("redis", ServiceStatus.HEALTHY)
        logger.info("redis_connected")
    except Exception as e:
        registry.update_status("redis", ServiceStatus.DEGRADED, str(e))
        logger.warning("redis_connection_failed", error=str(e), fallback="local_event_bus")

    # ─── 3. Qdrant ───────────────────────────────────────────
    registry.register("qdrant")
    try:
        from jarvis.memory.semantic import SemanticMemory

        semantic = SemanticMemory()
        await semantic.initialize()
        app.state.semantic_memory = semantic
        registry.update_status("qdrant", ServiceStatus.HEALTHY)
        logger.info("qdrant_connected")
    except Exception as e:
        registry.update_status("qdrant", ServiceStatus.DEGRADED, str(e))
        logger.warning("qdrant_connection_failed", error=str(e))

    # ─── 4. Memory System ────────────────────────────────────
    registry.register("memory")
    try:
        from jarvis.memory.manager import MemoryManager

        memory_manager = MemoryManager()
        await memory_manager.initialize()
        app.state.memory_manager = memory_manager
        registry.update_status("memory", ServiceStatus.HEALTHY)
        logger.info("memory_system_initialized")
    except Exception as e:
        registry.update_status("memory", ServiceStatus.DEGRADED, str(e))
        logger.warning("memory_init_failed", error=str(e))

    # ─── 5. LLM Providers ───────────────────────────────────
    registry.register("llm")
    try:
        from jarvis.intelligence.llm_provider import LLMProvider

        llm = LLMProvider()
        await llm.initialize()
        app.state.llm_provider = llm
        registry.update_status("llm", ServiceStatus.HEALTHY)
        logger.info("llm_provider_initialized", provider=settings.llm.primary_provider.value)
    except Exception as e:
        registry.update_status("llm", ServiceStatus.UNHEALTHY, str(e))
        logger.error("llm_init_failed", error=str(e))

    # ─── 6. Voice System ─────────────────────────────────────
    registry.register("voice")
    try:
        from jarvis.voice.audio_stream import AudioStreamManager
        from jarvis.voice.orchestrator import VoiceOrchestrator

        audio_manager = AudioStreamManager()
        await audio_manager.initialize()
        app.state.audio_manager = audio_manager

        orchestrator = VoiceOrchestrator(audio_manager, app)
        await orchestrator.initialize()
        app.state.voice_orchestrator = orchestrator

        app.state.wake_word_active = True
        registry.update_status("voice", ServiceStatus.HEALTHY)
        logger.info("voice_system_initialized")
    except Exception as e:
        registry.update_status("voice", ServiceStatus.DEGRADED, str(e))
        logger.warning("voice_init_failed", error=str(e), note="Voice features disabled")
        app.state.wake_word_active = False

    # ─── 7. Vision System ────────────────────────────────────
    registry.register("vision")
    try:
        # Vision is initialized on-demand to save resources
        registry.update_status("vision", ServiceStatus.HEALTHY)
        logger.info("vision_system_registered")
    except Exception as e:
        registry.update_status("vision", ServiceStatus.DEGRADED, str(e))

    # ─── 8. Computer Control & Desktop Overlay ───────────────
    registry.register("computer")
    try:
        from jarvis.computer.overlay_widget import overlay_widget
        overlay_widget.start()
        app.state.overlay_widget = overlay_widget
        registry.update_status("computer", ServiceStatus.HEALTHY)
        logger.info("computer_control_and_overlay_registered")
    except Exception as e:
        registry.update_status("computer", ServiceStatus.DEGRADED, str(e))


    # ─── 9. Agent System ─────────────────────────────────────
    registry.register("agents")
    try:
        from jarvis.agents.agent_registry import agent_registry

        await agent_registry.initialize()
        app.state.agent_registry = agent_registry
        registry.update_status("agents", ServiceStatus.HEALTHY)
        logger.info("agent_system_initialized")
    except Exception as e:
        registry.update_status("agents", ServiceStatus.DEGRADED, str(e))
        logger.warning("agent_init_failed", error=str(e))

    # ─── 10. Smart Home (Optional) ───────────────────────────
    if settings.smart_home.enabled or settings.google_home.enabled:
        registry.register("smart_home")
        ha_ok = True
        gh_ok = True

        if settings.smart_home.enabled:
            try:
                from jarvis.smart_home.ha_client import HomeAssistantClient

                ha = HomeAssistantClient()
                await ha.connect()
                app.state.home_assistant = ha
                logger.info("smart_home_ha_connected")
            except Exception as e:
                logger.warning("smart_home_ha_connection_failed", error=str(e))
                ha_ok = False

        if settings.google_home.enabled:
            try:
                from jarvis.smart_home.google_home import GoogleHomeClient

                gh = GoogleHomeClient()
                await gh.connect()
                app.state.google_home = gh
                logger.info("smart_home_google_home_connected")
            except Exception as e:
                logger.warning("smart_home_google_connection_failed", error=str(e))
                gh_ok = False

        if ha_ok and gh_ok:
            registry.update_status("smart_home", ServiceStatus.HEALTHY)
            logger.info("smart_home_connected")
        elif ha_ok or gh_ok:
            registry.update_status("smart_home", ServiceStatus.DEGRADED, "One of the smart home providers failed to connect")
            logger.warning("smart_home_partially_connected")
        else:
            registry.update_status("smart_home", ServiceStatus.UNHEALTHY, "All smart home providers failed to connect")
            logger.error("smart_home_connection_failed")

    # ─── 11. Start Health Checks ─────────────────────────────
    await registry.start_health_checks(interval=30.0)

    # ─── 12. Start Scheduler ─────────────────────────────────
    try:
        from jarvis.core.scheduler import start_scheduler
        await start_scheduler()
    except Exception as e:
        logger.error("scheduler_startup_failed", error=str(e))
    # --- Emit Startup Event ------------------------------------------------------
    await event_bus.emit_simple(
        EventType.SYSTEM_STARTUP,
        source="lifecycle",
        services=registry.health_report(),
    )

    logger.info(
        "startup_complete",
        healthy_services=sum(
            1 for s in registry._services.values()
            if s.status == ServiceStatus.HEALTHY
        ),
        total_services=len(registry._services),
    )


async def shutdown(app: FastAPI) -> None:
    """
    Gracefully shutdown all JARVIS subsystems.

    Stops services in reverse dependency order, ensuring
    state is persisted and resources are released.

    Args:
        app: FastAPI application instance.
    """
    logger.info("shutdown_starting")

    # Emit shutdown event
    try:
        await event_bus.emit_simple(EventType.SYSTEM_SHUTDOWN, source="lifecycle")
    except Exception:
        pass

    # Stop health checks
    await registry.stop_health_checks()

    # Stop scheduler
    try:
        from jarvis.core.scheduler import stop_scheduler
        await stop_scheduler()
    except Exception as e:
        logger.error("scheduler_shutdown_failed", error=str(e))
    # --- Stop Voice System -------------------------------------------------------
    try:
        orchestrator = getattr(app.state, "voice_orchestrator", None)
        if orchestrator:
            await orchestrator.shutdown()
            logger.info("voice_orchestrator_stopped")

        audio_manager = getattr(app.state, "audio_manager", None)
        if audio_manager:
            await audio_manager.shutdown()
            logger.info("voice_system_stopped")

        overlay = getattr(app.state, "overlay_widget", None)
        if overlay:
            overlay.stop()
            logger.info("overlay_widget_stopped")
    except Exception as e:
        logger.error("voice_shutdown_error", error=str(e))


    # ─── Stop Agents ─────────────────────────────────────────
    try:
        agent_reg = getattr(app.state, "agent_registry", None)
        if agent_reg:
            await agent_reg.shutdown()
            logger.info("agent_system_stopped")
    except Exception as e:
        logger.error("agent_shutdown_error", error=str(e))

    # ─── Stop Smart Home ─────────────────────────────────────
    try:
        ha = getattr(app.state, "home_assistant", None)
        if ha:
            await ha.disconnect()
            logger.info("smart_home_ha_disconnected")

        gh = getattr(app.state, "google_home", None)
        if gh:
            await gh.disconnect()
            logger.info("smart_home_google_home_disconnected")
    except Exception as e:
        logger.error("smart_home_shutdown_error", error=str(e))

    # ─── Disconnect Event Bus ────────────────────────────────
    try:
        await event_bus.disconnect()
        logger.info("event_bus_disconnected")
    except Exception as e:
        logger.error("event_bus_shutdown_error", error=str(e))

    # ─── Close Database ──────────────────────────────────────
    try:
        from jarvis.db.session import close_db

        await close_db()
        logger.info("database_disconnected")
    except Exception as e:
        logger.error("database_shutdown_error", error=str(e))

    logger.info("shutdown_complete")



