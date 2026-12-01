"""
JARVIS — Computer Control Package.

Provides controllers for mouse, keyboard, apps, and browser interactions.
"""

from __future__ import annotations

import asyncio
from typing import Any
import structlog

from jarvis.computer.mouse_keyboard import MouseKeyboardController
from jarvis.computer.app_manager import AppManager

logger = structlog.get_logger(__name__)


class MouseControllerWrapper:
    """Wraps MouseKeyboardController to only expose mouse click as async, matching gateway expectations."""

    def __init__(self, controller: MouseKeyboardController) -> None:
        self._controller = controller

    async def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> bool:
        """Click at specific coordinates asynchronously."""
        return await asyncio.to_thread(self._controller.click, x, y, button, clicks)


class KeyboardControllerWrapper:
    """Wraps MouseKeyboardController to only expose keyboard actions as async, matching gateway expectations."""

    def __init__(self, controller: MouseKeyboardController) -> None:
        self._controller = controller

    async def type_text(self, text: str, interval: float = 0.05) -> bool:
        """Type text as if using a physical keyboard asynchronously."""
        return await asyncio.to_thread(self._controller.type_text, text, interval)

    async def hotkey(self, *keys: str) -> bool:
        """Press a key combination asynchronously."""
        def _run() -> bool:
            try:
                import pyautogui  # type: ignore[import-untyped]
                pyautogui.hotkey(*keys)
                logger.debug("keyboard_hotkey_pressed", keys=keys)
                return True
            except Exception as e:
                logger.error("keyboard_hotkey_failed", keys=keys, error=str(e))
                # Fallback to press_key if hotkey fails
                if len(keys) > 1:
                    return self._controller.press_key(keys[-1], list(keys[:-1]))
                elif len(keys) == 1:
                    return self._controller.press_key(keys[0])
                return False

        return await asyncio.to_thread(_run)


class AppLauncherWrapper:
    """Wraps AppManager to expose launch as async, matching gateway expectations."""

    def __init__(self, manager: AppManager) -> None:
        self._manager = manager

    async def launch(self, app_path_or_name: str, args: list[str] | None = None) -> bool:
        """Launch an application detached asynchronously."""
        return await asyncio.to_thread(self._manager.launch_app, app_path_or_name, args)

    async def terminate(self, app_name: str) -> bool:
        """Close an application asynchronously."""
        return await asyncio.to_thread(self._manager.terminate_app, app_name)


# Singletons
_controller = MouseKeyboardController()
_app_manager = AppManager()

mouse = MouseControllerWrapper(_controller)
keyboard = KeyboardControllerWrapper(_controller)
app_launcher = AppLauncherWrapper(_app_manager)
