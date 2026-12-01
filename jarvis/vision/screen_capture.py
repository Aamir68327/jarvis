"""
JARVIS — Screen Capture.

Handles capturing screenshots of the primary monitor or specific windows.
Uses mss for fast, cross-platform screen capture.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import numpy as np
import structlog

logger = structlog.get_logger(__name__)


class ScreenCapture:
    """Captures the computer screen for visual analysis."""

    def __init__(self) -> None:
        self._sct = None

    async def initialize(self) -> None:
        """Initialize the screen capture engine."""
        try:
            import mss
            self._sct = mss.mss()
            logger.info("screen_capture_initialized")
        except ImportError:
            logger.warning("mss_not_available", note="Screen capture disabled")
        except Exception as e:
            logger.error("screen_capture_init_failed", error=str(e))

    def capture_screen(self) -> np.ndarray | None:
        """
        Capture the primary monitor as a BGR numpy array (OpenCV format).
        
        Returns:
            Numpy array of the screen image, or None if failed.
        """
        if not self._sct:
            return None

        try:
            # Monitor 1 is usually the primary monitor
            monitor = self._sct.monitors[1]
            sct_img = self._sct.grab(monitor)
            
            # Convert to numpy array
            img_np = np.array(sct_img)
            
            # Drop the alpha channel (BGRA -> BGR)
            return img_np[:, :, :3]
            
        except Exception as e:
            logger.error("capture_screen_failed", error=str(e))
            return None

    def capture_screen_base64(self, quality: int = 80) -> str | None:
        """
        Capture the screen and encode as JPEG base64 (for LLM Vision).
        
        Args:
            quality: JPEG quality (0-100).
            
        Returns:
            Base64 string of the image.
        """
        import base64
        import cv2

        img_np = self.capture_screen()
        if img_np is None:
            return None

        try:
            # Encode as JPEG
            success, encoded_img = cv2.imencode('.jpg', img_np, [cv2.IMWRITE_JPEG_QUALITY, quality])
            if not success:
                return None
                
            # Convert to base64
            b64_string = base64.b64encode(encoded_img.tobytes()).decode('utf-8')
            return b64_string
            
        except Exception as e:
            logger.error("encode_screen_failed", error=str(e))
            return None

    def save_screenshot(self, filepath: str | Path) -> bool:
        """Save the current screen to a file."""
        import cv2
        
        img_np = self.capture_screen()
        if img_np is None:
            return False
            
        try:
            path = str(filepath)
            cv2.imwrite(path, img_np)
            logger.debug("screenshot_saved", path=path)
            return True
        except Exception as e:
            logger.error("save_screenshot_failed", error=str(e))
            return False

    def shutdown(self) -> None:
        """Release resources."""
        if self._sct:
            self._sct.close()
            self._sct = None
