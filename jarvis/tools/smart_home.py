"""
JARVIS — Smart Home Tools.

Enables the Reasoning Engine to list and control smart home devices
from Home Assistant and Google Home/Assistant.
"""

from __future__ import annotations

from typing import Any
import structlog

from jarvis.tools.registry import register_tool
from jarvis.smart_home.device_manager import DeviceManager
from jarvis.smart_home.google_home import GoogleHomeClient

logger = structlog.get_logger(__name__)


@register_tool(
    name="list_smart_home_devices",
    description="Retrieve a list of all discovered smart home devices, their states, attributes, and providers (Home Assistant or Google Home).",
    parameters={
        "type": "object",
        "properties": {}
    }
)
async def list_smart_home_devices() -> str:
    """Retrieve and format a list of all active smart home devices."""
    try:
        dm = DeviceManager()
        devices = await dm.list_devices()
        
        if not devices:
            return "No smart home devices found. Ensure either Home Assistant or Google Home is enabled and configured."

        lines = ["Available Smart Home Devices:"]
        for dev in devices:
            provider_tag = f"[{dev.get('provider', 'unknown').upper()}]"
            dev_id = dev.get("id", "unknown")
            name = dev.get("name", "Unnamed Device")
            state = dev.get("state", "unknown")
            dev_type = dev.get("type", "unknown")
            
            lines.append(f"- {name} (ID: {dev_id}) — Type: {dev_type} | State: {state} {provider_tag}")
            
        return "\n".join(lines)
    except Exception as e:
        logger.error("tool_list_smart_home_devices_failed", error=str(e))
        return f"Error listing smart home devices: {str(e)}"


@register_tool(
    name="control_smart_home_device",
    description="Control a specific smart home device (turn on/off, adjust levels, change temperature).",
    parameters={
        "type": "object",
        "properties": {
            "device_id": {
                "type": "string",
                "description": "The exact ID of the device to control (e.g. 'light.kitchen' or 'gh:simulated_light_1')."
            },
            "action": {
                "type": "string",
                "enum": ["turn_on", "turn_off", "toggle", "set_level", "set_temperature"],
                "description": "The action to perform on the device."
            },
            "params": {
                "type": "object",
                "description": "Optional parameters for the action (e.g. {'brightness': 80} or {'temperature': 22.5}).",
                "properties": {
                    "brightness": {
                        "type": "integer",
                        "description": "Brightness percentage (1-100) for lighting/dimmer devices."
                    },
                    "temperature": {
                        "type": "number",
                        "description": "Target temperature in degrees Celsius for climate/thermostat devices."
                    }
                }
            }
        },
        "required": ["device_id", "action"]
    }
)
async def control_smart_home_device(
    device_id: str,
    action: str,
    params: dict[str, Any] | None = None
) -> str:
    """Control a smart home device."""
    try:
        dm = DeviceManager()
        success = await dm.control_device(device_id=device_id, action=action, params=params)
        
        if success:
            return f"Successfully sent command '{action}' to device '{device_id}'."
        else:
            return f"Failed to execute action '{action}' on device '{device_id}'. Verify config and connection."
    except Exception as e:
        logger.error("tool_control_smart_home_device_failed", device_id=device_id, error=str(e))
        return f"Error controlling device '{device_id}': {str(e)}"


@register_tool(
    name="execute_google_home_command",
    description="Execute a conversational, natural language command via Google Assistant to control any device connected to Google Home (e.g., 'turn off all lights downstairs', 'broadcast that dinner is ready').",
    parameters={
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "The conversational command phrase to send to Google Assistant."
            }
        },
        "required": ["command"]
    }
)
async def execute_google_home_command(command: str) -> str:
    """Execute a command via Google Assistant."""
    try:
        gh_client = GoogleHomeClient()
        if not gh_client.is_enabled:
            return "Google Home integration is currently disabled. Please enable it in the configuration settings."
            
        # Initialize/connect client
        connected = await gh_client.connect()
        if not connected:
            return "Failed to establish a connection to Google Assistant. Check your credentials."

        response = await gh_client.send_command(command)
        return f"Google Assistant response:\n\"{response}\""
    except Exception as e:
        logger.error("tool_execute_google_home_command_failed", command=command, error=str(e))
        return f"Error executing Google Home command: {str(e)}"
