"""
JARVIS — Desktop Listening & Speaking WebM Video Overlay Widget.

A sleek, modern floating pill widget in the bottom-right corner of the screen
that plays animated WebM videos (sleeping.webm, thinking.webm, speaking.webm)
with liquid glass highlights and infinite seamless looping per state.
"""

from __future__ import annotations

import math
import os
import queue
import threading
import time
import tkinter as tk
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageTk
import structlog

from jarvis.core.event_bus import Event, EventType, event_bus

logger = structlog.get_logger(__name__)

# Widget states
STATE_HIDDEN = "hidden"
STATE_LISTENING = "listening"
STATE_THINKING = "thinking"
STATE_SPEAKING = "speaking"
STATE_SLEEPING = "sleeping"

CHROMA_KEY = "#000001"  # Transparent key color for Windows transparent window

ASSETS_DIR = r"c:\Users\aamir amin\Desktop\jarvis\assets"


class OverlayWidget:
    """
    Frameless desktop overlay widget displaying looping WebM video animations with liquid glass highlights.

    Subscribes to EventBus voice/system events:
    - 🪐 Sleeping: Loops assets/sleeping.webm
    - 👂 Listening: Loops assets/listening.webm
    - 🧪 Thinking: Loops assets/thinking.webm
    - 🔊 Speaking: Loops assets/speaking.webm
    - Auto-hides when JARVIS goes back to standby after idle timeout.
    """

    def __init__(self) -> None:
        self._msg_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._running = False

        # GUI elements & Video Frame Caches
        self._root: tk.Tk | None = None
        self._canvas: tk.Canvas | None = None
        self._canvas_img_id: int | None = None
        self._current_tk_img: ImageTk.PhotoImage | None = None

        self._current_state = STATE_HIDDEN
        self._anim_frame = 0
        self._hide_timer_id: str | None = None

        # Video Frame Caches for 0% CPU playback
        self._video_cache: dict[str, list[Image.Image]] = {}

        # Drag tracking
        self._drag_start_x = 0
        self._drag_start_y = 0

    def start(self) -> None:
        """Start the overlay widget in a background thread."""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(
            target=_run_gui,
            args=(self,),
            daemon=True,
            name="jarvis-overlay-gui",
        )
        self._thread.start()

        # Subscribe to EventBus events
        event_bus.subscribe(EventType.VOICE_WAKE, self._on_event)
        event_bus.subscribe(EventType.VOICE_LISTENING, self._on_event)
        event_bus.subscribe(EventType.VOICE_TRANSCRIPT, self._on_event)
        event_bus.subscribe(EventType.VOICE_TTS_START, self._on_event)
        event_bus.subscribe(EventType.VOICE_TTS_END, self._on_event)
        event_bus.subscribe(EventType.VOICE_INTERRUPTED, self._on_event)
        event_bus.subscribe(EventType.VOICE_SLEEP, self._on_event)
        event_bus.subscribe(EventType.SYSTEM_SHUTDOWN, self._on_event)

        logger.info("overlay_widget_started")

    async def _on_event(self, event: Event) -> None:
        """Handle event bus events asynchronously."""
        if event.type == EventType.VOICE_WAKE or event.type == EventType.VOICE_LISTENING:
            self._msg_queue.put({"state": STATE_LISTENING, "text": "JARVIS Listening..."})
        elif event.type == EventType.VOICE_TRANSCRIPT:
            self._msg_queue.put({"state": STATE_THINKING, "text": "Thinking..."})
        elif event.type == EventType.VOICE_TTS_START:
            self._msg_queue.put({"state": STATE_SPEAKING, "text": "JARVIS Speaking..."})
        elif event.type == EventType.VOICE_TTS_END:
            self._msg_queue.put({"state": STATE_SLEEPING, "text": "Sleeping..."})
        elif event.type == EventType.VOICE_INTERRUPTED:
            self._msg_queue.put({"state": STATE_LISTENING, "text": "JARVIS Listening..."})
        elif event.type == EventType.VOICE_SLEEP:
            self._msg_queue.put({"state": STATE_SLEEPING, "text": "Sleeping..."})
        elif event.type == EventType.SYSTEM_SHUTDOWN:
            self._msg_queue.put({"action": "quit"})

    def stop(self) -> None:
        """Stop the widget."""
        self._running = False
        self._msg_queue.put({"action": "quit"})


def _preload_webm_video(video_path: str, target_w: int = 384, target_h: int = 192) -> list[Image.Image]:
    """Preload WebM video frames into memory with clean capsule mask keying (zero black border)."""
    import sys
    frames: list[Image.Image] = []
    if not os.path.exists(video_path):
        logger.warning("webm_asset_missing", path=video_path)
        return frames

    try:
        # Redirect C-level stderr (fd 2) to silence ffmpeg container EOF warnings
        stderr_fd = sys.stderr.fileno()
        devnull = open(os.devnull, "w")
        old_stderr = os.dup(stderr_fd)
        os.dup2(devnull.fileno(), stderr_fd)

        try:
            cap = cv2.VideoCapture(video_path)
            while cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    break

                resized = cv2.resize(frame, (target_w, target_h), interpolation=cv2.INTER_AREA)
                rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
                gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)

                # Locate the pill capsule boundary
                mask_pixels = gray > 20
                y_idx, x_idx = np.where(mask_pixels)
                if len(x_idx) > 0 and len(y_idx) > 0:
                    x0, y0, x1, y1 = np.min(x_idx) + 1, np.min(y_idx) + 1, np.max(x_idx) - 1, np.max(y_idx) - 1
                    pill_h = y1 - y0
                    radius = pill_h // 2

                    # Create crisp rounded capsule mask inside pill boundary
                    mask_img = Image.new("L", (target_w, target_h), 0)
                    m_draw = ImageDraw.Draw(mask_img)
                    m_draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=255)
                    mask_arr = np.array(mask_img)
                else:
                    mask_arr = np.where(gray > 20, 255, 0).astype(np.uint8)

                rgba = np.dstack((rgb, mask_arr))

                # Set transparent background pixels to Windows transparentcolor key `#000001`
                dark_mask = mask_arr == 0
                rgba[dark_mask, 0] = 0
                rgba[dark_mask, 1] = 0
                rgba[dark_mask, 2] = 1

                img = Image.fromarray(rgba)
                frames.append(img)
            cap.release()
        finally:
            os.dup2(old_stderr, stderr_fd)
            os.close(old_stderr)
            devnull.close()
    except Exception as e:
        logger.error("webm_preload_failed", error=str(e), path=video_path)

    return frames


def _run_gui(overlay: OverlayWidget) -> None:
    """Tkinter mainloop runner thread."""
    try:
        # Preload WebM video assets into memory on thread startup
        asset_map = {
            STATE_SLEEPING: os.path.join(ASSETS_DIR, "sleeping.webm"),
            STATE_THINKING: os.path.join(ASSETS_DIR, "thinking.webm"),
            STATE_LISTENING: os.path.join(ASSETS_DIR, "listening.webm"),
            STATE_SPEAKING: os.path.join(ASSETS_DIR, "speaking.webm"),
        }

        # 384x192 dimensions (25% smaller, 2:1 ratio)
        win_w, win_h = 384, 192
        for state_key, v_path in asset_map.items():
            if state_key not in overlay._video_cache:
                overlay._video_cache[state_key] = _preload_webm_video(v_path, win_w, win_h)

        root = tk.Tk()
        overlay._root = root

        root.title("JARVIS Overlay")
        root.overrideredirect(True)  # Frameless window
        root.attributes("-topmost", True)  # Always on top
        root.attributes("-alpha", 0.98)  # Semi-transparent window

        # Windows chroma-key transparency setup
        root.config(bg=CHROMA_KEY)
        try:
            root.wm_attributes("-transparentcolor", CHROMA_KEY)
        except Exception:
            pass

        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        # Moved closer to the bottom-right corner
        pos_x = screen_w - win_w - 15
        pos_y = screen_h - win_h - 35

        root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")

        # Canvas container
        canvas = tk.Canvas(
            root,
            width=win_w,
            height=win_h,
            bg=CHROMA_KEY,
            highlightthickness=0,
            bd=0,
        )
        canvas.pack(fill=tk.BOTH, expand=True)
        overlay._canvas = canvas

        # Mouse Dragging logic to move window
        def _start_drag(event):
            overlay._drag_start_x = event.x
            overlay._drag_start_y = event.y

        def _on_drag(event):
            x = root.winfo_x() + (event.x - overlay._drag_start_x)
            y = root.winfo_y() + (event.y - overlay._drag_start_y)
            root.geometry(f"+{x}+{y}")

        canvas.bind("<Button-1>", _start_drag)
        canvas.bind("<B1-Motion>", _on_drag)

        # Right-click context menu
        menu = tk.Menu(root, tearoff=0, bg="#0f172a", fg="#e2e8f0", activebackground="#0284c7", activeforeground="#ffffff")

        def _do_shutdown():
            import signal
            logger.info("overlay_right_click_shutdown")
            os.kill(os.getpid(), signal.SIGINT)

        menu.add_command(label="🔴 Shutdown JARVIS", command=_do_shutdown)
        menu.add_command(label="👁️ Hide Widget", command=root.withdraw)

        def _show_menu(event):
            try:
                menu.tk_popup(event.x_root, event.y_root)
            finally:
                menu.grab_release()

        canvas.bind("<Button-3>", _show_menu)

        # Start hidden by default
        root.withdraw()

        def check_queue():
            """Poll event bus message queue."""
            try:
                while True:
                    msg = overlay._msg_queue.get_nowait()
                    if msg.get("action") == "quit":
                        root.destroy()
                        return

                    state = msg.get("state")
                    text = msg.get("text", "")

                    if state:
                        _apply_state(overlay, root, state, text)

            except queue.Empty:
                pass

            if overlay._running:
                root.after(40, check_queue)

        def animation_loop():
            """Smooth 30 FPS WebM video animation loop."""
            if overlay._running and overlay._current_state != STATE_HIDDEN:
                overlay._anim_frame += 1
                _render_webm_frame(overlay, win_w, win_h)
            root.after(33, animation_loop)  # ~30 FPS

        root.after(40, check_queue)
        root.after(33, animation_loop)
        root.mainloop()

    except Exception as e:
        logger.error("overlay_gui_failed", error=str(e))


def _apply_state(overlay: OverlayWidget, root: tk.Tk, state: str, text: str) -> None:
    """Update widget state and visibility."""
    if overlay._current_state != state:
        overlay._current_state = state
        overlay._anim_frame = 0  # Reset video frame index to 0 when state changes

    if overlay._hide_timer_id:
        try:
            root.after_cancel(overlay._hide_timer_id)
        except Exception:
            pass
        overlay._hide_timer_id = None

    if state == STATE_HIDDEN:
        root.withdraw()
        return

    root.deiconify()
    root.attributes("-topmost", True)

    if state == STATE_SLEEPING:
        # Auto-hide sleeping widget after 5 seconds of inactivity
        overlay._hide_timer_id = root.after(
            5000, lambda: _apply_state(overlay, root, STATE_HIDDEN, "")
        )


def _render_webm_frame(overlay: OverlayWidget, win_w: int, win_h: int) -> None:
    """Render pure WebM video frames cleanly onto Canvas without extra borders or overlays."""
    if not overlay._canvas or overlay._current_state == STATE_HIDDEN:
        return

    state = overlay._current_state
    frames = overlay._video_cache.get(state, [])

    if not frames:
        return

    # Seamless infinite video looping per state
    frame_idx = overlay._anim_frame % len(frames)
    final_img = frames[frame_idx]

    # Push preloaded video frame to Tkinter Canvas
    tk_img = ImageTk.PhotoImage(final_img)
    if overlay._canvas_img_id is None:
        overlay._canvas_img_id = overlay._canvas.create_image(0, 0, image=tk_img, anchor="nw")
    else:
        overlay._canvas.itemconfig(overlay._canvas_img_id, image=tk_img)

    # Retain reference to prevent Python garbage collection
    overlay._current_tk_img = tk_img



# Singleton instance
overlay_widget = OverlayWidget()


