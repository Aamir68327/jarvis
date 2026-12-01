"""Unit tests for TimerWidgetManager."""

import pytest
from jarvis.tools.timer_widget import TimerState, TimerWidgetManager

def test_timer_state_initialization():
    state = TimerState(
        id="timer_123",
        label="Focus",
        initial_duration=300,
        remaining_seconds=300,
    )
    assert state.id == "timer_123"
    assert state.label == "Focus"
    assert state.initial_duration == 300
    assert state.remaining_seconds == 300
    assert not state.is_paused
    assert not state.is_complete

def test_timer_widget_manager_methods():
    manager = TimerWidgetManager()
    
    # Test format_mmss
    assert manager._format_mmss(1500) == "25:00"
    assert manager._format_mmss(45) == "00:45"
    assert manager._format_mmss(3665) == "01:01:05"

    # Test label matching
    assert manager._is_label_match("focus", "focus time", active_count=2)
    assert manager._is_label_match(None, "anything", active_count=1)
    assert manager._is_label_match("alarm", "Alarm: Wake up", active_count=2)
    assert manager._is_label_match("wake up", "Alarm: Wake up", active_count=2)

def test_alarm_state_and_snooze():
    state = TimerState(
        id="alarm_1",
        label="Alarm: Wake up",
        initial_duration=600,
        remaining_seconds=600,
        is_alarm=True,
        target_time_str="07:00 AM"
    )
    assert state.is_alarm
    assert state.target_time_str == "07:00 AM"
