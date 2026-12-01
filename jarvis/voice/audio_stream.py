"""
JARVIS — Audio Stream Manager.

Manages PyAudio streams for microphone input. Provides a continuously
running audio pipeline that feeds wake word detection, VAD, and STT.
"""

from __future__ import annotations

import asyncio
import threading
import queue
from typing import Callable

import numpy as np
import structlog

from jarvis.config.settings import get_settings
from jarvis.config.constants import AUDIO_FORMAT_WIDTH, AUDIO_SAMPLE_RATE

logger = structlog.get_logger(__name__)


class AudioStreamManager:
    """
    Manages microphone audio capture in a background thread.

    Audio is captured continuously and distributed to registered
    consumers (wake word detector, VAD, STT) via thread-safe queues.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._sample_rate = settings.voice.audio_sample_rate
        self._channels = settings.voice.audio_channels
        self._chunk_size = settings.voice.audio_chunk_size
        self._format_width = AUDIO_FORMAT_WIDTH

        self._stream = None
        self._audio = None
        self._thread: threading.Thread | None = None
        self._running = False

        # Consumer queues — each consumer gets its own queue
        self._consumers: dict[str, queue.Queue[bytes]] = {}
        self._lock = threading.Lock()

    async def initialize(self) -> None:
        """Initialize the audio system and start capture."""
        try:
            import pyaudio

            self._audio = pyaudio.PyAudio()

            # Find the default input device
            default_device = self._audio.get_default_input_device_info()
            logger.info(
                "audio_device_found",
                name=default_device.get("name", "Unknown"),
                sample_rate=int(default_device.get("defaultSampleRate", 0)),
                channels=int(default_device.get("maxInputChannels", 0)),
            )

            # Start capture thread
            self._running = True
            self._thread = threading.Thread(
                target=self._capture_loop,
                daemon=True,
                name="jarvis-audio-capture",
            )
            self._thread.start()

            logger.info(
                "audio_stream_initialized",
                sample_rate=self._sample_rate,
                channels=self._channels,
                chunk_size=self._chunk_size,
            )

        except ImportError:
            logger.warning("pyaudio_not_available", note="Voice features disabled")
            raise
        except Exception as e:
            logger.error("audio_init_failed", error=str(e))
            raise

    def register_consumer(self, name: str, max_queue_size: int = 100) -> queue.Queue[bytes]:
        """
        Register an audio consumer.

        Args:
            name: Consumer name (e.g., 'wake_word', 'vad', 'stt').
            max_queue_size: Maximum items in the queue before dropping.

        Returns:
            Thread-safe queue that receives raw audio chunks.
        """
        with self._lock:
            q: queue.Queue[bytes] = queue.Queue(maxsize=max_queue_size)
            self._consumers[name] = q
            logger.info("audio_consumer_registered", consumer=name)
            return q

    def unregister_consumer(self, name: str) -> None:
        """Remove an audio consumer."""
        with self._lock:
            self._consumers.pop(name, None)
            logger.info("audio_consumer_unregistered", consumer=name)

    def _capture_loop(self) -> None:
        """Continuously capture audio and distribute to consumers."""
        import pyaudio

        try:
            self._stream = self._audio.open(
                format=pyaudio.paInt16,
                channels=self._channels,
                rate=self._sample_rate,
                input=True,
                frames_per_buffer=self._chunk_size,
            )

            logger.info("audio_capture_started")

            while self._running:
                try:
                    # Read audio chunk
                    data = self._stream.read(
                        self._chunk_size,
                        exception_on_overflow=False,
                    )

                    # Distribute to all consumers
                    with self._lock:
                        for name, consumer_queue in self._consumers.items():
                            try:
                                consumer_queue.put_nowait(data)
                            except queue.Full:
                                # Drop oldest if queue is full
                                try:
                                    consumer_queue.get_nowait()
                                    consumer_queue.put_nowait(data)
                                except queue.Empty:
                                    pass

                except OSError as e:
                    if self._running:
                        logger.error("audio_read_error", error=str(e))
                        break

        except Exception as e:
            logger.error("audio_capture_error", error=str(e))
        finally:
            self._cleanup_stream()

    def _cleanup_stream(self) -> None:
        """Clean up audio resources."""
        if self._stream:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    async def shutdown(self) -> None:
        """Stop audio capture and release resources."""
        self._running = False

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

        self._cleanup_stream()

        if self._audio:
            self._audio.terminate()
            self._audio = None

        self._consumers.clear()
        logger.info("audio_stream_shutdown")

    @property
    def is_running(self) -> bool:
        """Check if audio capture is active."""
        return self._running and self._thread is not None and self._thread.is_alive()

    def list_devices(self) -> list[dict]:
        """List available audio input devices."""
        if not self._audio:
            return []

        devices = []
        for i in range(self._audio.get_device_count()):
            info = self._audio.get_device_info_by_index(i)
            if info.get("maxInputChannels", 0) > 0:
                devices.append({
                    "index": i,
                    "name": info.get("name", "Unknown"),
                    "sample_rate": int(info.get("defaultSampleRate", 0)),
                    "channels": int(info.get("maxInputChannels", 0)),
                })
        return devices


def audio_bytes_to_numpy(audio_bytes: bytes, sample_rate: int = 16000) -> np.ndarray:
    """Convert raw audio bytes (int16) to float32 numpy array normalized to [-1, 1]."""
    audio_np = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32)
    audio_np /= 32768.0  # Normalize int16 to [-1, 1]
    return audio_np
