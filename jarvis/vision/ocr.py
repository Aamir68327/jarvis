"""
JARVIS — Optical Character Recognition (OCR).

Extracts text from images using Tesseract or easyocr.
Used for reading screen contents when native APIs fail or for reading real-world objects.
"""

from __future__ import annotations

import structlog
import numpy as np
from typing import TypedDict

logger = structlog.get_logger(__name__)


class TextBox(TypedDict):
    text: str
    box: dict[str, int]
    confidence: float


class OCR:
    """Optical Character Recognition engine."""

    def __init__(self) -> None:
        self._reader = None
        self._engine = "tesseract"

    async def initialize(self) -> None:
        """Initialize the OCR engine."""
        try:
            import pytesseract
            pytesseract.get_tesseract_version()
            self._engine = "tesseract"
            logger.info("ocr_initialized", engine="tesseract")
        except Exception:
            try:
                import easyocr
                self._reader = easyocr.Reader(['en'], gpu=False, verbose=False)
                self._engine = "easyocr"
                logger.info("ocr_initialized", engine="easyocr")
            except ImportError:
                logger.warning("ocr_not_available", note="Neither tesseract nor easyocr found")

    def extract_text(self, image_np: np.ndarray) -> str:
        """
        Extract text from an image.

        Args:
            image_np: Image as a numpy array (BGR from OpenCV).

        Returns:
            Extracted text string.
        """
        if self._engine == "tesseract":
            try:
                import pytesseract
                import cv2
                rgb_img = cv2.cvtColor(image_np, cv2.COLOR_BGR2RGB)
                return pytesseract.image_to_string(rgb_img).strip()
            except Exception as e:
                logger.error("tesseract_ocr_failed", error=str(e))
                return ""

        elif self._engine == "easyocr" and self._reader:
            try:
                results = self._reader.readtext(image_np)
                text = " ".join([res[1] for res in results])
                return text.strip()
            except Exception as e:
                logger.error("easyocr_failed", error=str(e))
                return ""

        return ""

    def get_text_with_boxes(self, image_np: np.ndarray) -> list[TextBox]:
        """
        Extract text and bounding boxes (useful for clicking elements).
        """
        results: list[TextBox] = []

        if self._engine == "tesseract":
            try:
                import pytesseract
                import cv2
                from pytesseract import Output

                rgb_img = cv2.cvtColor(image_np, cv2.COLOR_BGR2RGB)
                data = pytesseract.image_to_data(rgb_img, output_type=Output.DICT)

                n_boxes = len(data['level'])
                for i in range(n_boxes):
                    text = data['text'][i].strip()
                    if text:
                        results.append(TextBox(
                            text=text,
                            box={
                                "x": data['left'][i],
                                "y": data['top'][i],
                                "w": data['width'][i],
                                "h": data['height'][i],
                            },
                            confidence=float(data['conf'][i]),
                        ))
            except Exception as e:
                logger.error("tesseract_boxes_failed", error=str(e))

        elif self._engine == "easyocr" and self._reader:
            try:
                ocr_results = self._reader.readtext(image_np)
                for res in ocr_results:
                    box, text, conf = res
                    tl = box[0]
                    br = box[2]
                    results.append(TextBox(
                        text=text,
                        box={
                            "x": int(tl[0]),
                            "y": int(tl[1]),
                            "w": int(br[0] - tl[0]),
                            "h": int(br[1] - tl[1]),
                        },
                        confidence=float(conf),
                    ))
            except Exception as e:
                logger.error("easyocr_boxes_failed", error=str(e))

        return results