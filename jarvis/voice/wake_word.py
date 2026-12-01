"""
JARVIS — Wake Word Detection.

Uses openWakeWord to continuously listen for the "Jarvis" wake word.
Runs in a background thread processing audio chunks from the stream manager.
When detected, emits a VOICE_WAKE event to trigger the STT pipeline.
"""

from __future__ import annotations

import asyncio
import queue
import threading
import time
from typing import TYPE_CHECKING

import numpy as np
import structlog

from jarvis.config.constants import WAKE_WORD_COOLDOWN_SEC
from jarvis.config.settings import get_settings
from jarvis.core.event_bus import EventType, event_bus
from jarvis.voice.audio_stream import audio_bytes_to_numpy

if TYPE_CHECKING:
    from jarvis.voice.audio_stream import AudioStreamManager

logger = structlog.get_logger(__name__)


class WakeWordDetector:
    """
    Continuously monitors audio for the "Jarvis" wake word.

    Uses openWakeWord for lightweight, always-on detection.
    When the wake word is detected with sufficient confidence,
    emits an event to activate the STT pipeline.
    """

    def __init__(self, audio_manager: AudioStreamManager) -> None:
        settings = get_settings()
        self._audio_manager = audio_manager
        self._wake_word = settings.voice.wake_word
        self._threshold = settings.voice.wake_word_threshold
        self._sample_rate = settings.voice.audio_sample_rate
        self._chunk_size = settings.voice.audio_chunk_size

        self._model = None
        self._audio_queue: queue.Queue[bytes] | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._last_detection_time = 0.0
        self._active = True  # Can be toggled to pause detection
        self._loop: asyncio.AbstractEventLoop | None = None

    async def initialize(self) -> None:
        """Load the wake word model and start detection."""
        self._loop = asyncio.get_running_loop()
        try:
            import openwakeword
            from openwakeword.model import Model

            # Normalize settings wake word to openwakeword model name
            raw_wake = (self._wake_word or "jarvis").strip().lower()

            if "jarvis" in raw_wake:
                model_name = "hey_jarvis"
            elif "alexa" in raw_wake:
                model_name = "alexa"
            elif "mycroft" in raw_wake:
                model_name = "hey_mycroft"
            elif "rhasspy" in raw_wake:
                model_name = "hey_rhasspy"
            else:
                import os
                if os.path.exists(raw_wake) and raw_wake.endswith(".onnx"):
                    model_name = raw_wake
                else:
                    logger.warning(
                        "unknown_wake_word_fallback",
                        specified=self._wake_word,
                        using="hey_jarvis"
                    )
                    model_name = "hey_jarvis"

            self._model = Model(
                wakeword_models=[model_name],
                inference_framework="onnx",
            )

            # Register as audio consumer
            self._audio_queue = self._audio_manager.register_consumer(
                "wake_word", max_queue_size=50
            )

            # Start detection thread
            self._running = True
            self._thread = threading.Thread(
                target=self._detection_loop,
                daemon=True,
                name="jarvis-wake-word",
            )
            self._thread.start()

            logger.info(
                "wake_word_detector_initialized",
                wake_word=self._wake_word,
                threshold=self._threshold,
            )

        except ImportError:
            logger.warning("openwakeword_not_available", note="Wake word detection disabled")
        except Exception as e:
            logger.error("wake_word_init_failed", error=str(e))

    def _detection_loop(self) -> None:
        """Process audio chunks and detect wake word."""
        logger.info("wake_word_detection_started")

        # Accumulation buffer for float32 samples
        audio_buffer = np.zeros(0, dtype=np.int16)

        while self._running:
            try:
                # Get audio chunk (blocks with timeout)
                audio_bytes = self._audio_queue.get(timeout=1.0)

                if not self._active:
                    continue

                # Convert to int16 numpy array (openwakeword expects raw int16)
                audio_int16 = np.frombuffer(audio_bytes, dtype=np.int16)

                # Check for silence (all zeros), which indicates a muted or blocked microphone
                if np.max(np.abs(audio_int16)) == 0:
                    self._silent_chunks_count = getattr(self, "_silent_chunks_count", 0) + 1
                    if self._silent_chunks_count % 100 == 0:
                        logger.warning(
                            "silence_detected",
                            note="Microphone stream is delivering all zeros. Please check Windows privacy settings or microphone mute state."
                        )
                else:
                    self._silent_chunks_count = 0

                audio_buffer = np.concatenate((audio_buffer, audio_int16))

                # Process in chunks of 1280 samples (expected by openwakeword)
                while len(audio_buffer) >= 1280:
                    chunk_to_predict = audio_buffer[:1280]
                    audio_buffer = audio_buffer[1280:]

                    # Run prediction
                    predictions = self._model.predict(chunk_to_predict)

                    # Check all model predictions
                    for model_name, score in predictions.items():
                        if score >= 0.2:
                            logger.info(
                                "wake_word_candidate",
                                model=model_name,
                                score=round(score, 3),
                                threshold=self._threshold,
                            )

                        if score >= self._threshold:
                            current_time = time.time()

                            # Cooldown to prevent rapid re-triggers
                            if current_time - self._last_detection_time < WAKE_WORD_COOLDOWN_SEC:
                                continue

                            self._last_detection_time = current_time
                            logger.info(
                                "wake_word_detected",
                                model=model_name,
                                confidence=round(score, 3),
                            )

                            # Emit event (fire-and-forget from thread)
                            if self._loop:
                                asyncio.run_coroutine_threadsafe(
                                    event_bus.emit_simple(
                                        EventType.VOICE_WAKE,
                                        source="wake_word",
                                        confidence=score,
                                        model=model_name,
                                    ),
                                    self._loop,
                                )

                            # Reset the model after detection
                            self._model.reset()

            except queue.Empty:
                continue
            except Exception as e:
                logger.error("wake_word_detection_error", error=str(e))
                time.sleep(0.1)

    def pause(self) -> None:
        """Temporarily pause wake word detection (e.g., while TTS is playing)."""
        self._active = False
        logger.debug("wake_word_paused")

    def resume(self) -> None:
        """Resume wake word detection."""
        self._active = True
        if self._model:
            self._model.reset()
        logger.debug("wake_word_resumed")

    async def shutdown(self) -> None:
        """Stop detection and clean up resources."""
        self._running = False

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

        if self._audio_queue:
            self._audio_manager.unregister_consumer("wake_word")

        logger.info("wake_word_detector_shutdown")

    @property
    def is_active(self) -> bool:
        """Check if wake word detection is active."""
        return self._running and self._active
