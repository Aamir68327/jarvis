"""
JARVIS — Interruption Handler.

Monitors the microphone while TTS is playing. If the user starts
speaking during TTS playback, immediately stops TTS and captures
the new input for processing.
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

import structlog

from jarvis.core.event_bus import EventType, event_bus
from jarvis.voice.vad import VoiceActivityDetector

if TYPE_CHECKING:
    from jarvis.voice.tts import TextToSpeech

logger = structlog.get_logger(__name__)


class InterruptionHandler:
    """
    Handles user interruptions during TTS playback.

    While JARVIS is speaking, this module monitors the microphone
    for user speech. If speech is detected:
    1. TTS playback is immediately stopped
    2. The user's speech is captured
    3. A VOICE_INTERRUPTED event is emitted with the captured audio
    """

    def __init__(
        self,
        tts: TextToSpeech,
        vad: VoiceActivityDetector,
    ) -> None:
        self._tts = tts
        self._vad = vad
        # Without acoustic echo cancellation, microphone input often contains
        # the assistant's own speaker output. Keep barge-in opt-in so it cannot
        # cut off a normal response.
        self._enabled = False

        # Debounce: ignore brief sounds that might be TTS echo
        self._echo_guard_ms = 800
        self._min_speech_duration_ms = 1200

    async def monitor(self, audio_chunks_queue) -> None:
        """
        Monitor for interruptions while TTS is playing.

        This runs concurrently with TTS playback.

        Args:
            audio_chunks_queue: Queue receiving audio chunks from the stream.
        """
        if not self._enabled:
            return

        # Flush any stale audio chunks accumulated in the queue while LLM was processing
        while not audio_chunks_queue.empty():
            try:
                audio_chunks_queue.get_nowait()
            except Exception:
                break

        start_monitor_time = time.time()
        speech_start_time: float | None = None
        speech_chunks: list[bytes] = []

        while self._tts.is_speaking:
            try:
                # queue.Queue.get is synchronous. Running it directly inside
                # this async loop can monopolize the event loop while audio is
                # continuously available, preventing TTS and its timeouts from
                # progressing.
                audio_bytes = await asyncio.to_thread(
                    audio_chunks_queue.get,
                    True,
                    0.1,
                )

                # Grace period: ignore microphone input during the first 1.0s of TTS output
                if time.time() - start_monitor_time < 1.0:
                    continue

                is_speech = self._vad.process_chunk(audio_bytes)

                if is_speech:
                    if speech_start_time is None:
                        speech_start_time = time.time()
                    speech_chunks.append(audio_bytes)

                    # Check if speech has lasted long enough to be intentional
                    speech_duration_ms = (time.time() - speech_start_time) * 1000

                    if speech_duration_ms >= self._min_speech_duration_ms:
                        # This is a real interruption
                        logger.info(
                            "user_interrupted",
                            speech_duration_ms=round(speech_duration_ms),
                        )

                        # Stop TTS immediately
                        self._tts.stop()

                        # Emit interruption event
                        await event_bus.emit_simple(
                            EventType.VOICE_INTERRUPTED,
                            source="interruption_handler",
                            speech_chunks_count=len(speech_chunks),
                        )

                        return

                else:
                    # Reset if silence detected
                    if speech_start_time is not None:
                        speech_duration_ms = (time.time() - speech_start_time) * 1000
                        if speech_duration_ms < self._echo_guard_ms:
                            # Too short — likely echo, reset
                            speech_start_time = None
                            speech_chunks = []

            except Exception:
                # Queue empty or error — continue monitoring
                await asyncio.sleep(0.05)

    def enable(self) -> None:
        """Enable interruption handling."""
        self._enabled = True

    def disable(self) -> None:
        """Disable interruption handling."""
        self._enabled = False

    @property
    def is_enabled(self) -> bool:
        return self._enabled
