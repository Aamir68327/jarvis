"""
JARVIS — Voice Pipeline Orchestrator.

Coordinates wake word detection, voice activity detection (VAD),
speech-to-text (STT), reasoning engine, and text-to-speech (TTS) playback.
"""

from __future__ import annotations

import asyncio
import queue
import random
import time
from typing import Any

import structlog

from jarvis.config.settings import get_settings
from jarvis.config.preferences import get_user_preferences
from jarvis.config.constants import (
    CONVERSATION_EXIT_PHRASES,
    CONVERSATIONAL_IDLE_TIMEOUT_SEC,
    PTT_TRIGGER_PHRASES,
    PTT_EXIT_PHRASES,
    WAKE_PHRASES,
    format_with_nickname,
    get_greeting_pool,
    get_farewell_pool,
    get_random_greeting,
    get_random_farewell,
)


from jarvis.core.event_bus import Event, EventType, event_bus
from jarvis.voice.audio_stream import AudioStreamManager
from jarvis.voice.wake_word import WakeWordDetector
from jarvis.voice.vad import VoiceActivityDetector
from jarvis.voice.stt import SpeechToText
from jarvis.voice.tts import TextToSpeech
from jarvis.voice.interruption import InterruptionHandler
from jarvis.intelligence.reasoner import process_message

logger = structlog.get_logger(__name__)


class VoiceOrchestrator:
    """
    Orchestrates the entire voice assistant conversation pipeline.

    Flow:
    1. Wait for VOICE_WAKE event (from WakeWordDetector).
    2. Pause wake word detector.
    3. Play a welcome greeting via TTS.
    4. Start VAD to detect user speech segment.
    5. Transcribe user speech via STT.
    6. Process transcript via Reasoner.
    7. Speak response via TTS, monitoring for barge-in interruptions.
    8. Resume wake word detector.
    """

    def __init__(self, audio_manager: AudioStreamManager, app: Any = None) -> None:
        self._audio_manager = audio_manager
        self._app = app
        self._settings = get_settings()

        self._wake_word_detector = WakeWordDetector(self._audio_manager)
        self._stt = SpeechToText()
        self._vad = VoiceActivityDetector(
            on_speech_start=self._on_speech_start,
            on_speech_end=self._on_speech_end,
        )
        self._tts = TextToSpeech()
        self._interruption_handler = InterruptionHandler(self._tts, self._vad)

        self._is_listening = False
        self._conversation_id = None
        self._ptt_mode = False

        self._speech_queue: asyncio.Queue[list[bytes]] = asyncio.Queue()
        self._pipeline_task: asyncio.Task | None = None
        self._running = False


    async def initialize(self) -> None:
        """Initialize all voice subcomponents and register event handlers."""
        logger.info("voice_orchestrator_initializing")

        # Initialize subcomponents
        await self._wake_word_detector.initialize()
        await self._stt.initialize()
        await self._vad.initialize()
        await self._tts.initialize()

        # Register event handlers
        event_bus.subscribe(EventType.VOICE_WAKE, self._handle_voice_wake)
        event_bus.subscribe(EventType.VOICE_INTERRUPTED, self._handle_voice_interrupted)

        self._running = True
        logger.info("voice_orchestrator_ready")

    def _on_speech_start(self) -> None:
        """Called when VAD detects the user started speaking."""
        logger.debug("voice_orchestrator_speech_started")
        if self._app:
            self._app.state.listening = True

    def _on_speech_end(self, speech_chunks: list[bytes]) -> None:
        """Called when VAD detects the user finished speaking."""
        logger.debug("voice_orchestrator_speech_ended", chunks=len(speech_chunks))
        if self._app:
            self._app.state.listening = False
        self._speech_queue.put_nowait(speech_chunks)

    async def _handle_voice_wake(self, event: Event) -> None:
        """Callback when wake word is detected."""
        if self._is_listening:
            return

        logger.info("voice_orchestrator_wake_detected", confidence=event.data.get("confidence"))
        self._is_listening = True

        if self._app:
            self._app.state.wake_word_active = False
            self._app.state.listening = True

        # Stop wake word detector during active conversation
        self._wake_word_detector.pause()

        # An event handler must return promptly. Previously it waited for the
        # greeting TTS call, so a stuck audio backend left EventBus.emit() at
        # "event_emitted" indefinitely. The complete voice flow now runs in
        # the background task below.
        self._pipeline_task = asyncio.create_task(self._run_wake_flow())

    async def _speak_greeting(self) -> None:
        """Speak the wake greeting without allowing an audio backend to hang the flow."""

        # Pick a random greeting based on time of day + general greetings pool + secrets toggle
        prefs = get_user_preferences()
        include_secrets = bool(prefs.get("enable_secrets", False))
        hour = time.localtime().tm_hour
        if hour < 12:
            tod = "morning"
        elif hour < 17:
            tod = "afternoon"
        elif hour < 21:
            tod = "evening"
        else:
            tod = "night"

        greeting = get_random_greeting(tod, include_secrets=include_secrets)

        # Greet user (batch mode to prevent sentence-split clipping on short phrases)
        if self._app:
            self._app.state.speaking = True
        try:
            await asyncio.wait_for(
                self._tts.speak(greeting, mode="neutral", stream=False),
                timeout=20.0,
            )
        except asyncio.TimeoutError:
            logger.warning("voice_greeting_timeout")
            self._tts.stop()
        finally:
            if self._app:
                self._app.state.speaking = False

        # Drain delay: let mic buffer clear of TTS speaker echo/reverb
        await asyncio.sleep(1.0)

    async def _run_wake_flow(self) -> None:
        """Run the greeting and listening flow outside the wake-event handler."""
        await self._speak_greeting()
        await self._voice_pipeline_loop()

    async def _voice_pipeline_loop(self) -> None:
        """Conversational voice loop: listens, transcribes, reasons, speaks, and loops.

        After each response, Jarvis immediately re-listens for the next
        utterance instead of requiring the wake word again.

        The loop exits (back to wake-word mode) when:
        - The user is silent for CONVERSATIONAL_IDLE_TIMEOUT_SEC (10 s).
        - The user says a dismissal phrase like "thank you" or "thanks".
        """
        from jarvis.config.constants import (
            CONVERSATIONAL_IDLE_TIMEOUT_SEC,
            CONVERSATION_EXIT_PHRASES,
        )

        logger.info("voice_pipeline_loop_started", mode="conversational")

        # Register audio stream consumer queue for VAD/STT
        stt_audio_queue = self._audio_manager.register_consumer("stt", max_queue_size=100)

        try:
            while self._is_listening:
                # ── Prepare for a new listening turn ─────────────────
                self._vad.reset()

                # Flush stale audio from the queue (discard TTS echo frames)
                flushed = 0
                while not stt_audio_queue.empty():
                    try:
                        stt_audio_queue.get_nowait()
                        flushed += 1
                    except queue.Empty:
                        break
                if flushed:
                    logger.debug("stt_queue_flushed", frames=flushed)

                # Clear old speech segments
                while not self._speech_queue.empty():
                    self._speech_queue.get_nowait()

                await event_bus.emit_simple(EventType.VOICE_LISTENING, source="orchestrator")

                # ── Feed audio to VAD in the background ─────────────
                async def feed_vad():
                    loop = asyncio.get_running_loop()
                    while self._is_listening:
                        try:
                            chunk = await loop.run_in_executor(
                                None, lambda: stt_audio_queue.get(timeout=0.1)
                            )
                            self._vad.process_chunk(chunk)
                        except queue.Empty:
                            await asyncio.sleep(0.01)
                        except Exception as e:
                            logger.error("vad_feeder_error", error=str(e))
                            await asyncio.sleep(0.05)

                feeder_task = asyncio.create_task(feed_vad())

                try:
                    # Wait for user speech — with conversational idle timeout
                    speech_chunks = await asyncio.wait_for(
                        self._speech_queue.get(),
                        timeout=CONVERSATIONAL_IDLE_TIMEOUT_SEC,
                    )
                    logger.info("voice_speech_captured", chunks=len(speech_chunks))
                    if self._app:
                        self._app.state.listening = False
                except asyncio.TimeoutError:
                    # 10 seconds of silence — exit conversation
                    feeder_task.cancel()
                    logger.info("conversational_idle_timeout", seconds=CONVERSATIONAL_IDLE_TIMEOUT_SEC)

                    if self._app:
                        self._app.state.speaking = True
                    try:
                        farewell = get_random_farewell()
                        await asyncio.wait_for(
                            self._tts.speak(farewell, mode="neutral", stream=False),
                            timeout=10.0,
                        )
                    except asyncio.TimeoutError:
                        self._tts.stop()
                    finally:
                        if self._app:
                            self._app.state.speaking = False
                    break  # Exit conversation loop

                feeder_task.cancel()

                # ── Transcribe ──────────────────────────────────────
                transcript = await self._stt.transcribe(speech_chunks)
                if not transcript.strip():
                    logger.debug("voice_empty_transcript, re-listening")
                    continue  # Go back to listening

                logger.info("voice_transcript", text=transcript)
                transcript_lower = transcript.strip().lower()

                # ── Check for Push to Talk mode trigger ─────────────
                if any(phrase in transcript_lower for phrase in PTT_TRIGGER_PHRASES):

                    logger.info("ptt_mode_requested_by_user", phrase=transcript_lower)
                    self._ptt_mode = True

                    if self._app:
                        self._app.state.speaking = True
                    try:
                        await asyncio.wait_for(
                            self._tts.speak(format_with_nickname("Push to Talk mode activated, {nickname}. Hold Right Shift to speak."), mode="neutral", stream=False),
                            timeout=10.0,
                        )
                    except asyncio.TimeoutError:
                        self._tts.stop()
                    finally:
                        if self._app:
                            self._app.state.speaking = False

                    feeder_task.cancel()
                    await self._ptt_pipeline_loop(stt_audio_queue)
                    continue

                # ── Check for dismissal phrases ─────────────────────
                if any(phrase in transcript_lower for phrase in CONVERSATION_EXIT_PHRASES):
                    logger.info("conversation_exit_phrase_detected", phrase=transcript_lower)

                    if self._app:
                        self._app.state.speaking = True
                    try:
                        farewell = get_random_farewell()
                        await asyncio.wait_for(
                            self._tts.speak(farewell, mode="neutral", stream=False),
                            timeout=10.0,
                        )
                    except asyncio.TimeoutError:
                        self._tts.stop()
                    finally:
                        if self._app:
                            self._app.state.speaking = False
                    break  # Exit conversation loop


                # ── Process via Reasoner ────────────────────────────
                logger.info("voice_sending_to_reasoner", text=transcript)
                result = await process_message(
                    transcript,
                    conversation_id=self._conversation_id,
                    model=self._settings.llm.qwen_model,
                )
                response = result.get("response", "")
                self._conversation_id = result.get("conversation_id")

                # ── Speak response ──────────────────────────────────
                if response:
                    if self._app:
                        self._app.state.speaking = True

                    # Flush stt queue right before speaking response
                    while not stt_audio_queue.empty():
                        try:
                            stt_audio_queue.get_nowait()
                        except Exception:
                            break

                    # Run interruption monitor concurrently
                    interruption_monitor = asyncio.create_task(
                        self._interruption_handler.monitor(stt_audio_queue)
                    )

                    try:
                        # Total TTS timeout: 60s to prevent indefinite hangs
                        await asyncio.wait_for(
                            self._tts.speak(response),
                            timeout=60.0,
                        )
                    except asyncio.TimeoutError:
                        logger.warning("tts_response_timeout", text_len=len(response))
                        self._tts.stop()
                    except Exception as e:
                        logger.error("tts_playback_error", error=str(e))
                        self._tts.stop()
                    finally:
                        interruption_monitor.cancel()
                        if self._app:
                            self._app.state.speaking = False

                # Drain delay: let mic buffer clear of TTS speaker echo/reverb
                await asyncio.sleep(1.0)

                # ── Loop back to listening (no wake word needed) ────
                logger.info("conversational_loop_re_listening")

        except Exception as e:
            logger.error("voice_pipeline_loop_failed", error=str(e))
        finally:
            # Clean up
            self._audio_manager.unregister_consumer("stt")
            self._is_listening = False

            if self._app:
                self._app.state.listening = False
                self._app.state.speaking = False
                self._app.state.wake_word_active = True

            # Resume wake word
            self._wake_word_detector.resume()
            logger.info("voice_pipeline_loop_finished", mode="conversational")
            await event_bus.emit_simple(EventType.VOICE_SLEEP, source="orchestrator")

    def enable_ptt_mode(self) -> None:
        """Switch orchestrator into Push to Talk mode."""
        self._ptt_mode = True
        logger.info("ptt_mode_enabled_manually")

    def disable_ptt_mode(self) -> None:
        """Switch orchestrator into Normal mode."""
        self._ptt_mode = False
        logger.info("ptt_mode_disabled_manually")

    async def _ptt_pipeline_loop(self, stt_audio_queue: Any) -> None:
        """Push-to-Talk voice loop: listens while Right Shift key (VK_RSHIFT=0xA1) is held down.

        Stays in PTT mode until:
        - The user says an exit/dismissal phrase (e.g., "goodbye", "stop", "exit", "bye").
        - The user explicitly says "normal mode" or "switch to normal mode".
        - The user says "hey jarvis" / wake word.
        """
        import ctypes

        logger.info("ptt_pipeline_loop_started", mode="push_to_talk")

        try:
            while self._is_listening and self._ptt_mode:
                await asyncio.sleep(0.03)

                # Poll Right Shift key state (0xA1 = VK_RSHIFT)
                is_pressed = bool(ctypes.windll.user32.GetAsyncKeyState(0xA1) & 0x8000)
                if not is_pressed:
                    continue

                # Right Shift key pressed! Start recording audio turn
                logger.info("ptt_key_pressed_recording_start")
                await event_bus.emit_simple(EventType.VOICE_LISTENING, source="orchestrator_ptt")
                if self._app:
                    self._app.state.listening = True

                # Flush audio queue before recording
                while not stt_audio_queue.empty():
                    try:
                        stt_audio_queue.get_nowait()
                    except Exception:
                        break

                audio_chunks = []

                # Collect mic chunks while Right Shift is held down
                while self._is_listening and self._ptt_mode and bool(ctypes.windll.user32.GetAsyncKeyState(0xA1) & 0x8000):
                    try:
                        chunk = stt_audio_queue.get_nowait()
                        audio_chunks.append(chunk)
                    except queue.Empty:
                        await asyncio.sleep(0.01)

                logger.info("ptt_key_released_recording_stop", chunks=len(audio_chunks))
                if self._app:
                    self._app.state.listening = False

                if not audio_chunks:
                    continue

                await event_bus.emit_simple(EventType.VOICE_TRANSCRIPT, source="orchestrator_ptt")
                transcript = await self._stt.transcribe(audio_chunks)
                if not transcript.strip():
                    continue

                logger.info("ptt_transcript", text=transcript)
                transcript_lower = transcript.strip().lower()

                # Check if user requested Normal Mode or Wake Word or Exit Phrase
                is_normal_mode_cmd = any(p in transcript_lower for p in PTT_EXIT_PHRASES) or any(w in transcript_lower for w in WAKE_PHRASES)
                is_exit_phrase = any(p in transcript_lower for p in CONVERSATION_EXIT_PHRASES)

                if is_normal_mode_cmd or is_exit_phrase:
                    self._ptt_mode = False
                    if is_normal_mode_cmd:
                        msg = format_with_nickname("Switching back to normal voice mode, {nickname}.")
                    else:
                        msg = get_random_farewell(include_secrets=include_secrets)

                    logger.info("ptt_mode_exited", reason="command_or_exit_phrase", transcript=transcript_lower)

                    if self._app:
                        self._app.state.speaking = True
                    try:
                        await asyncio.wait_for(
                            self._tts.speak(msg, mode="neutral", stream=False),
                            timeout=10.0,
                        )
                    except asyncio.TimeoutError:
                        self._tts.stop()
                    finally:
                        if self._app:
                            self._app.state.speaking = False
                    break  # Exit PTT loop to return to normal wake-word/continuous mode

                # Process message via Reasoner
                logger.info("ptt_sending_to_reasoner", text=transcript)
                result = await process_message(
                    transcript,
                    conversation_id=self._conversation_id,
                    model=self._settings.llm.qwen_model,
                )
                response = result.get("response", "")
                self._conversation_id = result.get("conversation_id")

                # Speak response
                if response:
                    if self._app:
                        self._app.state.speaking = True
                    try:
                        await asyncio.wait_for(
                            self._tts.speak(response),
                            timeout=60.0,
                        )
                    except asyncio.TimeoutError:
                        logger.warning("ptt_tts_response_timeout", text_len=len(response))
                        self._tts.stop()
                    except Exception as e:
                        logger.error("ptt_tts_playback_error", error=str(e))
                        self._tts.stop()
                    finally:
                        if self._app:
                            self._app.state.speaking = False

                await asyncio.sleep(0.5)

        except Exception as e:
            logger.error("ptt_pipeline_loop_failed", error=str(e))
        finally:
            logger.info("ptt_pipeline_loop_finished")



    async def _handle_voice_interrupted(self, event: Event) -> None:
        """Callback when user barks-in / interrupts speaking playback."""
        logger.info("voice_orchestrator_interrupted")
        if self._pipeline_task and not self._pipeline_task.done():
            self._pipeline_task.cancel()

        self._is_listening = True
        if self._app:
            self._app.state.wake_word_active = False
            self._app.state.listening = True

        self._pipeline_task = asyncio.create_task(self._voice_pipeline_loop())

    async def shutdown(self) -> None:
        """Shutdown components and subscriptions."""
        self._running = False
        event_bus.unsubscribe(EventType.VOICE_WAKE, self._handle_voice_wake)
        event_bus.unsubscribe(EventType.VOICE_INTERRUPTED, self._handle_voice_interrupted)

        if self._pipeline_task and not self._pipeline_task.done():
            self._pipeline_task.cancel()

        await self._wake_word_detector.shutdown()
        logger.info("voice_orchestrator_shutdown")
