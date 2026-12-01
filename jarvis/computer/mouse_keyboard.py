"""
JARVIS — Mouse & Keyboard Control.

Uses PyAutoGUI for cross-platform automation of mouse movements,
clicks, and keyboard typing.
"""

from __future__ import annotations

import structlog

logger = structlog.get_logger(__name__)


class MouseKeyboardController:
    """Controls the physical mouse and keyboard."""

    def __init__(self) -> None:
        try:
            import pyautogui  # type: ignore[import-untyped]
            # Add a slight delay after every PyAutoGUI call to let UI catch up
            pyautogui.PAUSE = 0.1
            # Failsafe: moving mouse to 0,0 raises exception
            pyautogui.FAILSAFE = True
            self._available = True
        except ImportError:
            self._available = False
            logger.warning("pyautogui_not_available", note="Mouse/Keyboard control disabled")

    def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> bool:
        """Click at specific coordinates."""
        if not self._available:
            return False
            
        try:
            import pyautogui  # type: ignore[import-untyped]
            pyautogui.click(x=x, y=y, button=button, clicks=clicks)
            logger.debug("mouse_clicked", x=x, y=y, button=button, clicks=clicks)
            return True
        except Exception as e:
            logger.error("mouse_click_failed", error=str(e))
            return False

    def type_text(self, text: str, interval: float = 0.05) -> bool:
        """Type text as if using a keyboard."""
        if not self._available:
            return False
            
        try:
            import pyautogui  # type: ignore[import-untyped]
            pyautogui.write(text, interval=interval)
            logger.debug("text_typed", length=len(text))
            return True
        except Exception as e:
            logger.error("type_text_failed", error=str(e))
            return False

    def press_key(self, key: str, modifiers: list[str] | None = None) -> bool:
        """Press a specific key combination (e.g., ctrl+c)."""
        if not self._available:
            return False
            
        try:
            import pyautogui  # type: ignore[import-untyped]
            if modifiers:
                with pyautogui.hold(modifiers[0]): # Simplification for 1 modifier
                    pyautogui.press(key)
            else:
                pyautogui.press(key)
            logger.debug("key_pressed", key=key, modifiers=modifiers)
            return True
        except Exception as e:
            logger.error("press_key_failed", error=str(e))
            return False

    def scroll(self, amount: int) -> bool:
        """Scroll the mouse wheel."""
        if not self._available:
            return False
            
        try:
            import pyautogui  # type: ignore[import-untyped]
            pyautogui.scroll(amount)
            return True
        except Exception as e:
            logger.error("scroll_failed", error=str(e))
            return False
