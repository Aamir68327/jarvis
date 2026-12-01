"""
JARVIS — Visual Analyzer.

Combines screen/camera capture with LLM Vision to describe scenes,
analyze UI elements, and answer questions about what JARVIS sees.
"""

from __future__ import annotations

import structlog

logger = structlog.get_logger(__name__)


class VisualAnalyzer:
    """Analyzes images using Vision-capable LLMs."""

    def __init__(self) -> None:
        pass

    async def describe_screen(self, query: str = "Describe what is on the screen.") -> str:
        """
        Capture the screen and send it to the LLM for description.
        """
        from jarvis.vision.screen_capture import ScreenCapture
        from jarvis.intelligence.llm_provider import LLMProvider
        from jarvis.config.settings import get_settings

        settings = get_settings()
        if not settings.llm.ollama_enabled:
            return "Vision analysis requires a vision-capable LLM enabled in settings."

        sc = ScreenCapture()
        await sc.initialize()
        b64_img = sc.capture_screen_base64()
        sc.shutdown()

        if not b64_img:
            return "Failed to capture the screen."

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": query},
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
            logger.error("visual_analysis_failed", error=str(e))
            return f"Error analyzing the screen: {str(e)}"

    async def find_ui_element(self, element_description: str) -> dict | None:
        """
        Find a specific UI element on the screen and return its coordinates.
        This would typically use a specialized UI detection model or 
        a vision LLM instructed to output coordinates.
        """
        # In a full implementation, we might use Set-of-Mark prompting
        # where we overlay a grid or bounding boxes on the image before sending to LLM.
        logger.warning("find_ui_element_stub", element=element_description)
        return None
