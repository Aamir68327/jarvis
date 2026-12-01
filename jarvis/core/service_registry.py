"""
JARVIS — Service Registry.

Tracks the health and availability of all JARVIS subsystems.
Provides service discovery and health aggregation.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Coroutine

import structlog

logger = structlog.get_logger(__name__)


class ServiceStatus(str, Enum):
    """Service health status."""

    STARTING = "starting"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    STOPPED = "stopped"


@dataclass
class ServiceInfo:
    """Information about a registered service."""

    name: str
    status: ServiceStatus = ServiceStatus.STARTING
    last_check: float = field(default_factory=time.time)
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    health_check: Callable[[], Coroutine[Any, Any, bool]] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "last_check": self.last_check,
            "error": self.error,
            "metadata": self.metadata,
        }


class ServiceRegistry:
    """
    Central registry for all JARVIS services.

    Tracks service status, provides health checks, and enables
    service discovery between subsystems.
    """

    def __init__(self) -> None:
        self._services: dict[str, ServiceInfo] = {}
        self._health_check_task: asyncio.Task | None = None
        self._running = False

    def register(
        self,
        name: str,
        health_check: Callable[[], Coroutine[Any, Any, bool]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """
        Register a service.

        Args:
            name: Unique service name.
            health_check: Optional async function returning True if healthy.
            metadata: Optional metadata about the service.
        """
        self._services[name] = ServiceInfo(
            name=name,
            health_check=health_check,
            metadata=metadata or {},
        )
        logger.info("service_registered", service=name)

    def update_status(
        self,
        name: str,
        status: ServiceStatus,
        error: str | None = None,
    ) -> None:
        """Update a service's status."""
        if name in self._services:
            self._services[name].status = status
            self._services[name].error = error
            self._services[name].last_check = time.time()
            logger.debug("service_status_updated", service=name, status=status.value)

    def get_service(self, name: str) -> ServiceInfo | None:
        """Get service info by name."""
        return self._services.get(name)

    def is_healthy(self, name: str) -> bool:
        """Check if a specific service is healthy."""
        svc = self._services.get(name)
        return svc is not None and svc.status == ServiceStatus.HEALTHY

    def health_report(self) -> dict[str, Any]:
        """Get health report for all services."""
        return {
            name: svc.to_dict()
            for name, svc in self._services.items()
        }

    @property
    def all_healthy(self) -> bool:
        """Check if all services are healthy."""
        return all(
            svc.status in (ServiceStatus.HEALTHY, ServiceStatus.STARTING)
            for svc in self._services.values()
        )

    async def start_health_checks(self, interval: float = 30.0) -> None:
        """Start periodic health checks for all services."""
        self._running = True
        self._health_check_task = asyncio.create_task(
            self._health_check_loop(interval)
        )
        logger.info("health_checks_started", interval_sec=interval)

    async def stop_health_checks(self) -> None:
        """Stop periodic health checks."""
        self._running = False
        if self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass

    async def _health_check_loop(self, interval: float) -> None:
        """Periodically check health of all services."""
        while self._running:
            await asyncio.sleep(interval)
            await self.run_health_checks()

    async def run_health_checks(self) -> None:
        """Run health checks for all registered services."""
        for name, svc in self._services.items():
            if svc.health_check is None:
                continue

            try:
                healthy = await asyncio.wait_for(svc.health_check(), timeout=5.0)
                if healthy:
                    self.update_status(name, ServiceStatus.HEALTHY)
                else:
                    self.update_status(name, ServiceStatus.UNHEALTHY, "Health check returned false")
            except asyncio.TimeoutError:
                self.update_status(name, ServiceStatus.UNHEALTHY, "Health check timed out")
            except Exception as e:
                self.update_status(name, ServiceStatus.UNHEALTHY, str(e))


# ─── Global Registry Singleton ───────────────────────────────────

registry = ServiceRegistry()
