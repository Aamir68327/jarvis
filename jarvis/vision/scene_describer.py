"""
JARVIS — Scene Describer.

Coordinates screen and camera captures with LLM Vision to describe what JARVIS "sees".
"""

from __future__ import annotations

import structlog

logger = structlog.get_logger(__name__)


async def describe_scene(source: str = "screen") -> str:
    """
    Capture and describe the screen or webcam image using LLM Vision.

    Args:
        source: Either "screen" or "camera".

    Returns:
        Description of the scene.
    """
    logger.info("describe_scene_started", source=source)
    
    if source == "screen":
        from jarvis.vision.analyzer import VisualAnalyzer
        analyzer = VisualAnalyzer()
        return await analyzer.describe_screen()
        
    elif source == "camera":
        from jarvis.vision.camera import CameraCapture
        from jarvis.intelligence.llm_provider import LLMProvider
        from jarvis.config.settings import get_settings

        settings = get_settings()
        if not settings.llm.ollama_enabled:
            return "Vision analysis requires a vision-capable LLM enabled in settings."

        camera = CameraCapture(camera_index=settings.vision.camera_index)
        await camera.initialize()
        b64_img = camera.capture_base64()
        
        if not b64_img:
            return "Failed to capture image from the camera."

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Describe what you see in this camera image."},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{b64_img}",
                            "detail": "high"
                        }
                    }
                ]
            }
        ]

        try:
            llm = LLMProvider()
            await llm.initialize()
            response = await llm.generate(messages=messages)
            return response.content
        except Exception as e:
            logger.error("camera_vision_analysis_failed", error=str(e))
            return f"Error analyzing the camera feed: {str(e)}"
            
    else:
        return f"Unknown vision source: {source}"
