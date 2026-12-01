"""
JARVIS — Native High-DPI Desktop Timer Popup & Mini-Pill Widget.

Provides a sleek floating GUI popup window styled strictly after the modern white card template:
- High-DPI crisp resolution scaling
- Big center countdown display (25:00) with subtitle label
- Top header with stopwatch icon, title, functional minimize button (-), and close/dismiss button (X)
- Functional Minimize (-): Collapses timer into a sleek floating Mini-Pill Widget (⏱ 24:59) floating high above taskbar; click to expand!
- Green Circular Button: Custom-drawn crisp vector Pause bars (no white box outline!) with universal 'pause_btn' tag binding
- Clicking anywhere on the green circle, pause bars, or label toggles Pause/Resume 100% reliably
- Completely in-process timer engine (pausing freezes countdown; completion only fires when countdown hits 00:00)
- Dismissing (✕) immediately cancels all ticks, beeps, and TTS
- Plays audio beeps & JARVIS speaks TTS alert aloud on completion
"""

from __future__ import annotations

import asyncio
import ctypes
import queue
import re
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

# Enable High-DPI Awareness on Windows for ultra-crisp high-resolution GUI
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# Light Theme Colors matching template screenshot
BG_CARD = "#ffffff"
BG_BORDER = "#e2e8f0"
TEXT_DARK = "#0f172a"
TEXT_MUTED = "#64748b"

GREEN_NORMAL = "#15803d"
GREEN_HOVER = "#166534"

GREY_NORMAL = "#f1f5f9"
GREY_HOVER = "#e2e8f0"
GREY_TEXT = "#334155"


@dataclass
class TimerState:
    id: str
    label: str
    initial_duration: int
    remaining_seconds: int
    is_alarm: bool = False
    target_time_str: str = ""
    is_paused: bool = False
    is_complete: bool = False
    is_minimized: bool = False


class TimerWidgetManager:
    """Manager for High-DPI native Tkinter timer popup & mini-pill windows."""

    def __init__(self) -> None:
        self._timers: dict[str, TimerState] = {}
        self._msg_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self._running = False
        self._thread: threading.Thread | None = None
        self._main_loop: asyncio.AbstractEventLoop | None = None

        self._root: tk.Tk | None = None
        self._widgets: dict[str, dict[str, Any]] = {}

    def ensure_started(self) -> None:
        """Ensure GUI background thread is running and record main event loop reference."""
        try:
            self._main_loop = asyncio.get_running_loop()
        except RuntimeError:
            pass

        if self._running and self._thread and self._thread.is_alive():
            return

        self._running = True
        self._thread = threading.Thread(
            target=self._run_gui,
            daemon=True,
            name="jarvis-timer-gui",
        )
        self._thread.start()
        logger.info("timer_widget_manager_started")

    # ── Tool / Voice Command Methods ─────────────────────────────────

    def create_timer(self, label: str, duration_seconds: int) -> str:
        """Create a new visual timer window."""
        self.ensure_started()
        timer_id = f"timer_{int(time.time() * 1000)}"
        self._msg_queue.put({
            "action": "create",
            "id": timer_id,
            "label": label,
            "duration": duration_seconds,
            "is_alarm": False,
        })
        return timer_id

    def create_alarm(self, label: str, duration_seconds: int, target_time_str: str = "") -> str:
        """Create a new visual alarm window displaying target time (e.g. 06:30 PM)."""
        self.ensure_started()
        alarm_id = f"alarm_{int(time.time() * 1000)}"
        full_label = label if "alarm" in label.lower() else f"Alarm: {label}"
        self._msg_queue.put({
            "action": "create",
            "id": alarm_id,
            "label": full_label,
            "duration": duration_seconds,
            "is_alarm": True,
            "target_time_str": target_time_str,
        })
        return alarm_id

    def create_reminder(self, title: str, message: str, duration_seconds: int = 0) -> str:
        """Create a new visual reminder window."""
        self.ensure_started()
        reminder_id = f"reminder_{int(time.time() * 1000)}"
        full_label = f"Reminder: {title}"
        self._msg_queue.put({
            "action": "create",
            "id": reminder_id,
            "label": full_label,
            "duration": max(1, duration_seconds),
            "is_alarm": False,
        })
        return reminder_id

    def pause_timer(self, label: str | None = None) -> tuple[bool, str]:
        """Pause running timer(s). Freezes countdown tick."""
        self.ensure_started()
        self._msg_queue.put({"action": "pause", "label": label})
        return True, f"Paused timer '{label or 'all'}'."

    def resume_timer(self, label: str | None = None) -> tuple[bool, str]:
        """Resume paused timer(s)."""
        self.ensure_started()
        self._msg_queue.put({"action": "resume", "label": label})
        return True, f"Resumed timer '{label or 'all'}'."

    def cancel_timer(self, label: str | None = None) -> tuple[bool, str]:
        """Dismiss/cancel timer(s) completely."""
        self.ensure_started()
        self._msg_queue.put({"action": "cancel", "label": label})
        return True, f"Dismissed timer '{label or 'all'}'."

    def repeat_timer(self, label: str | None = None) -> tuple[bool, str]:
        """Restart timer(s) back to initial duration."""
        self.ensure_started()
        self._msg_queue.put({"action": "repeat", "label": label})
        return True, f"Repeated timer '{label or 'all'}'."

    def snooze_alarm(self, label: str | None = None) -> tuple[bool, str]:
        """Snooze active/ringing alarm(s) by 5 minutes."""
        self.ensure_started()
        self._msg_queue.put({"action": "snooze", "label": label})
        return True, f"Snoozed alarm '{label or 'all'}' for 5 minutes."

    def minimize_timer(self, label: str | None = None) -> tuple[bool, str]:
        """Minimize timer popup window to floating mini pill."""
        self.ensure_started()
        self._msg_queue.put({"action": "minimize", "label": label})
        return True, f"Minimized timer '{label or 'all'}'."

    def show_timer(self, label: str | None = None) -> tuple[bool, str]:
        """Show/Restore minimized timer popup window."""
        self.ensure_started()
        self._msg_queue.put({"action": "show", "label": label})
        return True, f"Restored timer '{label or 'all'}'."

    # ── Tkinter GUI Runner Thread ─────────────────────────────────────

    def _run_gui(self) -> None:
        try:
            root = tk.Tk()
            self._root = root
            root.title("JARVIS Timers & Alarms")
            root.withdraw()

            def check_queue():
                try:
                    while True:
                        msg = self._msg_queue.get_nowait()
                        action = msg.get("action")
                        if action == "create":
                            self._gui_create_timer(
                                msg["id"],
                                msg["label"],
                                msg["duration"],
                                is_alarm=msg.get("is_alarm", False),
                                target_time_str=msg.get("target_time_str", ""),
                            )
                        elif action in ("pause", "resume", "cancel", "repeat", "snooze", "minimize", "show"):
                            self._gui_handle_action(action, msg.get("label"))
                except queue.Empty:
                    pass

                if self._running:
                    root.after(50, check_queue)

            def tick_loop():
                self._gui_tick()
                if self._running:
                    root.after(1000, tick_loop)

            root.after(50, check_queue)
            root.after(1000, tick_loop)
            root.mainloop()
        except Exception as e:
            logger.error("timer_gui_error", error=str(e))

    def _gui_create_timer(
        self,
        timer_id: str,
        label: str,
        duration: int,
        is_alarm: bool = False,
        target_time_str: str = "",
    ) -> None:
        """Construct high-resolution popup card window strictly matching template image."""
        if not self._root:
            return

        is_alarm = is_alarm or ("alarm" in label.lower())
        if is_alarm and not target_time_str:
            target_dt = datetime.now() + timedelta(seconds=duration)
            target_time_str = target_dt.strftime("%I:%M %p")

        t_state = TimerState(
            id=timer_id,
            label=label,
            initial_duration=duration,
            remaining_seconds=duration,
            is_alarm=is_alarm,
            target_time_str=target_time_str,
            is_paused=False,
            is_complete=False,
            is_minimized=False,
        )
        self._timers[timer_id] = t_state

        # ── 1. Full Card Window (360x340) ─────────────────────────────
        win = tk.Toplevel(self._root)
        win.title(f"{'Alarm' if is_alarm else 'Timer'} — {label}")
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.config(bg=BG_CARD)

        index = len(self._timers) - 1
        screen_w = win.winfo_screenwidth()
        screen_h = win.winfo_screenheight()
        w, h = 360, 340
        pos_x = screen_w - w - 30
        pos_y = screen_h - h - 70 - (index * 350)
        win.geometry(f"{w}x{h}+{pos_x}+{pos_y}")

        border_frame = tk.Frame(win, bg=BG_BORDER, bd=1, highlightthickness=0)
        border_frame.pack(fill=tk.BOTH, expand=True, padx=0, pady=0)

        card_container = tk.Frame(border_frame, bg=BG_CARD, highlightthickness=0)
        card_container.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        # Header Bar
        title_bar = tk.Frame(card_container, bg=BG_CARD, height=44, highlightthickness=0)
        title_bar.pack(fill=tk.X, side=tk.TOP, padx=16, pady=(12, 0))

        icon_symbol = "⏰" if is_alarm else "⏱"
        title_text = "Alarm" if is_alarm else "Timer"

        lbl_icon = tk.Label(title_bar, text=icon_symbol, bg=BG_CARD, fg=TEXT_DARK, font=("Segoe UI", 16))
        lbl_icon.pack(side=tk.LEFT, padx=(0, 6))

        lbl_title = tk.Label(
            title_bar,
            text=title_text,
            bg=BG_CARD,
            fg=TEXT_DARK,
            font=("Segoe UI", 13, "bold"),
            anchor="w",
        )
        lbl_title.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Minimize (-) and Close/Dismiss (X)
        btn_min = tk.Button(
            title_bar,
            text="—",
            bg=BG_CARD,
            fg=TEXT_MUTED,
            activebackground=GREY_HOVER,
            activeforeground=TEXT_DARK,
            bd=0,
            highlightthickness=0,
            font=("Segoe UI", 12, "bold"),
            command=lambda: self._gui_minimize_timer(timer_id),
            width=2,
            cursor="hand2",
        )
        btn_min.pack(side=tk.LEFT, padx=(0, 4))

        btn_close = tk.Button(
            title_bar,
            text="✕",
            bg=BG_CARD,
            fg=TEXT_MUTED,
            activebackground=GREY_HOVER,
            activeforeground=TEXT_DARK,
            bd=0,
            highlightthickness=0,
            font=("Segoe UI", 12, "bold"),
            command=lambda: self._gui_close_timer(timer_id),
            width=2,
            cursor="hand2",
        )
        btn_close.pack(side=tk.LEFT)

        # Drag Window functionality
        drag_data = {"x": 0, "y": 0}
        def _start_drag(e):
            drag_data["x"] = e.x
            drag_data["y"] = e.y
        def _on_drag(e):
            x = win.winfo_x() + (e.x - drag_data["x"])
            y = win.winfo_y() + (e.y - drag_data["y"])
            win.geometry(f"+{x}+{y}")

        title_bar.bind("<Button-1>", _start_drag)
        title_bar.bind("<B1-Motion>", _on_drag)
        lbl_title.bind("<Button-1>", _start_drag)
        lbl_title.bind("<B1-Motion>", _on_drag)

        # Center Countdown/Target Body
        body_frame = tk.Frame(card_container, bg=BG_CARD, highlightthickness=0)
        body_frame.pack(fill=tk.BOTH, expand=True, padx=16, pady=(10, 0))

        countdown_str = self._format_mmss(duration)
        display_str = target_time_str if is_alarm else countdown_str
        clean_sub = label.replace("Alarm: ", "").replace("alarm: ", "").strip() if is_alarm else label

        lbl_time = tk.Label(
            body_frame,
            text=display_str,
            bg=BG_CARD,
            fg=TEXT_DARK,
            font=("Segoe UI", 38 if is_alarm else 44, "bold"),
        )
        lbl_time.pack(pady=(4, 0))

        lbl_sub = tk.Label(
            body_frame,
            text=clean_sub or ("Alarm" if is_alarm else "Focus time"),
            bg=BG_CARD,
            fg=TEXT_MUTED,
            font=("Segoe UI", 11),
        )
        lbl_sub.pack(pady=(0, 10))

        # Bottom Action Row
        action_row = tk.Frame(card_container, bg=BG_CARD, highlightthickness=0)
        action_row.pack(fill=tk.X, side=tk.BOTTOM, padx=16, pady=(0, 16))

        # Left Slot: Reset / Snooze Button
        canvas_left = tk.Canvas(action_row, width=64, height=76, bg=BG_CARD, highlightthickness=0, bd=0, cursor="hand2")

        oval_left = canvas_left.create_oval(6, 4, 58, 56, fill=GREY_NORMAL, outline="")
        icon_left = canvas_left.create_text(32, 30, text="↺", fill=GREY_TEXT, font=("Segoe UI", 16, "bold"))
        txt_left = canvas_left.create_text(32, 64, text="Reset", fill=TEXT_MUTED, font=("Segoe UI", 9))

        def _left_click(e):
            t = self._timers.get(timer_id)
            if not t:
                return
            if t.is_alarm:
                self._gui_snooze_alarm(timer_id)
            else:
                self._gui_repeat(timer_id)

        canvas_left.bind("<Button-1>", _left_click)
        canvas_left.bind("<Enter>", lambda e: canvas_left.itemconfig(oval_left, fill=GREY_HOVER))
        canvas_left.bind("<Leave>", lambda e: canvas_left.itemconfig(oval_left, fill=GREY_NORMAL))

        # Center Slot: Large Green Primary Circle Button (Pause / Resume / Repeat)
        canvas_center = tk.Canvas(action_row, width=80, height=88, bg=BG_CARD, highlightthickness=0, bd=0, cursor="hand2")

        oval_center = canvas_center.create_oval(6, 2, 74, 70, fill=GREEN_NORMAL, outline="")

        # Draw 2 clean filled white vertical bars for Pause (NO white box outline!)
        bar1 = canvas_center.create_rectangle(33, 24, 38, 48, fill="#ffffff", outline="")
        bar2 = canvas_center.create_rectangle(42, 24, 47, 48, fill="#ffffff", outline="")
        poly_resume = None
        icon_repeat = None

        txt_center = canvas_center.create_text(40, 78, text="Pause", fill=TEXT_MUTED, font=("Segoe UI", 9, "bold"))

        # Bind click event to ENTIRE green canvas area (fires exactly ONCE)
        def _center_click(e):
            t = self._timers.get(timer_id)
            if not t:
                return
            if t.is_complete:
                self._gui_repeat(timer_id)
            else:
                self._gui_toggle_pause(timer_id)

        canvas_center.bind("<Button-1>", _center_click)
        canvas_center.bind("<Enter>", lambda e: canvas_center.itemconfig(oval_center, fill=GREEN_HOVER))
        canvas_center.bind("<Leave>", lambda e: canvas_center.itemconfig(oval_center, fill=GREEN_NORMAL))

        # Right Slot: Dismiss Button
        canvas_right = tk.Canvas(action_row, width=64, height=76, bg=BG_CARD, highlightthickness=0, bd=0, cursor="hand2")

        oval_right = canvas_right.create_oval(6, 4, 58, 56, fill=GREY_NORMAL, outline="")
        icon_right = canvas_right.create_text(32, 30, text="✕", fill=GREY_TEXT, font=("Segoe UI", 14, "bold"))
        txt_right = canvas_right.create_text(32, 64, text="Dismiss", fill=TEXT_MUTED, font=("Segoe UI", 9))

        def _right_click(e):
            self._gui_close_timer(timer_id)
        canvas_right.bind("<Button-1>", _right_click)
        canvas_right.bind("<Enter>", lambda e: canvas_right.itemconfig(oval_right, fill=GREY_HOVER))
        canvas_right.bind("<Leave>", lambda e: canvas_right.itemconfig(oval_right, fill=GREY_NORMAL))

        # Show buttons based on Alarm vs Timer
        if is_alarm:
            # Alarms show ONLY Dismiss button while pending countdown
            canvas_left.pack_forget()
            canvas_center.pack_forget()
            canvas_right.pack(side=tk.LEFT, expand=True)
        else:
            canvas_left.pack(side=tk.LEFT, expand=True)
            canvas_center.pack(side=tk.LEFT, expand=True)
            canvas_right.pack(side=tk.LEFT, expand=True)

        # ── 2. Floating Mini-Pill Window (145x44) positioned HIGHER (140px) above Taskbar ──
        mini_win = tk.Toplevel(self._root)
        mini_win.title(f"Timer Pill — {label}")
        mini_win.overrideredirect(True)
        mini_win.attributes("-topmost", True)
        mini_win.config(bg=BG_CARD)

        mini_w, mini_h = 145, 44
        # Positioned 140px higher from screen bottom to float cleanly high above Taskbar
        mini_x = screen_w - mini_w - 20
        mini_y = screen_h - mini_h - 140 - (index * 55)
        mini_win.geometry(f"{mini_w}x{mini_h}+{mini_x}+{mini_y}")

        mini_border = tk.Frame(mini_win, bg=GREEN_NORMAL, bd=1, highlightthickness=0)
        mini_border.pack(fill=tk.BOTH, expand=True)

        mini_card = tk.Frame(mini_border, bg="#0f172a", highlightthickness=0, cursor="hand2")
        mini_card.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        lbl_mini_text = tk.Label(
            mini_card,
            text=f"{icon_symbol} {countdown_str}",
            bg="#0f172a",
            fg="#f8fafc",
            font=("Segoe UI", 11, "bold"),
            cursor="hand2",
        )
        lbl_mini_text.pack(expand=True)

        def _restore_from_pill(e):
            self._gui_show_timer(timer_id)

        mini_card.bind("<Button-1>", _restore_from_pill)
        lbl_mini_text.bind("<Button-1>", _restore_from_pill)
        mini_win.withdraw()  # Start hidden

        # Store references
        self._widgets[timer_id] = {
            "win": win,
            "mini_win": mini_win,
            "lbl_time": lbl_time,
            "lbl_sub": lbl_sub,
            "lbl_mini_text": lbl_mini_text,
            "canvas_left": canvas_left,
            "oval_left": oval_left,
            "icon_left": icon_left,
            "txt_left": txt_left,
            "canvas_center": canvas_center,
            "oval_center": oval_center,
            "bar1": bar1,
            "bar2": bar2,
            "poly_resume": poly_resume,
            "icon_repeat": icon_repeat,
            "txt_center": txt_center,
            "canvas_right": canvas_right,
            "_center_click": _center_click,
        }

    def _gui_tick(self) -> None:
        """Every-second countdown update."""
        for timer_id, t in list(self._timers.items()):
            if t.is_paused or t.is_complete:
                continue

            t.remaining_seconds -= 1
            w = self._widgets.get(timer_id)
            if not w:
                continue

            if t.is_alarm:
                # Alarms display formatted target time e.g. "06:30 PM"
                w["lbl_time"].config(text=t.target_time_str)
                w["lbl_mini_text"].config(text=f"⏰ {t.target_time_str}")
            else:
                # Timers display ticking MM:SS countdown
                mmss = self._format_mmss(t.remaining_seconds)
                w["lbl_time"].config(text=mmss)
                w["lbl_mini_text"].config(text=f"⏱ {mmss}")

            # When timer or alarm reaches 0:
            if t.remaining_seconds <= 0:
                t.is_complete = True
                t.remaining_seconds = 0
                clean_lbl = t.label.replace("Alarm: ", "").replace("alarm: ", "").strip()

                if t.is_alarm:
                    # Alarm ringing state: red target time and ringing label
                    w["lbl_time"].config(text=t.target_time_str, fg="#dc2626")
                    w["lbl_sub"].config(text=f"🔔 ALARM RINGING! ({clean_lbl or 'Alarm'})", fg="#dc2626")
                    w["lbl_mini_text"].config(text="🔔 ALARM RINGING!", fg="#ef4444")

                    # Present Snooze (+5m) button and Dismiss button!
                    canvas_left = w["canvas_left"]
                    canvas_left.pack(side=tk.LEFT, expand=True)
                    canvas_left.itemconfig(w["icon_left"], text="💤")
                    canvas_left.itemconfig(w["txt_left"], text="Snooze")

                    canvas_right = w["canvas_right"]
                    canvas_right.pack(side=tk.LEFT, expand=True)
                else:
                    # Timer completion state
                    w["lbl_time"].config(text="00:00")
                    w["lbl_sub"].config(text=f"{t.label} (Time's up!)", fg="#dc2626")
                    w["lbl_mini_text"].config(text="🔔 TIME'S UP!", fg="#ef4444")

                    # Show ONLY Repeat button in the center when timer ends
                    cc = w["canvas_center"]
                    if w.get("bar1"):
                        cc.delete(w["bar1"])
                        w["bar1"] = None
                    if w.get("bar2"):
                        cc.delete(w["bar2"])
                        w["bar2"] = None
                    if w.get("poly_resume"):
                        cc.delete(w["poly_resume"])
                        w["poly_resume"] = None
                    if not w.get("icon_repeat"):
                        w["icon_repeat"] = cc.create_text(40, 36, text="🔁", fill="#ffffff", font=("Segoe UI", 18, "bold"))
                    cc.itemconfig(w["txt_center"], text="Repeat")
                    cc.pack(side=tk.LEFT, expand=True)

                # If minimized, restore card window automatically so user sees completion
                if t.is_minimized:
                    self._gui_show_timer(timer_id)

                # Play audio beep ONLY + JARVIS TTS
                threading.Thread(
                    target=self._notify_completion,
                    args=(t.label,),
                    daemon=True,
                ).start()

    def _notify_completion(self, label: str) -> None:
        """Play alert sound & speak JARVIS notification on completion."""
        try:
            # 1. Beep audio sound
            try:
                import winsound
                for _ in range(3):
                    winsound.Beep(800, 300)
                    time.sleep(0.1)
            except Exception:
                pass

            # 2. Speak via JARVIS's native TTS engine on the main event loop
            if self._main_loop and self._main_loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    self._async_speak(label),
                    self._main_loop,
                )
            else:
                # Fallback to Windows SAPI synthesizer if main loop is unavailable
                try:
                    import platform
                    import subprocess
                    if platform.system() == "Windows":
                        text = f"Sir, your timer for {label or 'focus'} has completed!"
                        escaped_text = text.replace("'", "''")
                        cmd = (
                            f"Add-Type -AssemblyName System.Speech; "
                            f"$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                            f"$synth.Speak('{escaped_text}');"
                        )
                        subprocess.Popen(
                            ["powershell", "-Command", cmd],
                            creationflags=subprocess.CREATE_NO_WINDOW,
                        )
                except Exception as e:
                    logger.error("timer_tts_speech_failed", error=str(e))
        except Exception as e:
            logger.debug("timer_notify_completion_failed", error=str(e))

    async def _async_speak(self, label: str) -> None:
        """Speak completion/alert using JARVIS's primary native TTS engine."""
        try:
            from jarvis.voice.tts import speak as tts_speak
            is_alarm = "alarm" in label.lower()
            kind = "alarm" if is_alarm else "timer"
            action = "is ringing" if is_alarm else "has completed"
            clean_label = label.replace("Alarm: ", "").replace("alarm: ", "").strip()
            await tts_speak(f"Sir, your {kind} for {clean_label or 'focus'} {action}!")
        except Exception as e:
            logger.error("timer_tts_speech_failed", error=str(e))

    def _gui_toggle_pause(self, timer_id: str) -> None:
        """Toggle pause/resume state."""
        t = self._timers.get(timer_id)
        w = self._widgets.get(timer_id)
        if not t or not w or t.is_complete:
            return

        t.is_paused = not t.is_paused
        mmss = self._format_mmss(t.remaining_seconds)
        cc = w["canvas_center"]

        if t.is_paused:
            w["lbl_sub"].config(text=f"{t.label} (Paused)", fg="#d97706")
            w["lbl_mini_text"].config(text=f"⏸ {mmss}")
            cc.itemconfig(w["txt_center"], text="Resume")

            # Replace Pause bars with Resume Triangle (▶)
            if w.get("bar1"):
                cc.delete(w["bar1"])
                w["bar1"] = None
            if w.get("bar2"):
                cc.delete(w["bar2"])
                w["bar2"] = None
            if not w.get("poly_resume"):
                w["poly_resume"] = cc.create_polygon(34, 24, 34, 48, 52, 36, fill="#ffffff", outline="")

            logger.info("timer_paused", timer_id=timer_id, label=t.label)
        else:
            w["lbl_sub"].config(text=t.label or "Focus time", fg=TEXT_MUTED)
            w["lbl_mini_text"].config(text=f"⏱ {mmss}")
            cc.itemconfig(w["txt_center"], text="Pause")

            # Replace Resume Triangle with Pause bars
            if w.get("poly_resume"):
                cc.delete(w["poly_resume"])
                w["poly_resume"] = None
            if not w.get("bar1"):
                w["bar1"] = cc.create_rectangle(33, 24, 38, 48, fill="#ffffff", outline="")
            if not w.get("bar2"):
                w["bar2"] = cc.create_rectangle(42, 24, 47, 48, fill="#ffffff", outline="")

            logger.info("timer_resumed", timer_id=timer_id, label=t.label)

    def _gui_repeat(self, timer_id: str) -> None:
        """Reset countdown back to initial duration."""
        t = self._timers.get(timer_id)
        w = self._widgets.get(timer_id)
        if not t or not w:
            return

        t.remaining_seconds = t.initial_duration
        t.is_paused = False
        t.is_complete = False

        mmss = self._format_mmss(t.remaining_seconds)
        w["lbl_time"].config(text=mmss)
        w["lbl_sub"].config(text=t.label or "Focus time", fg=TEXT_MUTED)
        w["lbl_mini_text"].config(text=f"⏱ {mmss}", fg="#f8fafc")

        cc = w["canvas_center"]
        if w.get("icon_repeat"):
            cc.delete(w["icon_repeat"])
            w["icon_repeat"] = None
        if w.get("poly_resume"):
            cc.delete(w["poly_resume"])
            w["poly_resume"] = None
        if not w.get("bar1"):
            w["bar1"] = cc.create_rectangle(33, 24, 38, 48, fill="#ffffff", outline="")
        if not w.get("bar2"):
            w["bar2"] = cc.create_rectangle(42, 24, 47, 48, fill="#ffffff", outline="")

        cc.itemconfig(w["txt_center"], text="Pause")
        logger.info("timer_repeated", timer_id=timer_id, label=t.label)

    def _gui_snooze_alarm(self, timer_id: str) -> None:
        """Snooze alarm for 5 minutes (300 seconds)."""
        t = self._timers.get(timer_id)
        w = self._widgets.get(timer_id)
        if not t or not w:
            return

        # Add 300 seconds (5 minutes)
        t.remaining_seconds = 300
        t.initial_duration = 300
        t.is_paused = False
        t.is_complete = False

        new_target = datetime.now() + timedelta(seconds=300)
        t.target_time_str = new_target.strftime("%I:%M %p")

        clean_lbl = t.label.replace("Alarm: ", "").replace("alarm: ", "").strip()
        w["lbl_time"].config(text=t.target_time_str, fg=TEXT_DARK)
        w["lbl_sub"].config(text=f"{clean_lbl or 'Alarm'} (Snoozed 5m)", fg=TEXT_MUTED)
        w["lbl_mini_text"].config(text=f"⏰ {t.target_time_str}", fg="#f8fafc")

        # Hide Snooze button while countdown is active during snooze period
        if w.get("canvas_left"):
            w["canvas_left"].pack_forget()

        logger.info("alarm_snoozed", timer_id=timer_id, new_target=t.target_time_str)

    def _gui_minimize_timer(self, timer_id: str) -> None:
        """Minimize timer card window into floating Mini-Pill."""
        t = self._timers.get(timer_id)
        w = self._widgets.get(timer_id)
        if t and w:
            t.is_minimized = True
            if w.get("win"):
                w["win"].withdraw()
            if w.get("mini_win"):
                w["mini_win"].deiconify()
                w["mini_win"].attributes("-topmost", True)
            logger.info("timer_minimized_to_pill", timer_id=timer_id)

    def _gui_show_timer(self, timer_id: str) -> None:
        """Restore/Show timer card window from Mini-Pill."""
        t = self._timers.get(timer_id)
        w = self._widgets.get(timer_id)
        if t and w:
            t.is_minimized = False
            if w.get("mini_win"):
                w["mini_win"].withdraw()
            if w.get("win"):
                w["win"].deiconify()
                w["win"].attributes("-topmost", True)
            logger.info("timer_restored_from_pill", timer_id=timer_id)

    def _gui_close_timer(self, timer_id: str) -> None:
        """Dismiss timer completely (stops ticks, destroys windows, clears memory)."""
        t = self._timers.pop(timer_id, None)
        w = self._widgets.pop(timer_id, None)

        if t:
            t.is_complete = True  # Halt any pending tick loops

        if w:
            if w.get("win"):
                try:
                    w["win"].destroy()
                except Exception:
                    pass
            if w.get("mini_win"):
                try:
                    w["mini_win"].destroy()
                except Exception:
                    pass

        if t:
            logger.info("timer_dismissed", timer_id=timer_id, label=t.label)
            if self._main_loop and self._main_loop.is_running():
                try:
                    asyncio.run_coroutine_threadsafe(
                        self._async_dismiss_timer(t.label),
                        self._main_loop,
                    )
                except Exception:
                    pass

    async def _async_dismiss_timer(self, label: str) -> None:
        try:
            from jarvis.tools.reminder_ops import dismiss_timer
            await dismiss_timer(label)
        except Exception:
            pass

    def _gui_handle_action(self, action: str, label: str | None) -> None:
        """Handle voice command actions with smart fuzzy label matching."""
        active_count = len(self._timers)

        for timer_id, t in list(self._timers.items()):
            if self._is_label_match(label, t.label, active_count):
                if action == "pause" and not t.is_paused and not t.is_complete and not t.is_alarm:
                    self._gui_toggle_pause(timer_id)
                elif action == "resume" and t.is_paused and not t.is_complete and not t.is_alarm:
                    self._gui_toggle_pause(timer_id)
                elif action in ("snooze", "repeat") and t.is_alarm:
                    self._gui_snooze_alarm(timer_id)
                elif action == "repeat" and not t.is_alarm:
                    self._gui_repeat(timer_id)
                elif action == "cancel":
                    self._gui_close_timer(timer_id)
                elif action == "minimize":
                    self._gui_minimize_timer(timer_id)
                elif action == "show":
                    self._gui_show_timer(timer_id)

    @staticmethod
    def _is_label_match(target_label: str | None, timer_label: str, active_count: int) -> bool:
        """Smart fuzzy matching so voice commands match active timers reliably."""
        if active_count == 1:
            return True

        lbl = (target_label or "").strip().lower()
        t_lbl = (timer_label or "").strip().lower()

        if not lbl or lbl in ("all", "timer", "timers", "alarm", "alarms", "everything", ""):
            return True

        if lbl in t_lbl or t_lbl in lbl:
            return True

        lbl_words = set(re.findall(r"\w+", lbl)) - {"timer", "timers", "alarm", "alarms", "for", "the", "a", "an", "minute", "minutes", "sec", "second", "seconds"}
        t_words = set(re.findall(r"\w+", t_lbl)) - {"timer", "timers", "alarm", "alarms", "for", "the", "a", "an", "minute", "minutes", "sec", "second", "seconds"}
        if not lbl_words or (lbl_words & t_words):
            return True

        return False

    @staticmethod
    def _format_mmss(seconds: int) -> str:
        m, s = divmod(max(0, seconds), 60)
        h, m = divmod(m, 60)
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"


# Singleton instance
timer_widget_manager = TimerWidgetManager()
