"""
JARVIS — Vision Operations Tools.

Tools for capturing screenshots, analyzing screen scenes, camera capture,
and extracting text via OCR.
"""

from __future__ import annotations

import os
from pathlib import Path
import structlog
from typing import Any

from jarvis.tools.registry import register_tool
from jarvis.vision.screen_capture import ScreenCapture
from jarvis.vision.camera import CameraCapture
from jarvis.vision.ocr import OCR
from jarvis.vision.scene_describer import describe_scene
from jarvis.vision.analyzer import VisualAnalyzer

logger = structlog.get_logger(__name__)


@register_tool(
    name="capture_screen",
    description="Capture a screenshot of the computer screen and save it to disk.",
    parameters={
        "type": "object",
        "properties": {
            "save_path": {
                "type": "string",
                "description": "Optional file path to save screenshot image. Defaults to standard screenshots folder.",
                "default": ""
            }
        }
    }
)
async def capture_screen(save_path: str = "") -> str:
    """Capture a screenshot of the computer screen."""
    sc = ScreenCapture()
    await sc.initialize()
    
    if not save_path:
        out_dir = Path.home() / "Pictures" / "Screenshots"
        out_dir.mkdir(parents=True, exist_ok=True)
        import time
        save_path = str(out_dir / f"screenshot_{int(time.time())}.jpg")

    success = sc.save_screenshot(save_path)
    sc.shutdown()

    if success:
        return f"Successfully captured screen and saved to: {save_path}"
    return "Failed to capture screen image."


@register_tool(
    name="describe_screen",
    description="Capture the current screen and describe what is displayed, answer visual questions, or analyze UI.",
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Question or prompt for visual analysis (e.g. 'Describe what is on the screen').",
                "default": "Describe what is on the screen."
            }
        }
    }
)
async def describe_screen(query: str = "Describe what is on the screen.") -> str:
    """Describe what is currently on the screen."""
    analyzer = VisualAnalyzer()
    res = await analyzer.describe_screen(query=query)
    if res and not res.startswith("Error") and not res.startswith("Vision analysis requires"):
        return res

    # Fallback to OCR text extraction if Vision LLM is not active
    sc = ScreenCapture()
    await sc.initialize()
    img_np = sc.capture_screen()
    sc.shutdown()

    if img_np is not None:
        ocr_engine = OCR()
        await ocr_engine.initialize()
        extracted = ocr_engine.extract_text(img_np)
        if extracted:
            return f"Screen Text (extracted via OCR):\n\n{extracted}"

    return res or "Could not analyze screen contents."


@register_tool(
    name="describe_camera",
    description="Capture a frame from the webcam and describe what the camera sees (objects, user, room).",
    parameters={
        "type": "object",
        "properties": {}
    }
)
async def describe_camera() -> str:
    """Describe what the webcam sees."""
    return await describe_scene(source="camera")


@register_tool(
    name="read_screen_text",
    description="Extract all visible text on the current computer screen using Optical Character Recognition (OCR).",
    parameters={
        "type": "object",
        "properties": {}
    }
)
async def read_screen_text() -> str:
    """Extract text from screen using OCR."""
    sc = ScreenCapture()
    await sc.initialize()
    img_np = sc.capture_screen()
    sc.shutdown()

    if img_np is None:
        return "Failed to capture screen for OCR."

    ocr_engine = OCR()
    await ocr_engine.initialize()
    text = ocr_engine.extract_text(img_np)
    
    if text:
        return f"Extracted Text from Screen:\n\n{text}"
    return "No text could be extracted from the current screen."


@register_tool(
    name="capture_camera",
    description="Capture a photo from the webcam and save it to disk.",
    parameters={
        "type": "object",
        "properties": {
            "save_path": {
                "type": "string",
                "description": "Optional file path to save camera photo.",
                "default": ""
            }
        }
    }
)
async def capture_camera(save_path: str = "") -> str:
    """Capture a photo from the webcam."""
    camera = CameraCapture()
    await camera.initialize()
    frame = camera.capture_image()

    if frame is None:
        return "Failed to capture photo from webcam. Check camera permissions or connection."

    import cv2
    import time
    if not save_path:
        out_dir = Path.home() / "Pictures" / "JARVIS_Camera"
        out_dir.mkdir(parents=True, exist_ok=True)
        save_path = str(out_dir / f"photo_{int(time.time())}.jpg")

    cv2.imwrite(save_path, frame)
    return f"Successfully captured camera photo and saved to: {save_path}"
