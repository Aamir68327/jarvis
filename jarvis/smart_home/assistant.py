"""
JARVIS — Smart Home Integration.

Connects to Home Assistant via REST/WebSocket API to control lights,
thermostats, locks, and read sensor data.
"""

from __future__ import annotations

from typing import Any, cast
import aiohttp
import structlog

from jarvis.config.settings import get_settings

logger = structlog.get_logger(__name__)


class HomeAssistantClient:
    """Client for interacting with Home Assistant."""

    def __init__(self) -> None:
        settings = get_settings()
        self._enabled = settings.smart_home.enabled
        self._url = settings.smart_home.url
        self._token = settings.smart_home.token
        
        self._headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        } if self._token else {}

    async def get_state(self, entity_id: str) -> dict[str, Any] | None:
        """Get the state of a specific entity."""
        if not self._enabled or not self._url:
            return None
            
        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self._url}/api/states/{entity_id}"
                async with session.get(url, headers=self._headers, timeout=aiohttp.ClientTimeout(total=5.0)) as response:
                    if response.status == 200:
                        data = await response.json()
                        return cast(dict[str, Any], data)
                    return None
        except Exception as e:
            logger.error("ha_get_state_failed", entity=entity_id, error=str(e))
            return None

    async def call_service(self, domain: str, service: str, entity_id: str, data: dict[str, Any] | None = None) -> bool:
        """Call a Home Assistant service (e.g., light.turn_on)."""
        if not self._enabled or not self._url:
            return False
            
        payload = {"entity_id": entity_id}
        if data:
            payload.update(data)
            
        try:
            async with aiohttp.ClientSession() as session:
                url = f"{self._url}/api/services/{domain}/{service}"
                async with session.post(url, headers=self._headers, json=payload, timeout=aiohttp.ClientTimeout(total=5.0)) as response:
                    return response.status == 200
        except Exception as e:
            logger.error("ha_call_service_failed", domain=domain, service=service, error=str(e))
            return False
