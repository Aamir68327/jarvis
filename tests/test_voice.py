"""
Tests for JARVIS — Voice Pipeline Orchestrator.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from jarvis.core.event_bus import Event, EventType, event_bus
from jarvis.voice.orchestrator import VoiceOrchestrator


class MockApp:
    """Mock FastAPI application state."""
    class State:
        def __init__(self) -> None:
            self.wake_word_active = True
            self.listening = False
            self.speaking = False

    def __init__(self) -> None:
        self.state = self.State()


@pytest.fixture(autouse=True)
def cleanup_event_bus():
    """Autouse fixture to clean up event bus subscriptions between tests."""
    event_bus._handlers.clear()
    yield
    event_bus._handlers.clear()


@pytest.fixture
def mock_audio_manager() -> MagicMock:
    manager = MagicMock()
    manager.register_consumer = MagicMock(return_value=MagicMock())
    return manager


@pytest.mark.asyncio
async def test_voice_orchestrator_initialization(mock_audio_manager: MagicMock) -> None:
    """Test that VoiceOrchestrator initializes its subcomponents correctly."""
    app = MockApp()

    with patch("jarvis.voice.orchestrator.WakeWordDetector") as mock_ww, \
         patch("jarvis.voice.orchestrator.SpeechToText") as mock_stt, \
         patch("jarvis.voice.orchestrator.VoiceActivityDetector") as mock_vad, \
         patch("jarvis.voice.orchestrator.TextToSpeech") as mock_tts, \
         patch("jarvis.voice.orchestrator.InterruptionHandler") as mock_ih:

        # Set up mock instances with async initialize and shutdown methods
        mock_ww.return_value.initialize = AsyncMock()
        mock_ww.return_value.shutdown = AsyncMock()
        mock_stt.return_value.initialize = AsyncMock()
        mock_vad.return_value.initialize = AsyncMock()
        mock_tts.return_value.initialize = AsyncMock()

        orchestrator = VoiceOrchestrator(mock_audio_manager, app)
        await orchestrator.initialize()

        # Verify all initialize calls were made
        mock_ww.return_value.initialize.assert_called_once()
        mock_stt.return_value.initialize.assert_called_once()
        mock_vad.return_value.initialize.assert_called_once()
        mock_tts.return_value.initialize.assert_called_once()

        await orchestrator.shutdown()


@pytest.mark.asyncio
async def test_voice_orchestrator_wake_word_trigger(mock_audio_manager: MagicMock) -> None:
    """Test that receiving a VOICE_WAKE event triggers greeting and speech processing loop."""
    app = MockApp()

    with patch("jarvis.voice.orchestrator.WakeWordDetector") as mock_ww, \
         patch("jarvis.voice.orchestrator.SpeechToText") as mock_stt, \
         patch("jarvis.voice.orchestrator.VoiceActivityDetector") as mock_vad, \
         patch("jarvis.voice.orchestrator.TextToSpeech") as mock_tts, \
         patch("jarvis.voice.orchestrator.InterruptionHandler") as mock_ih, \
         patch("jarvis.voice.orchestrator.process_message", new_callable=AsyncMock) as mock_process:

        mock_ww.return_value.initialize = AsyncMock()
        mock_ww.return_value.shutdown = AsyncMock()
        mock_stt.return_value.initialize = AsyncMock()
        mock_vad.return_value.initialize = AsyncMock()
        mock_tts.return_value.initialize = AsyncMock()
        mock_tts.return_value.speak = AsyncMock()
        mock_tts.return_value.is_speaking = False

        # Mock interruption handler monitor method to return a proper coroutine
        mock_ih.return_value.monitor = AsyncMock()

        # Set mock transcription output
        mock_stt.return_value.transcribe = AsyncMock(return_value="hello jarvis")

        # Mock reasoning engine output
        mock_process.return_value = {
            "response": "Hello, how can I help you?",
            "conversation_id": "test-session"
        }

        orchestrator = VoiceOrchestrator(mock_audio_manager, app)
        await orchestrator.initialize()

        # Mock the speech queue's get method to return immediate chunks to avoid blocking/timeouts
        orchestrator._speech_queue.get = AsyncMock(return_value=[b"chunk1", b"chunk2"])

        # We will trigger the pipeline run by emitting the VOICE_WAKE event
        event = Event(type=EventType.VOICE_WAKE, data={"confidence": 0.9}, source="test")
        await event_bus.emit(event)

        # Wait for the pipeline loop background task to execute and finish
        assert orchestrator._pipeline_task is not None
        await orchestrator._pipeline_task

        # Check state transitions
        assert mock_ww.return_value.pause.called
        assert mock_process.called
        mock_process.assert_called_once_with(
            "hello jarvis",
            conversation_id=None,
            model=orchestrator._settings.llm.qwen_model,

        )
        # Greeting + Response were spoken
        assert mock_tts.return_value.speak.call_count == 2
        mock_tts.return_value.speak.assert_any_call("Hello, how can I help you?")

        # Check state restoration
        assert mock_ww.return_value.resume.called
        assert app.state.wake_word_active is True

        await orchestrator.shutdown()


@pytest.mark.asyncio
async def test_voice_orchestrator_interruption(mock_audio_manager: MagicMock) -> None:
    """Test that VOICE_INTERRUPTED event halts current speech and restarts listening."""
    app = MockApp()

    with patch("jarvis.voice.orchestrator.WakeWordDetector") as mock_ww, \
         patch("jarvis.voice.orchestrator.SpeechToText") as mock_stt, \
         patch("jarvis.voice.orchestrator.VoiceActivityDetector") as mock_vad, \
         patch("jarvis.voice.orchestrator.TextToSpeech") as mock_tts, \
         patch("jarvis.voice.orchestrator.InterruptionHandler") as mock_ih:

        mock_ww.return_value.initialize = AsyncMock()
        mock_ww.return_value.shutdown = AsyncMock()
        mock_stt.return_value.initialize = AsyncMock()
        mock_vad.return_value.initialize = AsyncMock()
        mock_tts.return_value.initialize = AsyncMock()

        orchestrator = VoiceOrchestrator(mock_audio_manager, app)
        await orchestrator.initialize()

        # Mock a running pipeline task and keep a reference to verify cancel is called
        mock_task = MagicMock()
        mock_task.done.return_value = False
        orchestrator._pipeline_task = mock_task

        # Emit interruption event
        event = Event(type=EventType.VOICE_INTERRUPTED, data={}, source="test")
        await event_bus.emit(event)

        # Verify old task was canceled
        mock_task.cancel.assert_called_once()
        
        # Verify app state transitioned back to listening
        assert app.state.listening is True
        assert app.state.wake_word_active is False

        await orchestrator.shutdown()


@pytest.mark.asyncio
async def test_voice_orchestrator_emits_voice_sleep_on_finish(mock_audio_manager: MagicMock) -> None:
    """Test that VOICE_SLEEP event is emitted after voice pipeline loop finishes."""
    app = MockApp()
    events_received: list[Event] = []

    async def listener(event: Event) -> None:
        events_received.append(event)

    event_bus.subscribe(EventType.VOICE_SLEEP, listener)

    with patch("jarvis.voice.orchestrator.WakeWordDetector") as mock_ww, \
         patch("jarvis.voice.orchestrator.SpeechToText") as mock_stt, \
         patch("jarvis.voice.orchestrator.VoiceActivityDetector") as mock_vad, \
         patch("jarvis.voice.orchestrator.TextToSpeech") as mock_tts, \
         patch("jarvis.voice.orchestrator.InterruptionHandler") as mock_ih, \
         patch("jarvis.voice.orchestrator.process_message", new_callable=AsyncMock) as mock_process:

        mock_ww.return_value.initialize = AsyncMock()
        mock_ww.return_value.shutdown = AsyncMock()
        mock_stt.return_value.initialize = AsyncMock()
        mock_vad.return_value.initialize = AsyncMock()
        mock_tts.return_value.initialize = AsyncMock()
        mock_tts.return_value.speak = AsyncMock()

        orchestrator = VoiceOrchestrator(mock_audio_manager, app)
        await orchestrator.initialize()

        # Simulate speech queue timeout (end of conversation)
        orchestrator._speech_queue.get = AsyncMock(side_effect=asyncio.TimeoutError)

        event = Event(type=EventType.VOICE_WAKE, data={"confidence": 0.9}, source="test")
        await event_bus.emit(event)

        assert orchestrator._pipeline_task is not None
        await orchestrator._pipeline_task

        assert any(e.type == EventType.VOICE_SLEEP for e in events_received)
        await orchestrator.shutdown()

