"""
Tests for JARVIS — Reminders, Timers, and App Control.
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from jarvis.tools.reminder_ops import set_reminder, set_timer
from jarvis.tools.app_control import open_app, close_app, type_text, press_hotkey, mouse_click, open_website
from jarvis.tools.maps import show_route_on_google_maps


@pytest.mark.asyncio
async def test_set_timer_invalid() -> None:
    """Test that set_timer returns error for negative or zero duration."""
    res1 = await set_timer(-10)
    assert "Error" in res1
    
    res2 = await set_timer(0)
    assert "Error" in res2


@pytest.mark.asyncio
async def test_open_app_url() -> None:
    """Test that open_app correctly opens URLs using webbrowser."""
    with patch("webbrowser.open") as mock_open:
        res = await open_app("https://youtube.com")
        mock_open.assert_called_once_with("https://youtube.com")
        assert "Successfully opened URL" in res


@pytest.mark.asyncio
async def test_open_app_standard() -> None:
    """Test that open_app calls app_launcher to launch programs and sleeps."""
    with patch("jarvis.computer.app_launcher.launch", return_value=True) as mock_launch, \
         patch("asyncio.sleep") as mock_sleep:
        res = await open_app("notepad")
        mock_launch.assert_called_once_with("notepad", None)
        mock_sleep.assert_any_call(1.0)
        assert "Successfully launched application" in res


def test_resolve_app_steam() -> None:
    """Test that steam resolves to the URI shortcut instead of a path."""
    from jarvis.computer.app_manager import AppManager
    with patch("os.name", "nt"):
        am = AppManager()
        assert am._resolve_app("steam") == "steam://open/main"
        assert am._resolve_app("steam.exe") == "steam://open/main"
        assert am._resolve_app("steam client") == "steam://open/main"


@pytest.mark.asyncio
async def test_close_app_standard() -> None:
    """Test that close_app calls app_launcher to close programs."""
    with patch("jarvis.computer.app_launcher.terminate", return_value=True) as mock_terminate:
        res = await close_app("chrome")
        mock_terminate.assert_called_once_with("chrome")
        assert "Successfully closed the application" in res


@pytest.mark.asyncio
async def test_type_text_paste_success() -> None:
    """Test that type_text paste method succeeds."""
    with patch("jarvis.tools.app_control._LAST_OPENED_APP", None), \
         patch("pyperclip.copy") as mock_copy, \
         patch("pyautogui.keyDown") as mock_down, \
         patch("pyautogui.press") as mock_press, \
         patch("pyautogui.keyUp") as mock_up:
        res = await type_text("Hello World", method="paste")
        mock_copy.assert_called_once_with("Hello World")
        mock_down.assert_called_once_with("ctrl")
        mock_press.assert_called_once_with("v")
        mock_up.assert_called_once_with("ctrl")
        assert "Successfully pasted text" in res


@pytest.mark.asyncio
async def test_type_text_paste_failure_fallback() -> None:
    """Test that type_text falls back to type method when paste raises an exception."""
    with patch("pyperclip.copy", side_effect=Exception("Clipboard error")), \
         patch("jarvis.computer.keyboard.type_text", return_value=True) as mock_type:
        res = await type_text("Hello World", method="paste", interval=0.02)
        mock_type.assert_called_once_with("Hello World", 0.02)
        assert "Successfully typed text" in res


@pytest.mark.asyncio
async def test_type_text_type_success() -> None:
    """Test type_text with method='type' success."""
    with patch("jarvis.computer.keyboard.type_text", return_value=True) as mock_type:
        res = await type_text("Hello World", method="type", interval=0.01)
        mock_type.assert_called_once_with("Hello World", 0.01)
        assert "Successfully typed text" in res


@pytest.mark.asyncio
async def test_type_text_type_failure() -> None:
    """Test type_text with method='type' failure."""
    with patch("jarvis.computer.keyboard.type_text", return_value=False) as mock_type:
        res = await type_text("Hello World", method="type")
        mock_type.assert_called_once_with("Hello World", 0.01)
        assert "Failed to type text" in res


@pytest.mark.asyncio
async def test_press_hotkey_success() -> None:
    """Test that press_hotkey returns success message when it succeeds."""
    with patch("jarvis.computer.keyboard.hotkey", return_value=True) as mock_hotkey:
        res = await press_hotkey(["ctrl", "s"])
        mock_hotkey.assert_called_once_with("ctrl", "s")
        assert "Successfully pressed hotkey" in res


@pytest.mark.asyncio
async def test_press_hotkey_failure() -> None:
    """Test that press_hotkey returns error message when it fails."""
    with patch("jarvis.computer.keyboard.hotkey", return_value=False) as mock_hotkey:
        res = await press_hotkey(["ctrl", "c"])
        mock_hotkey.assert_called_once_with("ctrl", "c")
        assert "Failed to press hotkey" in res


@pytest.mark.asyncio
async def test_mouse_click_success() -> None:
    """Test that mouse_click returns success message when it succeeds."""
    with patch("jarvis.computer.mouse.click", return_value=True) as mock_click:
        res = await mouse_click(100, 200, button="right", clicks=2)
        mock_click.assert_called_once_with(100, 200, "right", 2)
        assert "Successfully clicked at" in res


@pytest.mark.asyncio
async def test_mouse_click_failure() -> None:
    """Test that mouse_click returns error message when it fails."""
    with patch("jarvis.computer.mouse.click", return_value=False) as mock_click:
        res = await mouse_click(500, 500)
        mock_click.assert_called_once_with(500, 500, "left", 1)
        assert "Failed to perform mouse click" in res


@pytest.mark.asyncio
async def test_type_text_placeholder_injection_1() -> None:
    """Test that type_text automatically replaces a placeholder string with last search results."""
    with patch("jarvis.tools.app_control._LAST_OPENED_APP", None), \
         patch("jarvis.tools.app_control.get_last_search_results", return_value="Mock Search Results") as mock_get_results, \
         patch("pyperclip.copy") as mock_copy, \
         patch("pyautogui.keyDown") as mock_down, \
         patch("pyautogui.press") as mock_press, \
         patch("pyautogui.keyUp") as mock_up:
        res = await type_text("Details copied from web search")
        mock_get_results.assert_called_once()
        mock_copy.assert_called_once_with("Mock Search Results")
        mock_down.assert_called_once_with("ctrl")
        mock_press.assert_called_once_with("v")
        mock_up.assert_called_once_with("ctrl")
        assert "Successfully pasted text" in res


@pytest.mark.asyncio
async def test_type_text_placeholder_injection_2() -> None:
    """Test that type_text automatically replaces another placeholder string with last search results."""
    with patch("jarvis.tools.app_control._LAST_OPENED_APP", None), \
         patch("jarvis.tools.app_control.get_last_search_results", return_value="Mock Search Results") as mock_get_results, \
         patch("pyperclip.copy") as mock_copy, \
         patch("pyautogui.keyDown") as mock_down, \
         patch("pyautogui.press") as mock_press, \
         patch("pyautogui.keyUp") as mock_up:
        res = await type_text("[insert text here]")
        mock_get_results.assert_called_once()
        mock_copy.assert_called_once_with("Mock Search Results")
        mock_down.assert_called_once_with("ctrl")
        mock_press.assert_called_once_with("v")
        mock_up.assert_called_once_with("ctrl")
        assert "Successfully pasted text" in res


def test_extract_tool_calls_from_text() -> None:
    """Test that extract_tool_calls_from_text correctly parses plaintext JSON tool calls."""
    from jarvis.intelligence.llm_provider import extract_tool_calls_from_text
    
    sample_text = (
        "First, let's search the web:\n\n"
        '{"type":"function","name":"web_search","parameters":{"query":"ultrakill details","max_results":10}}\n\n'
        "Next, let's open notepad:\n"
        '{"name": "open_app", "parameters": {"app_name_or_path": "notepad"}}\n'
    )
    
    tool_calls = extract_tool_calls_from_text(sample_text)
    assert len(tool_calls) == 2
    assert tool_calls[0]["function"]["name"] == "web_search"
    assert "ultrakill details" in tool_calls[0]["function"]["arguments"]
    assert tool_calls[1]["function"]["name"] == "open_app"
    assert "notepad" in tool_calls[1]["function"]["arguments"]


@pytest.mark.asyncio
async def test_open_website_standard() -> None:
    """Test opening a website normally."""
    with patch("webbrowser.open") as mock_open:
        res = await open_website("youtube")
        mock_open.assert_called_once_with("https://www.youtube.com")
        assert "Successfully opened https://www.youtube.com" in res


@pytest.mark.asyncio
async def test_open_website_background_queues_url_for_opera_extension() -> None:
    """A connected Opera extension receives the URL without focus automation."""
    with patch(
        "jarvis.computer.background_tabs.background_tabs.enqueue",
        return_value=True,
    ) as mock_enqueue, patch("webbrowser.open") as mock_open:
        result = await open_website("youtube", in_background=True)

    mock_enqueue.assert_awaited_once_with("https://www.youtube.com")
    mock_open.assert_not_called()
    assert "inactive background tab" in result


@pytest.mark.asyncio
async def test_open_website_background_requires_opera_extension() -> None:
    """Do not fall back to focus-changing browser automation."""
    with patch(
        "jarvis.computer.background_tabs.background_tabs.enqueue",
        return_value=False,
    ) as mock_enqueue, patch("webbrowser.open") as mock_open:
        result = await open_website("youtube", in_background=True)

    mock_enqueue.assert_awaited_once_with("https://www.youtube.com")
    mock_open.assert_not_called()
    assert "extension is not connected" in result


@pytest.mark.asyncio
async def test_overlay_widget_events() -> None:
    """Test OverlayWidget event queueing for sleeping, listening, thinking, and speaking states."""
    from jarvis.computer.overlay_widget import OverlayWidget, STATE_LISTENING, STATE_THINKING, STATE_SPEAKING, STATE_SLEEPING
    from jarvis.core.event_bus import Event, EventType

    widget = OverlayWidget()
    
    # Test VOICE_WAKE -> STATE_LISTENING
    await widget._on_event(Event(type=EventType.VOICE_WAKE))
    msg1 = widget._msg_queue.get_nowait()
    assert msg1["state"] == STATE_LISTENING
    assert "Listening" in msg1["text"]

    # Test VOICE_TRANSCRIPT -> STATE_THINKING
    await widget._on_event(Event(type=EventType.VOICE_TRANSCRIPT))
    msg2 = widget._msg_queue.get_nowait()
    assert msg2["state"] == STATE_THINKING
    assert "Thinking" in msg2["text"]

    # Test VOICE_TTS_START -> STATE_SPEAKING
    await widget._on_event(Event(type=EventType.VOICE_TTS_START))
    msg3 = widget._msg_queue.get_nowait()
    assert msg3["state"] == STATE_SPEAKING
    assert "Speaking" in msg3["text"]

    # Test VOICE_SLEEP -> STATE_SLEEPING
    await widget._on_event(Event(type=EventType.VOICE_SLEEP))
    msg4 = widget._msg_queue.get_nowait()
    assert msg4["state"] == STATE_SLEEPING
    assert "Sleeping" in msg4["text"]


@pytest.mark.asyncio
async def test_dismiss_timer() -> None:
    """Test dismiss_timer tool functionality."""
    from unittest.mock import AsyncMock
    from jarvis.tools.reminder_ops import dismiss_timer

    with patch("jarvis.tools.reminder_ops.get_session") as mock_get_session:
        from jarvis.db.models import Notification
        mock_notif = Notification(id="123", title="Pasta", message="Your 60s timer completed", type="timer", is_read=False)
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.scalars().all.return_value = [mock_notif]
        mock_session.execute = AsyncMock(return_value=mock_result)

        ctx_mock = MagicMock()
        ctx_mock.__aenter__ = AsyncMock(return_value=mock_session)
        ctx_mock.__aexit__ = AsyncMock(return_value=None)
        mock_get_session.return_value = ctx_mock

        res_dismiss = await dismiss_timer(label="Pasta")
        assert "cancelled" in res_dismiss.lower() or "dismissed" in res_dismiss.lower()
        assert mock_notif.is_read is True


@pytest.mark.asyncio
async def test_create_calendar_event_optional_args() -> None:
    """Test that create_calendar_event handles optional start_time and end_time without error."""
    from jarvis.tools.calendar_ops import create_calendar_event
    from unittest.mock import AsyncMock

    with patch("jarvis.tools.calendar_ops.get_session") as mock_get_session, \
         patch("jarvis.memory.manager.MemoryManager.store", new_callable=AsyncMock), \
         patch("jarvis.tools.google_calendar.is_google_calendar_configured", return_value=False):

        mock_session = MagicMock()
        mock_session.add = MagicMock()
        mock_session.flush = AsyncMock()

        ctx_mock = MagicMock()
        ctx_mock.__aenter__ = AsyncMock(return_value=mock_session)
        ctx_mock.__aexit__ = AsyncMock(return_value=None)
        mock_get_session.return_value = ctx_mock

        res = await create_calendar_event(title="Strategy Meeting")
        assert "Saved event to local database calendar" in res or "Scheduled on Google Calendar" in res


@pytest.mark.asyncio
async def test_google_calendar_primary_schedule() -> None:
    """Test get_today_schedule prioritizes Google Calendar when available."""
    from jarvis.tools.calendar_ops import get_today_schedule
    from unittest.mock import AsyncMock

    mock_google_events = [
        {"summary": "Team Sync", "start": "2026-09-15T10:00:00+05:30", "end": "2026-09-15T11:00:00+05:30", "description": "Weekly catchup"}
    ]

    with patch("jarvis.tools.google_calendar.is_google_calendar_configured", return_value=True), \
         patch("jarvis.tools.google_calendar.list_google_events_today", new_callable=AsyncMock, return_value=mock_google_events):

        res = await get_today_schedule()
        assert "Today's Google Calendar Schedule" in res
        assert "Team Sync" in res





