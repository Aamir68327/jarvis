"""
JARVIS — Google Home Client.

Handles interaction with Google Home/Assistant devices via Assistant SDK and Nest SDM APIs.
"""

from __future__ import annotations

import os
import json
import asyncio
from typing import Any, cast
import httpx
import structlog

from jarvis.config.settings import get_settings

logger = structlog.get_logger(__name__)

# Try importing Google authentication & gRPC libraries
# Using dynamic imports to keep jarvis bootable without these dependencies installed.
GOOGLE_LIBS_AVAILABLE = False
try:
    import grpc
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.assistant.embedded.v1alpha2 import embedded_assistant_pb2
    from google.assistant.embedded.v1alpha2 import embedded_assistant_pb2_grpc
    GOOGLE_LIBS_AVAILABLE = True
except ImportError:
    pass


class GoogleHomeClient:
    """Client for interacting with Google Home and Assistant."""

    def __init__(self) -> None:
        settings = get_settings()
        self._enabled = settings.google_home.enabled
        self._project_id = settings.google_home.project_id
        self._device_model_id = settings.google_home.device_model_id
        self._credentials_file = settings.google_home.credentials_file
        self._token_file = settings.google_home.token_file

        self._connected = False
        self._creds: Any = None
        self._channel: Any = None
        self._stub: Any = None

        # Simulated devices cache for when credentials are not configured
        self._simulated_devices = [
            {
                "id": "gh:simulated_light_1",
                "name": "Living Room Light (Simulated)",
                "state": "off",
                "type": "light",
                "attributes": {"brightness": 100, "color_temp": 2700, "room": "Living Room"}
            },
            {
                "id": "gh:simulated_plug_1",
                "name": "Coffee Maker Plug (Simulated)",
                "state": "off",
                "type": "switch",
                "attributes": {"current_power_w": 0, "room": "Kitchen"}
            },
            {
                "id": "gh:simulated_thermostat_1",
                "name": "Nest Thermostat (Simulated)",
                "state": "heat",
                "type": "climate",
                "attributes": {"temperature": 21.5, "target_temperature": 22.0, "humidity": 45, "room": "Hallway"}
            }
        ]

    @property
    def is_enabled(self) -> bool:
        return self._enabled

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def is_simulation_mode(self) -> bool:
        return not GOOGLE_LIBS_AVAILABLE or not os.path.exists(self._token_file)

    async def connect(self) -> bool:
        """Establish connection using OAuth credentials and prepare gRPC channel."""
        if not self._enabled:
            logger.info("google_home_disabled")
            return False

        if self.is_simulation_mode:
            logger.warning(
                "google_home_running_in_simulation_mode",
                reason="Token file missing or google libraries not fully installed",
                token_file_exists=os.path.exists(self._token_file),
                libs_available=GOOGLE_LIBS_AVAILABLE
            )
            self._connected = True  # Simulated connection
            return True

        try:
            # Load credentials
            self._creds = Credentials.from_authorized_user_file(self._token_file)

            # Refresh token if expired
            if self._creds.expired and self._creds.refresh_token:
                logger.info("google_home_refreshing_token")
                self._creds.refresh(Request())
                # Save refreshed token
                with open(self._token_file, "w") as f:
                    f.write(self._creds.to_json())

            # Establish gRPC channel
            # Google Assistant Service uses host: embeddedassistant.googleapis.com
            ssl_creds = grpc.ssl_channel_credentials()
            auth_creds = grpc.access_token_call_credentials(self._creds.token)
            call_creds = grpc.composite_channel_credentials(ssl_creds, auth_creds)

            self._channel = grpc.secure_channel("embeddedassistant.googleapis.com", call_creds)
            self._stub = embedded_assistant_pb2_grpc.EmbeddedAssistantStub(self._channel)

            self._connected = True
            logger.info("google_home_connected_successfully")
            return True

        except Exception as e:
            logger.error("google_home_connection_failed", error=str(e))
            self._connected = False
            return False

    async def disconnect(self) -> None:
        """Close gRPC channel connection."""
        if self._channel:
            self._channel.close()
        self._channel = None
        self._stub = None
        self._connected = False
        logger.info("google_home_disconnected")

    async def get_authorization_url(self) -> str:
        """Get the URL to redirect the user to for authentication."""
        if not GOOGLE_LIBS_AVAILABLE:
            raise RuntimeError("Required Google OAuth libraries are not installed.")

        if not os.path.exists(self._credentials_file):
            raise FileNotFoundError(
                f"OAuth Credentials file not found at '{self._credentials_file}'. "
                "Please download it from the Google Cloud Console and place it there."
            )

        # Scopes required for Google Assistant SDK
        scopes = ["https://www.googleapis.com/auth/assistant-sdk-prototype"]

        # If Nest SDM is also configured, we can add SDM scopes
        if self._project_id:
            scopes.append("https://www.googleapis.com/auth/sdm.service")

        flow = InstalledAppFlow.from_client_secrets_file(
            self._credentials_file,
            scopes=scopes,
            redirect_uri="http://localhost:8000/api/v1/home/google/auth/callback"
        )
        auth_url, _ = flow.authorization_url(prompt="consent", access_type="offline")
        return auth_url

    async def save_auth_code(self, code: str) -> bool:
        """Exchange the authorization code for credentials and save to token file."""
        if not GOOGLE_LIBS_AVAILABLE:
            return False

        try:
            scopes = ["https://www.googleapis.com/auth/assistant-sdk-prototype"]
            if self._project_id:
                scopes.append("https://www.googleapis.com/auth/sdm.service")

            flow = InstalledAppFlow.from_client_secrets_file(
                self._credentials_file,
                scopes=scopes,
                redirect_uri="http://localhost:8000/api/v1/home/google/auth/callback"
            )
            flow.fetch_token(code=code)
            creds = flow.credentials

            # Ensure parent directories exist
            os.makedirs(os.path.dirname(self._token_file), exist_ok=True)

            with open(self._token_file, "w") as f:
                f.write(creds.to_json())

            logger.info("google_home_auth_token_saved", path=self._token_file)
            # Reconnect client
            await self.connect()
            return True
        except Exception as e:
            logger.error("google_home_token_exchange_failed", error=str(e))
            return False

    async def send_command(self, command: str) -> str:
        """
        Send a text command to Google Assistant.

        Args:
            command: The command to execute (e.g. "turn on kitchen lights").

        Returns:
            The Assistant response text.
        """
        if not self._enabled:
            return "Google Home integration is disabled."

        if self.is_simulation_mode:
            logger.info("google_home_simulate_command", command=command)
            # Simulate a few common command types
            cmd_lower = command.lower()
            if "on" in cmd_lower:
                for dev in self._simulated_devices:
                    if dev["type"] in ["light", "switch"] and any(w in cmd_lower for w in dev["name"].lower().split()):
                        dev["state"] = "on"
                return f"[Simulation] Executed command: '{command}'. Simulated state updated to ON."
            elif "off" in cmd_lower:
                for dev in self._simulated_devices:
                    if dev["type"] in ["light", "switch"] and any(w in cmd_lower for w in dev["name"].lower().split()):
                        dev["state"] = "off"
                return f"[Simulation] Executed command: '{command}'. Simulated state updated to OFF."
            elif "temperature" in cmd_lower or "temp" in cmd_lower:
                # Set thermostat temp
                import re
                match = re.search(r"(\d+)", cmd_lower)
                if match:
                    temp = float(match.group(1))
                    self._simulated_devices[2]["attributes"]["target_temperature"] = temp # type: ignore
                    return f"[Simulation] Nest Thermostat temperature set to {temp}°C."
                return f"[Simulation] Current thermostat temp is 21.5°C, target is 22.0°C."
            
            return f"[Simulation] Command received: '{command}'. To enable real device control, please configure credentials."

        try:
            # Build Assist config
            device_id = "jarvis_assistant"
            device_model_id = self._device_model_id or "jarvis_assistant_model"

            config = embedded_assistant_pb2.AssistConfig(
                audio_out_config=embedded_assistant_pb2.AudioOutConfig(
                    encoding=embedded_assistant_pb2.AudioOutConfig.LINEAR16,
                    sample_rate_hertz=16000,
                    volume_percentage=0,
                ),
                dialog_state_in=embedded_assistant_pb2.DialogStateIn(
                    language_code="en-US",
                ),
                device_config=embedded_assistant_pb2.DeviceConfig(
                    device_id=device_id,
                    device_model_id=device_model_id,
                ),
                text_query=command
            )

            # gRPC generator for bidirectional streaming
            def request_generator():
                yield embedded_assistant_pb2.AssistRequest(config=config)

            responses = self._stub.Assist(request_generator(), timeout=10.0)
            response_text = ""

            for resp in responses:
                if resp.dialog_state_out.supplemental_display_text:
                    response_text = resp.dialog_state_out.supplemental_display_text
                elif resp.dialog_state_out.spoken_response_text and not response_text:
                    response_text = resp.dialog_state_out.spoken_response_text

            logger.info("google_home_command_executed", command=command, response=response_text)
            return response_text or f"Command '{command}' sent successfully."

        except Exception as e:
            logger.error("google_home_command_failed", command=command, error=str(e))
            return f"Error executing Google Home command: {str(e)}"

    async def get_nest_devices(self) -> list[dict[str, Any]]:
        """Fetch Nest devices using SDM REST API if project_id is configured."""
        if not self._project_id or self.is_simulation_mode:
            return []

        try:
            url = f"https://smartdevicemanagement.googleapis.com/v1/enterprises/{self._project_id}/devices"
            headers = {
                "Authorization": f"Bearer {self._creds.token}",
                "Content-Type": "application/json"
            }

            async with httpx.AsyncClient() as client:
                resp = await client.get(url, headers=headers, timeout=5.0)
                if resp.status_code != 200:
                    logger.warning("google_home_sdm_api_error", status=resp.status_code, body=resp.text)
                    return []
                
                data = resp.json()
                devices = []
                for item in data.get("devices", []):
                    name_raw = item.get("name", "")
                    device_id = name_raw.split("/")[-1] if name_raw else "unknown"
                    device_type_raw = item.get("type", "")
                    device_type = device_type_raw.split(".")[-1].lower() if device_type_raw else "unknown"

                    traits = item.get("traits", {})
                    # Simplify state extraction
                    state = "unknown"
                    if "sdm.devices.traits.DeviceAppearance" in traits:
                        custom_name = traits["sdm.devices.traits.DeviceAppearance"].get("customName", "")
                    else:
                        custom_name = device_type

                    devices.append({
                        "id": f"nest:{device_id}",
                        "name": custom_name,
                        "state": state,
                        "type": device_type,
                        "attributes": traits
                    })
                return devices
        except Exception as e:
            logger.error("google_home_nest_fetch_failed", error=str(e))
            return []

    async def list_devices(self) -> list[dict[str, Any]]:
        """List all Google Home devices (Nest devices + discovered local Cast devices)."""
        if not self._enabled:
            return []

        if self.is_simulation_mode:
            return self._simulated_devices

        # Real mode: Fetch from Nest API and local discovery
        nest_devices = await self.get_nest_devices()
        
        # Local Cast device discovery
        try:
            from jarvis.smart_home.discovery import discover_cast_devices
            cast_devices = await discover_cast_devices()
        except Exception as e:
            logger.warning("google_home_local_discovery_failed", error=str(e))
            cast_devices = []

        return nest_devices + cast_devices
