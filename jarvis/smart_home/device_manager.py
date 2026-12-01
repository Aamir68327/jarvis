"""
JARVIS — Smart Home Device Manager.

Handles discovery, state management, and interaction with individual smart home devices
across multiple integrations (Home Assistant and Google Home/Assistant).
"""

from __future__ import annotations

from typing import Any
import structlog

from jarvis.config.settings import get_settings
from jarvis.smart_home.ha_client import HomeAssistantClient
from jarvis.smart_home.google_home import GoogleHomeClient

logger = structlog.get_logger(__name__)


class DeviceManager:
    """Manages smart home devices connected via Home Assistant and Google Home."""

    def __init__(self) -> None:
        settings = get_settings()
        self.ha_client = HomeAssistantClient()
        self.gh_client = GoogleHomeClient()

    async def list_devices(self) -> list[dict[str, Any]]:
        """List all devices discovered in Home Assistant and Google Home."""
        logger.info("smart_home_list_devices")
        
        devices: list[dict[str, Any]] = []

        # 1. Fetch from Home Assistant
        if self.ha_client._enabled:
            try:
                states = await self.ha_client.get_states()
                if states:
                    for state in states:
                        entity_id = state.get("entity_id", "")
                        attributes = state.get("attributes", {})
                        devices.append({
                            "id": entity_id,
                            "name": attributes.get("friendly_name", entity_id),
                            "state": state.get("state", "unknown"),
                            "type": entity_id.split(".")[0] if "." in entity_id else "unknown",
                            "attributes": attributes,
                            "provider": "home_assistant"
                        })
            except Exception as e:
                logger.error("ha_list_devices_failed", error=str(e))

        # 2. Fetch from Google Home
        if self.gh_client.is_enabled:
            try:
                gh_devices = await self.gh_client.list_devices()
                for dev in gh_devices:
                    dev["provider"] = "google_home"
                    devices.append(dev)
            except Exception as e:
                logger.error("google_home_list_devices_failed", error=str(e))

        return devices

    async def control_device(
        self,
        device_id: str,
        action: str,
        params: dict[str, Any] | None = None
    ) -> bool:
        """
        Control a smart home device by routing the action to the correct provider.

        Args:
            device_id: ID of the device (HA entity like 'light.kitchen' or GH id like 'gh:light_1').
            action: Command to execute (e.g. 'turn_on', 'turn_off', 'set_level').
            params: Optional extra parameters (e.g., target temperature or brightness).

        Returns:
            bool: True if command executed successfully, False otherwise.
        """
        logger.info("smart_home_control_device", device_id=device_id, action=action, params=params)

        # Route to Google Home
        if device_id.startswith(("gh:", "nest:", "cast:")):
            if not self.gh_client.is_enabled:
                logger.warning("google_home_disabled_on_control")
                return False

            # Find friendly name if possible to construct a natural command
            devices = await self.list_devices()
            device_name = next((d["name"] for d in devices if d["id"] == device_id), None)
            if not device_name:
                # Fallback to parsing from device_id
                device_name = device_id.split(":")[-1].replace("_", " ").title()

            # Translate structured control call to Google Assistant natural command
            command = ""
            if action in ["turn_on", "on"]:
                command = f"turn on the {device_name}"
            elif action in ["turn_off", "off"]:
                command = f"turn off the {device_name}"
            elif action in ["set_level", "set_brightness"]:
                level = params.get("brightness") or params.get("level") or 100
                command = f"set the {device_name} brightness to {level}%"
            elif action in ["set_temperature", "set_temp"]:
                temp = params.get("temperature") or params.get("temp")
                if temp:
                    command = f"set the {device_name} temperature to {temp} degrees"
            else:
                # Custom action, construct direct phrase
                command = f"{action.replace('_', ' ')} the {device_name}"

            if not command:
                logger.error("google_home_unsupported_action", action=action)
                return False

            response = await self.gh_client.send_command(command)
            # Log response and treat command as successful if no explicit error in text
            logger.info("google_home_assistant_response", response=response)
            return "error" not in response.lower()

        # Route to Home Assistant
        else:
            if not self.ha_client._enabled:
                logger.warning("ha_disabled_on_control")
                return False

            domain = device_id.split(".")[0] if "." in device_id else "homeassistant"
            
            # Map simple control actions to HA service names
            service_map = {
                "turn_on": "turn_on",
                "on": "turn_on",
                "turn_off": "turn_off",
                "off": "turn_off",
                "toggle": "toggle",
            }
            service = service_map.get(action, action)

            return await self.ha_client.call_service(
                domain=domain,
                service=service,
                entity_id=device_id,
                data=params
            )
