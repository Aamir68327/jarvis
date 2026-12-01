"""
Tests for JARVIS — Google Home Integration.
"""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from jarvis.config.settings import get_settings
from jarvis.smart_home.google_home import GoogleHomeClient
from jarvis.smart_home.device_manager import DeviceManager
from jarvis.tools.smart_home import list_smart_home_devices, control_smart_home_device, execute_google_home_command


@pytest.mark.asyncio
async def test_google_home_client_simulation_mode() -> None:
    """Test that GoogleHomeClient operates correctly in simulation mode."""
    settings = get_settings()
    
    # Force settings
    settings.google_home.enabled = True
    
    client = GoogleHomeClient()
    assert client.is_enabled is True
    assert client.is_simulation_mode is True
    
    connected = await client.connect()
    assert connected is True
    assert client.is_connected is True
    
    # List devices in simulation mode
    devices = await client.list_devices()
    assert len(devices) > 0
    assert any(d["id"] == "gh:simulated_light_1" for d in devices)
    
    # Send simulated commands
    response = await client.send_command("turn on living room light")
    assert "Simulation" in response
    assert "ON" in response
    
    response = await client.send_command("turn off coffee maker")
    assert "Simulation" in response
    assert "OFF" in response
    
    response = await client.send_command("set thermostat temperature to 24")
    assert "nest" in response or "Thermostat" in response
    
    await client.disconnect()
    assert client.is_connected is False


@pytest.mark.asyncio
async def test_device_manager_merging() -> None:
    """Test that DeviceManager merges HA and Google Home devices."""
    settings = get_settings()
    settings.smart_home.enabled = True
    settings.google_home.enabled = True
    
    dm = DeviceManager()
    
    # Mock HA states
    dm.ha_client.get_states = AsyncMock(return_value=[
        {
            "entity_id": "light.kitchen_ha",
            "state": "on",
            "attributes": {"friendly_name": "Kitchen Light HA"}
        }
    ])
    
    devices = await dm.list_devices()
    assert len(devices) > 0
    
    # Verify HA device is present
    ha_devs = [d for d in devices if d["provider"] == "home_assistant"]
    assert len(ha_devs) == 1
    assert ha_devs[0]["id"] == "light.kitchen_ha"
    
    # Verify Google Home device is present
    gh_devs = [d for d in devices if d["provider"] == "google_home"]
    assert len(gh_devs) > 0
    assert any("simulated_light_1" in d["id"] for d in gh_devs)


@pytest.mark.asyncio
async def test_device_manager_control_routing() -> None:
    """Test that DeviceManager routes controls and translates GH commands."""
    settings = get_settings()
    settings.smart_home.enabled = True
    settings.google_home.enabled = True
    
    dm = DeviceManager()
    
    # Mock HA control
    dm.ha_client.call_service = AsyncMock(return_value=True)
    success = await dm.control_device("light.kitchen", "turn_on", {"brightness": 80})
    assert success is True
    dm.ha_client.call_service.assert_called_once_with(
        domain="light",
        service="turn_on",
        entity_id="light.kitchen",
        data={"brightness": 80}
    )
    
    # Mock Google Home command translation
    dm.gh_client.send_command = AsyncMock(return_value="Command executed on simulated light")
    success = await dm.control_device("gh:simulated_light_1", "turn_on")
    assert success is True
    dm.gh_client.send_command.assert_called_once_with("turn on the Living Room Light (Simulated)")


@pytest.mark.asyncio
async def test_smart_home_tools() -> None:
    """Test the tool wrappers registered with the Reasoner."""
    settings = get_settings()
    settings.google_home.enabled = True
    
    # Test list_smart_home_devices tool
    with patch("jarvis.smart_home.device_manager.DeviceManager.list_devices", new_callable=AsyncMock) as mock_list:
        mock_list.return_value = [
            {"id": "gh:dev_1", "name": "Device 1", "state": "off", "type": "light", "provider": "google_home"}
        ]
        res = await list_smart_home_devices()
        assert "Device 1" in res
        assert "google_home" in res.lower()
        
    # Test control_smart_home_device tool
    with patch("jarvis.smart_home.device_manager.DeviceManager.control_device", new_callable=AsyncMock) as mock_control:
        mock_control.return_value = True
        res = await control_smart_home_device("gh:dev_1", "turn_on")
        assert "Successfully sent command" in res
        
    # Test execute_google_home_command tool
    with patch("jarvis.smart_home.google_home.GoogleHomeClient.connect", new_callable=AsyncMock) as mock_conn, \
         patch("jarvis.smart_home.google_home.GoogleHomeClient.send_command", new_callable=AsyncMock) as mock_cmd:
        mock_conn.return_value = True
        mock_cmd.return_value = "Done"
        res = await execute_google_home_command("turn off the TV")
        assert "Done" in res
