"""
JARVIS — Camera Capture.

Handles accessing the webcam to capture images for visual analysis.
Useful when JARVIS needs to "see" the user or the physical environment.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import structlog

logger = structlog.get_logger(__name__)


class CameraCapture:
    """Captures images from the webcam."""

    def __init__(self, camera_index: int = 0) -> None:
        self._camera_index = camera_index
        self._cap = None

    async def initialize(self) -> None:
        """Test camera access but don't hold the device open."""
        try:
            import cv2
            
            # Just test if we can open it
            cap = cv2.VideoCapture(self._camera_index)
            if not cap.isOpened():
                logger.warning("camera_not_available", index=self._camera_index)
                return
                
            cap.release()
            logger.info("camera_initialized", index=self._camera_index)
            
        except ImportError:
            logger.warning("cv2_not_available", note="Camera capture disabled")
        except Exception as e:
            logger.error("camera_init_failed", error=str(e))

    def capture_image(self) -> np.ndarray | None:
        """
        Capture a single frame from the webcam.
        
        We open and close the camera for each capture to avoid 
        keeping the "camera on" light illuminated constantly.
        
        Returns:
            Numpy array of the image (BGR), or None.
        """
        try:
            import cv2
            
            cap = cv2.VideoCapture(self._camera_index)
            if not cap.isOpened():
                return None
                
            # Read a few frames to let auto-exposure adjust
            for _ in range(5):
                cap.read()
                
            ret, frame = cap.read()
            cap.release()
            
            if not ret:
                return None
                
            return frame
            
        except Exception as e:
            logger.error("camera_capture_failed", error=str(e))
            return None

    def capture_base64(self, quality: int = 80) -> str | None:
        """
        Capture webcam and encode as JPEG base64.
        """
        import base64
        import cv2

        frame = self.capture_image()
        if frame is None:
            return None

        try:
            success, encoded_img = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
            if not success:
                return None
                
            return base64.b64encode(encoded_img.tobytes()).decode('utf-8')
            
        except Exception as e:
            logger.error("encode_camera_failed", error=str(e))
            return None
