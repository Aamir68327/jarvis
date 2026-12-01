"""
JARVIS — Smart Home Local Device Discovery.

Uses Zeroconf (mDNS) to discover Google Cast and Nest devices on the local network.
"""

from __future__ import annotations

import socket
import time
import asyncio
from typing import Any
import structlog
from zeroconf import Zeroconf, ServiceBrowser, ServiceListener

logger = structlog.get_logger(__name__)


class CastListener(ServiceListener):
    """mDNS listener for Google Cast devices."""

    def __init__(self) -> None:
        self.devices: list[dict[str, Any]] = []

    def update_service(self, zf: Zeroconf, service_type: str, name: str) -> None:
        pass

    def add_service(self, zf: Zeroconf, service_type: str, name: str) -> None:
        try:
            info = zf.get_service_info(service_type, name)
            if info:
                addresses = [socket.inet_ntoa(addr) for addr in info.addresses]
                ip = addresses[0] if addresses else "unknown"

                props = {}
                for k, v in info.properties.items():
                    key_str = k.decode("utf-8") if isinstance(k, bytes) else str(k)
                    val_str = v.decode("utf-8") if isinstance(v, bytes) else str(v)
                    props[key_str] = val_str

                # fn = Friendly Name, md = Model Name
                friendly_name = props.get("fn", name.split(".")[0])
                model = props.get("md", "Google Cast Device")
                device_id = props.get("id", name.split(".")[0])

                # Determine a user-friendly device subtype
                dev_type = "speaker"
                if "hub" in model.lower() or "display" in model.lower():
                    dev_type = "display"
                elif "chromecast" in model.lower() or "tv" in model.lower():
                    dev_type = "media_player"

                self.devices.append({
                    "id": f"cast:{device_id}",
                    "name": friendly_name,
                    "state": "online",
                    "type": dev_type,
                    "attributes": {
                        "ip_address": ip,
                        "port": info.port,
                        "model": model,
                        "manufacturer": "Google",
                        "status": "idle",
                        "volume": props.get("vol", "0.5")
                    }
                })
        except Exception as e:
            logger.debug("cast_service_parse_error", error=str(e))

    def remove_service(self, zf: Zeroconf, service_type: str, name: str) -> None:
        pass


def _scan_network() -> list[dict[str, Any]]:
    """Synchronous network scan for Google Cast devices."""
    zeroconf = Zeroconf()
    listener = CastListener()
    browser = ServiceBrowser(zeroconf, "_googlecast._tcp.local.", listener)
    
    # Wait briefly for mDNS queries to resolve
    time.sleep(1.5)
    
    zeroconf.close()
    return listener.devices


async def discover_cast_devices() -> list[dict[str, Any]]:
    """
    Asynchronously discover Google Cast/Home devices on the local network.

    Returns:
        List of discovered device metadata dicts.
    """
    logger.info("google_home_local_discovery_started")
    try:
        loop = asyncio.get_running_loop()
        devices = await loop.run_in_executor(None, _scan_network)
        logger.info("google_home_local_discovery_complete", count=len(devices))
        return devices
    except Exception as e:
        logger.error("google_home_local_discovery_failed", error=str(e))
        return []
