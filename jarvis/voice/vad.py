"""
JARVIS — Voice Activity Detection (VAD).

Uses Silero VAD to detect when the user is speaking vs. silence.
Provides speech start/end detection for triggering and stopping STT.
"""

from __future__ import annotations

import queue
import threading
import time
from typing import Callable

import numpy as np
import structlog

from jarvis.config.constants import STT_SILENCE_TIMEOUT_SEC
from jarvis.config.settings import get_settings
from jarvis.voice.audio_stream import audio_bytes_to_numpy

logger = structlog.get_logger(__name__)


class VoiceActivityDetector:
    """
    Detects speech segments in audio using Silero VAD.

    Provides callbacks for speech start and end events,
    which are used to gate the STT pipeline.
    """

    def __init__(
        self,
        on_speech_start: Callable[[], None] | None = None,
        on_speech_end: Callable[[list[bytes]], None] | None = None,
    ) -> None:
        settings = get_settings()
        self._sample_rate = settings.voice.audio_sample_rate
        self._chunk_size = settings.voice.audio_chunk_size

        self._on_speech_start = on_speech_start
        self._on_speech_end = on_speech_end

        self._model = None
        self._utils = None
        self._is_speaking = False
        self._silence_start: float | None = None
        self._speech_buffer: list[bytes] = []
        self._silence_timeout = STT_SILENCE_TIMEOUT_SEC

        # VAD parameters
        self._speech_threshold = 0.65
        self._min_speech_duration_ms = 250
        self._min_silence_duration_ms = 500
        self._raw_buffer = b""

    async def initialize(self) -> None:
        """Load the Silero VAD model."""
        try:
            import torch

            model, utils = torch.hub.load(
                repo_or_dir="snakers4/silero-vad",
                model="silero_vad",
                trust_repo=True,
            )
            self._model = model
            self._utils = utils

            logger.info("vad_initialized", model="silero_vad")

        except ImportError:
            logger.warning("torch_not_available", note="VAD disabled, using simple energy detection")
        except Exception as e:
            logger.error("vad_init_failed", error=str(e))

    def process_chunk(self, audio_bytes: bytes) -> bool:
        """
        Process an audio chunk and return True if speech is detected.

        Args:
            audio_bytes: Raw audio bytes (int16, mono, 16kHz).

        Returns:
            True if speech is detected in this chunk.
        """
        if self._model is None:
            # Fallback: simple energy-based detection
            return self._energy_vad(audio_bytes)

        try:
            import torch

            # Accumulate bytes in raw buffer
            self._raw_buffer += audio_bytes

            # 512 samples at 16kHz 16-bit mono is 1024 bytes
            chunk_bytes_size = 512 * 2
            is_speech_detected = False

            while len(self._raw_buffer) >= chunk_bytes_size:
                current_chunk = self._raw_buffer[:chunk_bytes_size]
                self._raw_buffer = self._raw_buffer[chunk_bytes_size:]

                audio_np = audio_bytes_to_numpy(current_chunk)
                audio_tensor = torch.from_numpy(audio_np)

                speech_prob = self._model(audio_tensor, self._sample_rate).item()
                is_speech = speech_prob >= self._speech_threshold

                self._handle_speech_state(is_speech, current_chunk)
                if is_speech:
                    is_speech_detected = True

            return is_speech_detected

        except Exception as e:
            logger.error("vad_process_error", error=str(e))
            return self._energy_vad(audio_bytes)

    def _handle_speech_state(self, is_speech: bool, audio_bytes: bytes) -> None:
        """Handle speech state transitions."""
        if is_speech:
            if not self._is_speaking:
                # Speech started
                self._is_speaking = True
                self._silence_start = None
                self._speech_buffer = []
                logger.debug("speech_started")
                if self._on_speech_start:
                    self._on_speech_start()

            # Accumulate speech audio
            self._speech_buffer.append(audio_bytes)

        else:
            if self._is_speaking:
                # Silence during speech — check timeout
                if self._silence_start is None:
                    self._silence_start = time.time()
                    self._speech_buffer.append(audio_bytes)  # Include trailing audio

                elif time.time() - self._silence_start >= self._silence_timeout:
                    # Speech ended (silence timeout reached)
                    self._is_speaking = False
                    logger.debug(
                        "speech_ended",
                        duration_chunks=len(self._speech_buffer),
                    )
                    if self._on_speech_end:
                        self._on_speech_end(list(self._speech_buffer))
                    self._speech_buffer = []
                    self._silence_start = None

                else:
                    # Still within silence tolerance
                    self._speech_buffer.append(audio_bytes)

    def _energy_vad(self, audio_bytes: bytes) -> bool:
        """
        Simple energy-based voice activity detection fallback.

        Uses RMS energy threshold to detect speech.
        """
        audio_np = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32)
        rms = np.sqrt(np.mean(audio_np ** 2))
        # Threshold tuned for typical desktop microphone levels
        return rms > 500

    def reset(self) -> None:
        """Reset VAD state."""
        self._is_speaking = False
        self._silence_start = None
        self._speech_buffer = []
        self._raw_buffer = b""
        if self._model is not None:
            self._model.reset_states()

    @property
    def is_speaking(self) -> bool:
        """Check if user is currently speaking."""
        return self._is_speaking
