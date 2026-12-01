"""
JARVIS — Speech-to-Text Engine.

Uses faster-whisper (CTranslate2) for high-performance local STT,
with OpenAI Whisper API as an optional high-accuracy fallback.
"""

from __future__ import annotations

import asyncio
import io
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np
import structlog

from jarvis.config.constants import STT_MAX_RECORDING_SEC, STT_MIN_AUDIO_SEC
from jarvis.config.settings import get_settings
from jarvis.core.event_bus import EventType, event_bus

logger = structlog.get_logger(__name__)


class SpeechToText:
    """
    Converts audio to text using faster-whisper.

    Supports both batch mode (full recording) and streaming mode
    (partial results as audio comes in).
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._model_size = settings.voice.stt_model
        self._device = settings.voice.stt_device
        self._compute_type = settings.voice.stt_compute_type
        self._sample_rate = settings.voice.audio_sample_rate

        self._model = None


        # Track usage
        self._total_transcriptions = 0
        self._total_audio_seconds = 0.0

    async def initialize(self) -> None:
        """Load the Whisper model."""
        try:
            from faster_whisper import WhisperModel

            # Determine device
            device = self._device
            if device == "auto":
                try:
                    import torch
                    device = "cuda" if torch.cuda.is_available() else "cpu"
                except ImportError:
                    device = "cpu"

            self._model = WhisperModel(
                self._model_size,
                device=device,
                compute_type=self._compute_type,
            )

            logger.info(
                "stt_initialized",
                model=self._model_size,
                device=device,
                compute_type=self._compute_type,
            )

        except ImportError:
            logger.warning("faster_whisper_not_available", note="STT model unavailable")

    async def transcribe(
        self,
        audio_chunks: list[bytes],
        language: str | None = None,
    ) -> str:
        """
        Transcribe audio chunks to text using local faster-whisper.

        Args:
            audio_chunks: List of raw audio bytes (int16, mono, 16kHz).
            language: Optional language code (e.g., 'en', 'es').

        Returns:
            Transcribed text string.
        """
        if not audio_chunks:
            return ""

        # Combine chunks into single audio array
        audio_data = b"".join(audio_chunks)
        audio_np = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0

        # Check minimum duration
        duration = len(audio_np) / self._sample_rate
        if duration < STT_MIN_AUDIO_SEC:
            logger.debug("stt_audio_too_short", duration=round(duration, 2))
            return ""

        # Cap at maximum duration
        max_samples = int(STT_MAX_RECORDING_SEC * self._sample_rate)
        if len(audio_np) > max_samples:
            audio_np = audio_np[:max_samples]
            duration = STT_MAX_RECORDING_SEC

        logger.debug("stt_transcribing", duration=round(duration, 2))
        start_time = time.time()

        if self._model is not None:
            text = await self._transcribe_local(audio_np, language)
        else:
            logger.error("stt_no_engine_available")
            return ""

        elapsed = time.time() - start_time
        self._total_transcriptions += 1
        self._total_audio_seconds += duration

        logger.info(
            "stt_transcribed",
            text=text[:100] + "..." if len(text) > 100 else text,
            duration=round(duration, 2),
            latency=round(elapsed, 3),
            engine="local",
        )

        # Emit transcript event
        await event_bus.emit_simple(
            EventType.VOICE_TRANSCRIPT,
            source="stt",
            text=text,
            duration=duration,
            final=True,
        )

        return text

    async def _transcribe_local(
        self,
        audio_np: np.ndarray,
        language: str | None = None,
    ) -> str:
        """Transcribe using local faster-whisper model."""
        loop = asyncio.get_event_loop()

        def _run():
            segments, info = self._model.transcribe(
                audio_np,
                language=language,
                beam_size=5,
                initial_prompt=(
                    "The speaker may mix English with Hindi, Gujarati, and Marathi "
                    "in Roman script. Preserve words such as YouTube, kholne, and keri."
                ),
                vad_filter=True,
                vad_parameters=dict(
                    min_silence_duration_ms=500,
                    speech_pad_ms=200,
                ),
            )
            # Collect all segments
            text_parts = []
            for segment in segments:
                text_parts.append(segment.text.strip())
            return " ".join(text_parts)

        return await loop.run_in_executor(None, _run)

    @property
    def stats(self) -> dict[str, Any]:
        """Get transcription statistics."""
        return {
            "total_transcriptions": self._total_transcriptions,
            "total_audio_seconds": round(self._total_audio_seconds, 1),
            "engine": "local" if self._model else "none",
            "model": self._model_size,
        }

