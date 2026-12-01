"""
JARVIS — Home Assistant Client.

Connects to Home Assistant REST/WebSocket APIs to interact with smart home devices.
"""

from __future__ import annotations

from typing import Any, cast
import aiohttp
import structlog

from jarvis.config.settings import get_settings

logger = structlog.get_logger(__name__)


class HomeAssistantClient:
    """Client for interacting with Home Assistant APIs."""

    def __init__(self) -> None:
        settings = get_settings()
        self._enabled = settings.smart_home.enabled
        self._url = settings.smart_home.url
        self._token = settings.smart_home.token
        self._session: aiohttp.ClientSession | None = None
        
        self._headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        } if self._token else {}

    async def connect(self) -> bool:
        """Establish session and test connection to Home Assistant."""
        if not self._enabled:
            logger.info("ha_client_disabled")
            return False

        if not self._url:
            logger.warning("ha_client_missing_url")
            return False

        try:
            self._session = aiohttp.ClientSession(headers=self._headers)
            # Ping Home Assistant API to verify connection
            url = f"{self._url}/api/"
            async with self._session.get(url, timeout=aiohttp.ClientTimeout(total=5.0)) as response:
                if response.status == 200:
                    logger.info("ha_client_connected", url=self._url)
                    return True
                else:
                    body = await response.text()
                    logger.error("ha_client_connection_error_status", status=response.status, body=body)
                    await self.disconnect()
                    return False
        except Exception as e:
            logger.error("ha_client_connection_failed", error=str(e))
            await self.disconnect()
            return False

    async def disconnect(self) -> None:
        """Close the active ClientSession."""
        if self._session and not self._session.closed:
            await self._session.close()
        self._session = None
        logger.info("ha_client_disconnected")

    async def get_state(self, entity_id: str) -> dict[str, Any] | None:
        """Get the state of a specific entity."""
        if not self._enabled or not self._url:
            return None

        # Ensure we have an active session or fallback to one-off session
        session = self._session
        should_close = False
        if not session or session.closed:
            session = aiohttp.ClientSession(headers=self._headers)
            should_close = True

        try:
            url = f"{self._url}/api/states/{entity_id}"
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5.0)) as response:
                if response.status == 200:
                    data = await response.json()
                    return cast(dict[str, Any], data)
                return None
        except Exception as e:
            logger.error("ha_get_state_failed", entity=entity_id, error=str(e))
            return None
        finally:
            if should_close:
                await session.close()

    async def call_service(
        self,
        domain: str,
        service: str,
        entity_id: str,
        data: dict[str, Any] | None = None,
    ) -> bool:
        """Call a Home Assistant service."""
        if not self._enabled or not self._url:
            return False

        session = self._session
        should_close = False
        if not session or session.closed:
            session = aiohttp.ClientSession(headers=self._headers)
            should_close = True

        payload = {"entity_id": entity_id}
        if data:
            payload.update(data)

        try:
            url = f"{self._url}/api/services/{domain}/{service}"
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=5.0)) as response:
                return response.status == 200
        except Exception as e:
            logger.error("ha_call_service_failed", domain=domain, service=service, error=str(e))
            return False
        finally:
            if should_close:
                await session.close()

    async def get_states(self) -> list[dict[str, Any]] | None:
        """Retrieve all entity states from Home Assistant."""
        if not self._enabled or not self._url:
            return None

        session = self._session
        should_close = False
        if not session or session.closed:
            session = aiohttp.ClientSession(headers=self._headers)
            should_close = True

        try:
            url = f"{self._url}/api/states"
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5.0)) as response:
                if response.status == 200:
                    data = await response.json()
                    return cast(list[dict[str, Any]], data)
                return None
        except Exception as e:
            logger.error("ha_get_states_failed", error=str(e))
            return None
        finally:
            if should_close:
                await session.close()
