"""
JARVIS — Text-to-Speech Engine.

Uses Piper TTS for fast, local speech synthesis with emotional voice modes.
Supports sentence-level streaming for low-latency responses.
"""

from __future__ import annotations

import asyncio
import io
import queue
import re
import threading
import time
from typing import Any

import numpy as np
import structlog

from jarvis.config.constants import TTS_MAX_CHARS, TTS_SENTENCE_PAUSE_MS
from jarvis.config.settings import get_settings
from jarvis.core.event_bus import EventType, event_bus

logger = structlog.get_logger(__name__)

# Sentence boundary regex
SENTENCE_SPLIT_RE = re.compile(r'(?<=[.!?])\s+')

# Max characters per sentence to synthesize (prevents Piper from hanging on long text)
_MAX_SENTENCE_CHARS = 300
# Timeout for synthesizing a single sentence (seconds)
_SENTENCE_SYNTH_TIMEOUT = 15.0


def _clean_text_for_speech(text: str) -> str:
    """Strip non-speakable content and normalize unicode punctuation from LLM responses before TTS."""
    import unicodedata

    # Normalize smart quotes, apostrophes, and dashes to standard ASCII equivalents
    text = text.replace("’", "'").replace("‘", "'")
    text = text.replace("“", '"').replace("”", '"')
    text = text.replace("—", ", ").replace("–", "-")
    text = text.replace("…", "...")

    # Strip combining diacritic marks (e.g. U+0329 ̩) that trigger Piper phoneme warnings
    text = ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn')

    # Remove code blocks
    text = re.sub(r'```[\s\S]*?```', '', text)
    text = re.sub(r'`[^`]+`', '', text)
    # Remove markdown links but keep the label: [label](url) -> label
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    # Remove standalone URLs
    text = re.sub(r'https?://\S+', '', text)
    # Remove markdown headers (# ## ###)
    text = re.sub(r'#{1,6}\s*', '', text)
    # Remove markdown bold/italic markers
    text = re.sub(r'[*_]{1,3}', '', text)
    # Remove bullet point markers
    text = re.sub(r'^\s*[-•*]\s+', '', text, flags=re.MULTILINE)
    # Remove numbered list markers
    text = re.sub(r'^\s*\d+\.\s+', '', text, flags=re.MULTILINE)
    # Collapse multiple whitespace/newlines
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


class VoiceMode:
    """Voice mode parameters for emotional TTS variation."""

    def __init__(
        self,
        name: str,
        speed: float = 1.0,
        pitch: float = 1.0,
        volume: float = 1.0,
    ) -> None:
        self.name = name
        self.speed = speed
        self.pitch = pitch
        self.volume = volume


# Predefined voice modes
VOICE_MODES: dict[str, VoiceMode] = {
    "neutral": VoiceMode("neutral", speed=1.0, pitch=1.0, volume=1.0),
    "excited": VoiceMode("excited", speed=1.15, pitch=1.1, volume=1.1),
    "serious": VoiceMode("serious", speed=0.9, pitch=0.95, volume=1.0),
    "gentle": VoiceMode("gentle", speed=0.85, pitch=1.0, volume=0.85),
    "urgent": VoiceMode("urgent", speed=1.2, pitch=1.05, volume=1.15),
}


class TextToSpeech:
    """
    Converts text to speech using Piper TTS.

    Supports sentence-level streaming for low perceived latency.
    Audio is played via sounddevice for minimal output delay.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._model_name = settings.voice.tts_model
        self._speaker_id = settings.voice.tts_speaker_id
        self._sample_rate = 22050  # Piper default output rate

        self._voice = None
        self._is_speaking = False
        self._stop_flag = threading.Event()

        # Dedicated pyttsx3 worker thread — COM/SAPI is thread-affine;
        # re-initialising on arbitrary executor threads causes a deadlock.
        self._pyttsx3_queue: queue.Queue[tuple[str, float, float] | None] = queue.Queue()
        self._pyttsx3_done_event = threading.Event()
        self._pyttsx3_thread: threading.Thread | None = None

    async def initialize(self, force_reload: bool = False) -> None:
        """Load or reload the Piper TTS model if the selected voice changed."""
        try:
            from jarvis.config.preferences import get_user_preferences
            prefs = get_user_preferences()
            settings = get_settings()

            current_model = prefs.get("voice_model") or settings.voice.tts_model or "en_US-ryan-high"

            # Skip reload if already loaded and model name hasn't changed
            if self._voice is not None and self._model_name == current_model and not force_reload:
                return

            self._model_name = current_model
            from piper import PiperVoice

            # Model path — check data directory first
            model_dir = settings.data_path / "models" / "tts"
            model_dir.mkdir(parents=True, exist_ok=True)

            # Look for the model file
            model_path = model_dir / f"{self._model_name}.onnx"
            config_path = model_dir / f"{self._model_name}.onnx.json"

            if model_path.exists() and config_path.exists():
                self._voice = PiperVoice.load(str(model_path), config_path=str(config_path))
                logger.info("tts_initialized", model=self._model_name, engine="piper")
            else:
                self._voice = None
                logger.warning(
                    "tts_model_not_found",
                    model=self._model_name,
                    path=str(model_dir),
                )

        except ImportError:
            logger.warning("piper_not_available", note="TTS will use system speech or be disabled")
        except Exception as e:
            logger.error("tts_init_failed", error=str(e))

    async def speak(
        self,
        text: str,
        mode: str = "neutral",
        stream: bool = True,
    ) -> None:
        """
        Convert text to speech and play audio.

        Args:
            text: Text to speak.
            mode: Voice mode ('neutral', 'excited', 'serious', 'gentle', 'urgent').
            stream: If True, start playing after first sentence is synthesized.
        """
        if not text:
            return

        # Check and reload TTS voice model if changed in user preferences
        await self.initialize()

        # Clean non-speakable content (URLs, markdown, code blocks)
        text = _clean_text_for_speech(text)
        if not text:
            return

        # Cap max voice spoken text length to ~450 chars at sentence boundary for fast & reliable voice output
        max_spoken = 450
        if len(text) > max_spoken:
            # Cut at nearest sentence boundary before max_spoken
            match = re.search(r'([.!?])\s+', text[:max_spoken])
            if match:
                last_idx = text[:max_spoken].rfind(match.group(1))
                if last_idx > 100:
                    text = text[:last_idx + 1]
                else:
                    text = text[:max_spoken].rsplit(' ', 1)[0] + "..."
            else:
                text = text[:max_spoken].rsplit(' ', 1)[0] + "..."
            logger.info("tts_text_truncated_for_voice", max_chars=max_spoken)

        voice_mode = VOICE_MODES.get(mode, VOICE_MODES["neutral"])
        self._stop_flag.clear()
        self._is_speaking = True

        # Emit TTS start event
        await event_bus.emit_simple(
            EventType.VOICE_TTS_START,
            source="tts",
            text=text[:100],
            mode=mode,
        )

        logger.info("tts_speaking", text=text[:80] + "..." if len(text) > 80 else text, mode=mode)

        try:
            # Piper produces audio arrays, so sentence streaming is useful.
            # The Windows SAPI fallback speaks directly through pyttsx3; sending
            # one complete utterance avoids clipped tails between sentences.
            if stream and self._voice is not None:
                await self._speak_streaming(text, voice_mode)
            else:
                await self._speak_batch(text, voice_mode)
        except Exception as e:
            logger.error("tts_error", error=str(e))
        finally:
            self._is_speaking = False
            await event_bus.emit_simple(EventType.VOICE_TTS_END, source="tts")

    async def _speak_streaming(self, text: str, mode: VoiceMode) -> None:
        """Speak text sentence by sentence for low latency."""
        sentences = SENTENCE_SPLIT_RE.split(text)
        sentences = [s.strip() for s in sentences if s.strip()]

        if not sentences:
            sentences = [text]

        # Start synthesizing the first sentence
        first_sentence = sentences[0]
        if len(first_sentence) > _MAX_SENTENCE_CHARS:
            first_sentence = first_sentence[:_MAX_SENTENCE_CHARS]
        current_task: asyncio.Task[np.ndarray | None] = asyncio.create_task(
            self._synthesize(first_sentence, mode)
        )

        for i, sentence in enumerate(sentences):
            if self._stop_flag.is_set():
                logger.debug("tts_interrupted")
                current_task.cancel()
                break

            # Pre-synthesize the NEXT sentence concurrently in background while current sentence plays
            next_task: asyncio.Task[np.ndarray | None] | None = None
            if i + 1 < len(sentences):
                next_sentence = sentences[i + 1]
                if len(next_sentence) > _MAX_SENTENCE_CHARS:
                    next_sentence = next_sentence[:_MAX_SENTENCE_CHARS]
                next_task = asyncio.create_task(self._synthesize(next_sentence, mode))

            try:
                audio = await asyncio.wait_for(
                    current_task,
                    timeout=_SENTENCE_SYNTH_TIMEOUT,
                )
            except asyncio.TimeoutError:
                logger.warning("tts_sentence_synthesis_timeout", sentence=sentence[:50])
                audio = None
            except Exception as e:
                logger.error("tts_sentence_synthesis_error", error=str(e))
                audio = None

            if self._stop_flag.is_set():
                if next_task:
                    next_task.cancel()
                break

            if audio is not None:
                is_last = (i == len(sentences) - 1)
                await self._play_audio(audio, mode, is_last=is_last)

                # Pause between sentences
                if not is_last and not self._stop_flag.is_set():
                    await asyncio.sleep(TTS_SENTENCE_PAUSE_MS / 1000.0)

            if next_task is not None:
                current_task = next_task

    async def _speak_batch(self, text: str, mode: VoiceMode) -> None:
        """Synthesize entire text then play."""
        audio = await self._synthesize(text, mode)
        if audio is not None:
            await self._play_audio(audio, mode)

    async def _synthesize(self, text: str, mode: VoiceMode) -> np.ndarray | None:
        """Synthesize text to audio numpy array."""
        if self._voice is not None:
            return await self._synthesize_piper(text, mode)
        else:
            # Fallback: use system speech (Windows SAPI)
            return await self._synthesize_system(text, mode)

    async def _synthesize_piper(self, text: str, mode: VoiceMode) -> np.ndarray | None:
        """Synthesize using Piper TTS."""
        loop = asyncio.get_event_loop()

        def _run():
            from piper.config import SynthesisConfig

            config = SynthesisConfig(
                speaker_id=self._speaker_id,
                length_scale=1.0 / mode.speed,  # Invert: higher speed = lower length_scale
            )

            chunks = []
            for chunk in self._voice.synthesize(text, config):
                chunks.append(chunk.audio_float_array)

            if not chunks:
                return None

            return np.concatenate(chunks)

        return await loop.run_in_executor(None, _run)

    def _ensure_pyttsx3_worker(self) -> None:
        """Start the dedicated pyttsx3 worker thread if not already running."""
        if self._pyttsx3_thread is not None and self._pyttsx3_thread.is_alive():
            return

        def _worker():
            """Long-lived thread that owns the single pyttsx3 engine."""
            try:
                import pyttsx3  # type: ignore[import-not-found]
            except ImportError:
                logger.warning("pyttsx3_not_available", note="Worker thread exiting")
                return

            engine = pyttsx3.init()
            logger.debug("pyttsx3_worker_started")

            while True:
                item = self._pyttsx3_queue.get()  # blocks until work arrives
                if item is None:  # poison pill → shutdown
                    break
                speak_text, speed, volume = item
                try:
                    engine.setProperty("rate", int(200 * speed))
                    engine.setProperty("volume", volume)
                    engine.say(speak_text)
                    engine.runAndWait()
                except Exception as exc:
                    logger.error("pyttsx3_speak_error", error=str(exc))
                finally:
                    self._pyttsx3_done_event.set()

            try:
                engine.stop()
            except Exception:
                pass
            logger.debug("pyttsx3_worker_stopped")

        self._pyttsx3_thread = threading.Thread(
            target=_worker, daemon=True, name="pyttsx3-worker"
        )
        self._pyttsx3_thread.start()

    async def _synthesize_system(self, text: str, mode: VoiceMode) -> np.ndarray | None:
        """Fallback: use Windows SAPI via a dedicated pyttsx3 worker thread."""
        import platform
        import subprocess
        loop = asyncio.get_event_loop()

        # Try pyttsx3 on the dedicated worker thread first
        try:
            import pyttsx3  # noqa: F401  — just check availability

            self._ensure_pyttsx3_worker()
            self._pyttsx3_done_event.clear()
            self._pyttsx3_queue.put((text, mode.speed, mode.volume))

            # Wait asynchronously for the worker to finish speaking
            await loop.run_in_executor(None, self._pyttsx3_done_event.wait)
            return None  # pyttsx3 plays directly, no numpy array
        except ImportError:
            logger.warning("pyttsx3_not_available", note="Attempting PowerShell TTS fallback")

        # PowerShell SAPI fallback (fire-and-forget)
        if platform.system() == "Windows":
            def _ps_speak():
                try:
                    escaped_text = text.replace("'", "''")
                    ps_rate = int((mode.speed - 1.0) * 10)
                    ps_rate = max(-10, min(10, ps_rate))
                    cmd = (
                        f"Add-Type -AssemblyName System.Speech; "
                        f"$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                        f"$synth.Rate = {ps_rate}; "
                        f"$synth.Speak('{escaped_text}');"
                    )
                    subprocess.Popen(
                        ["powershell", "-Command", cmd],
                        creationflags=subprocess.CREATE_NO_WINDOW,
                    )
                except Exception as e:
                    logger.error("powershell_tts_failed", error=str(e))

            await loop.run_in_executor(None, _ps_speak)
        return None

    async def _play_audio(self, audio: np.ndarray, mode: VoiceMode, is_last: bool = False) -> None:
        """Play audio numpy array through speakers."""
        loop = asyncio.get_event_loop()

        def _play():
            try:
                import sounddevice as sd

                # Apply volume
                audio_scaled = audio * mode.volume

                # Duplicate mono to stereo for compatibility
                if audio_scaled.ndim == 1:
                    audio_scaled = np.column_stack((audio_scaled, audio_scaled))

                # Add silence padding to prevent audio driver clipping on Windows sound devices
                padding_sec = 0.22
                padding_samples = int(self._sample_rate * padding_sec)
                padding = np.zeros((padding_samples, audio_scaled.shape[1]), dtype=audio_scaled.dtype)
                audio_padded = np.concatenate((audio_scaled, padding))

                sd.play(audio_padded, samplerate=self._sample_rate, blocking=True)
                sd.wait()

            except ImportError:
                logger.warning("sounddevice_not_available")
            except Exception as e:
                logger.error("audio_playback_error", error=str(e))

        await loop.run_in_executor(None, _play)

    def stop(self) -> None:
        """Stop current speech."""
        self._stop_flag.set()
        self._pyttsx3_done_event.set()
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass
        self._is_speaking = False
        logger.debug("tts_stopped")

    def shutdown(self) -> None:
        """Shut down the pyttsx3 worker thread (call at application exit)."""
        if self._pyttsx3_thread is not None and self._pyttsx3_thread.is_alive():
            self._pyttsx3_queue.put(None)  # poison pill
            self._pyttsx3_thread.join(timeout=5.0)

    @property
    def is_speaking(self) -> bool:
        """Check if TTS is currently playing."""
        return self._is_speaking


# ─── Module-Level Convenience ────────────────────────────────────

_tts_instance: TextToSpeech | None = None


async def speak(text: str, mode: str = "neutral") -> None:
    """
    Module-level convenience function to speak text.

    Args:
        text: Text to speak.
        mode: Voice mode.
    """
    global _tts_instance
    if _tts_instance is None:
        _tts_instance = TextToSpeech()
        await _tts_instance.initialize()
    await _tts_instance.speak(text, mode=mode)
