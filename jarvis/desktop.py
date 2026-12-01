"""
JARVIS — Native Windows Desktop Application Manager.

Provides a native Windows application window (via pywebview / Edge WebView2)
and System Tray integration (via pystray).

When the user minimizes or closes the window, JARVIS hides to the system tray
and remains 100% active in the background, listening for voice commands.
"""

from __future__ import annotations

import os
import sys
import time
import json
import threading
from typing import Any

import webview
import pystray
from PIL import Image, ImageDraw
import structlog

logger = structlog.get_logger(__name__)

# Global handles
_window: webview.Window | None = None
_tray_icon: pystray.Icon | None = None
_is_quitting: bool = False


def _create_tray_image() -> Image.Image:
    """Load or create the sleek JARVIS cyan circle icon for the Windows system tray."""
    logo_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "jarvis_logo.png"))
    if os.path.exists(logo_path):
        try:
            return Image.open(logo_path)
        except Exception:
            pass

    width = 64
    height = 64
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    dc = ImageDraw.Draw(image)

    # Outer cyan ring
    dc.ellipse([4, 4, width - 4, height - 4], outline="#06b6d4", width=5)
    # Inner cyan stroke ring (middle area remains transparent)
    dc.ellipse([12, 12, width - 12, height - 12], outline="#22d3ee", width=2)
    # Center bright blue core
    dc.ellipse([24, 24, width - 24, height - 24], fill="#38bdf8")

    return image


def _on_show_window(icon: pystray.Icon, item: Any) -> None:
    """Restore and bring the JARVIS window to focus."""
    global _window
    if _window:
        try:
            _window.show()
            _window.restore()
        except Exception as e:
            logger.error("error_showing_window", error=str(e))


def _on_quit_app(icon: pystray.Icon, item: Any) -> None:
    """Fully exit JARVIS desktop app and background services."""
    global _is_quitting, _window, _tray_icon
    logger.info("quit_requested_from_tray")
    _is_quitting = True

    if _tray_icon:
        try:
            _tray_icon.stop()
        except Exception:
            pass

    if _window:
        try:
            _window.destroy()
        except Exception:
            pass

    # Trigger process exit
    os._exit(0)


def _on_window_closing() -> bool:
    """
    Called when user clicks the 'X' button on the native window.
    Instead of exiting the process, hide window to system tray.
    """
    global _is_quitting, _window
    if _is_quitting:
        return True

    logger.info("window_closing_intercepted_hiding_to_tray")
    if _window:
        try:
            _window.hide()
        except Exception as e:
            logger.error("error_hiding_window", error=str(e))

    # Notify user via system tray
    if _tray_icon:
        try:
            _tray_icon.notify(
                "JARVIS is running in the background.\nSay 'Jarvis' or click here to open.",
                "JARVIS Background Mode"
            )
        except Exception:
            pass

    # Return False to prevent pywebview from destroying window
    return False


def setup_system_tray() -> None:
    """Initialize system tray icon in a background thread."""
    global _tray_icon
    image = _create_tray_image()

    menu = pystray.Menu(
        pystray.MenuItem("Show JARVIS", _on_show_window, default=True),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Voice Command Mode: Active", lambda icon, item: None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit JARVIS", _on_quit_app),
    )

    _tray_icon = pystray.Icon("JARVIS", image, "J.A.R.V.I.S. Assistant", menu)

    def _run_tray():
        try:
            _tray_icon.run()
        except Exception as e:
            logger.error("tray_icon_error", error=str(e))

    tray_thread = threading.Thread(target=_run_tray, daemon=True)
    tray_thread.start()
    logger.info("system_tray_initialized")


def get_loading_screen_html(target_url: str, is_light: bool = False, enable_secrets: bool = False) -> str:
    """Return embedded HTML splash screen rendering the official Lottie loading animation.

    Uses `loading (1).json` / `loading.lottie` for exact frame-by-frame vector motion
    and matches the chosen light or dark JARVIS UI theme. Also includes secret heart canvas
    animation toggle when secrets are enabled and key 'A' is pressed.
    """
    cont_dir = os.path.join(os.path.dirname(__file__), "cont")
    json_path = os.path.join(cont_dir, "loading (1).json")
    js_path = os.path.join(cont_dir, "lottie.min.js")

    bg_color = "#f8fafc" if is_light else "#0c100d"
    text_color = "#0f172a" if is_light else "#f8fafc"
    muted_color = "#64748b" if is_light else "#94a3b8"
    glow_color = "rgba(136, 187, 0, 0.28)" if is_light else "rgba(136, 187, 0, 0.18)"

    # Load Lottie JS library (offline or CDN fallback)
    lottie_js = ""
    if os.path.exists(js_path):
        try:
            with open(js_path, "r", encoding="utf-8") as f:
                lottie_js = f.read()
        except Exception as e:
            logger.warning("failed_reading_local_lottie_js", error=str(e))

    script_tag = f"<script>{lottie_js}</script>" if lottie_js else '<script src="https://cdnjs.cloudflare.com/ajax/libs/bodymovin/5.12.2/lottie.min.js"></script>'

    # Load Lottie JSON animation data
    lottie_data = None
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                lottie_data = json.load(f)
        except Exception as e:
            logger.warning("failed_reading_lottie_json", error=str(e))

    # Adapt colors to exact gradient sampled from user's image:
    # Deep Forest Green (#3c8300) -> Vibrant Lime Green (#88bb00) -> Bright Neon Yellow-Lime (#ddf700)
    if lottie_data:
        layer_colors = {
            'Dots 01': ([0.68, 0.84, 0.0, 1],  [0.867, 0.969, 0.0, 1]),   # R1: Light Lime -> Neon Yellow-Lime
            'Dots 02': ([0.533, 0.733, 0.0, 1],[0.867, 0.969, 0.0, 1]),   # R2: Vibrant Lime -> Neon Yellow-Lime
            'Dots 03': ([0.42, 0.66, 0.0, 1],  [0.80, 0.92, 0.0, 1]),     # R3: Mid Lime -> Bright Lime
            'Dots 04': ([0.32, 0.58, 0.01, 1], [0.68, 0.84, 0.0, 1]),     # R4: Forest Green -> Light Lime
            'Dots 05': ([0.235, 0.514, 0.016, 1], [0.533, 0.733, 0.0, 1])  # R5: Deep Forest Green -> Vibrant Lime
        }

        for layer in lottie_data.get('layers', []):
            nm = layer.get('nm')
            if nm in layer_colors:
                c1, c2 = layer_colors[nm]
                def set_layer_fills(obj, col1, col2):
                    if isinstance(obj, dict):
                        if obj.get('ty') == 'fl':
                            c = obj.get('c', {})
                            k = c.get('k')
                            if isinstance(k, list):
                                for item in k:
                                    if isinstance(item, dict) and 's' in item:
                                        s = item['s']
                                        if len(s) >= 3:
                                            if s[0] > 0.8:
                                                item['s'] = col1
                                            else:
                                                item['s'] = col2
                            elif isinstance(k, list) and len(k) >= 3:
                                if k[0] > 0.8:
                                    obj['c']['k'] = col1
                                else:
                                    obj['c']['k'] = col2
                        for v in obj.values():
                            set_layer_fills(v, col1, col2)
                    elif isinstance(obj, list):
                        for item in obj:
                            set_layer_fills(item, col1, col2)

                set_layer_fills(layer.get('shapes', []), c1, c2)

        anim_json_str = json.dumps(lottie_data)
    else:
        anim_json_str = "{}"

    enable_secrets_js = json.dumps(enable_secrets)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>J.A.R.V.I.S. Loading</title>
    {script_tag}
    <style>
        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
            user-select: none;
        }}
        body {{
            background-color: {bg_color};
            color: {text_color};
            font-family: 'Manrope', 'Segoe UI', system-ui, -apple-system, sans-serif;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            height: 100vh;
            overflow: hidden;
        }}
        .bg-glow {{
            position: absolute;
            width: 480px;
            height: 480px;
            background: radial-gradient(circle, {glow_color} 0%, rgba(0, 0, 0, 0) 70%);
            border-radius: 50%;
            pointer-events: none;
            animation: pulse-glow 3.5s ease-in-out infinite alternate;
        }}
        @keyframes pulse-glow {{
            0% {{ transform: scale(0.92); opacity: 0.6; }}
            100% {{ transform: scale(1.10); opacity: 1.0; }}
        }}
        .container {{
            position: relative;
            z-index: 10;
            display: flex;
            flex-direction: column;
            align-items: center;
            text-align: center;
            transition: all 0.4s ease;
        }}
        .container.secret-bottom {{
            position: fixed;
            bottom: 30px;
            left: 50%;
            transform: translateX(-50%);
            z-index: 100;
            width: 100%;
            max-width: 600px;
            margin-bottom: 0;
        }}
        .container.secret-bottom h1 {{
            color: #ffffff;
            font-size: 26px;
            text-shadow: 0 0 12px rgba(255, 255, 255, 0.6);
            margin-bottom: 4px;
        }}
        .container.secret-bottom .subtitle {{
            color: #88bb00;
            font-size: 11px;
            text-shadow: 0 0 10px rgba(136, 187, 0, 0.7);
            margin-bottom: 16px;
        }}
        .container.secret-bottom .status-text {{
            color: #f8fafc;
            font-size: 12px;
            text-shadow: 0 0 8px rgba(255, 255, 255, 0.5);
        }}
        #lottie-box {{
            width: 270px;
            height: 270px;
            margin-bottom: 24px;
        }}
        h1 {{
            font-size: 28px;
            font-weight: 700;
            letter-spacing: 5px;
            color: {text_color};
            margin-bottom: 6px;
        }}
        .subtitle {{
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 3.5px;
            color: #88bb00;
            text-transform: uppercase;
            margin-bottom: 28px;
            opacity: 0.95;
        }}
        .progress-bar-wrap {{
            width: 240px;
            height: 3px;
            background: rgba(128, 128, 128, 0.2);
            border-radius: 3px;
            overflow: hidden;
            position: relative;
            margin-bottom: 16px;
        }}
        .progress-bar-fill {{
            position: absolute;
            top: 0;
            left: 0;
            height: 100%;
            width: 100%;
            background: linear-gradient(90deg, transparent, #88bb00, #ddf700, transparent);
            animation: shimmer 1.8s infinite;
        }}
        @keyframes shimmer {{
            0% {{ transform: translateX(-100%); }}
            100% {{ transform: translateX(100%); }}
        }}
        .status-text {{
            font-size: 12px;
            color: {muted_color};
            letter-spacing: 2px;
            font-family: monospace;
            height: 20px;
        }}
    </style>
</head>
<body>
    <div class="bg-glow"></div>
    <div class="container">
        <div id="lottie-box"></div>
        <h1>J.A.R.V.I.S.</h1>
        <div class="subtitle">Just A Rather Very Intelligent System</div>
        <div class="progress-bar-wrap">
            <div class="progress-bar-fill"></div>
        </div>
        <div id="status" class="status-text">INITIALIZING CORE SERVICES...</div>
    </div>
    <canvas id="heartCanvas" style="display:none; position:fixed; top:0; left:0; width:100vw; height:100vh; z-index:1; background:black;"></canvas>

    <script>
        const animData = {anim_json_str};
        lottie.loadAnimation({{
            container: document.getElementById('lottie-box'),
            renderer: 'svg',
            loop: true,
            autoplay: true,
            animationData: animData
        }});

        const healthUrl = "{target_url}api/v1/system/health";
        const statusEl = document.getElementById('status');
        const messages = [
            "INITIALIZING CORE SERVICES...",
            "CONNECTING NEURAL NETWORKS...",
            "STARTING REASONING ENGINE...",
            "SYNCHRONIZING MEMORY CORE...",
            "SYSTEM READY — LAUNCHING..."
        ];
        let msgIdx = 0;
        setInterval(() => {{
            msgIdx = (msgIdx + 1) % messages.length;
            statusEl.innerText = messages[msgIdx];
        }}, 900);

        async function pollServer() {{
            try {{
                const res = await fetch(healthUrl);
                if (res.ok) {{
                    statusEl.innerText = "SYSTEM ONLINE — OPENING DASHBOARD...";
                    setTimeout(() => {{
                        window.location.href = "{target_url}";
                    }}, 400);
                    return;
                }}
            }} catch (e) {{
            }}
            setTimeout(pollServer, 400);
        }}
        setTimeout(pollServer, 500);

        // Secret Mode Loading Screen Key 'A' Toggle (loading_screen_test Heart Canvas)
        const enableSecrets = {enable_secrets_js};
        let secretHeartActive = false;
        let cancelHeartAnim = null;

        function startHeartAnimation(canvas) {{
            const ctx = canvas.getContext("2d");
            canvas.width = window.innerWidth;
            canvas.height = window.innerHeight;
            ctx.fillStyle = "black";
            ctx.fillRect(0, 0, canvas.width, canvas.height);

            let scale = 11;
            let i = 0;
            let animId;
            let frameCount = 0;

            function step() {{
                frameCount++;
                // Slow down animation: draw 1 point every 2 frames for smooth, deliberate drawing
                if (frameCount % 2 === 0) {{
                    if (scale > 16) {{
                        scale = 11;
                        i = 0;
                        ctx.fillStyle = "black";
                        ctx.fillRect(0, 0, canvas.width, canvas.height);
                    }}
                    const angle = (i * Math.PI * 2) / 120;
                    const x = 16 * Math.pow(Math.sin(angle), 3) * scale;
                    const y = (13 * Math.cos(angle) - 5 * Math.cos(2 * angle) - 2 * Math.cos(3 * angle) - Math.cos(4 * angle)) * scale;
                    const cx = canvas.width / 2;
                    const cy = canvas.height / 2 - 80;

                    ctx.font = "bold 10px Arial";
                    ctx.textAlign = "center";
                    ctx.textBaseline = "middle";
                    ctx.fillStyle = "#ffb6c1";
                    ctx.fillText("I love you", cx + x, cy - y);

                    i++;
                    if (i >= 120) {{
                        i = 0;
                        scale++;
                    }}
                }}
                animId = requestAnimationFrame(step);
            }}
            animId = requestAnimationFrame(step);
            return () => cancelAnimationFrame(animId);
        }}

        window.addEventListener('keydown', (e) => {{
            if (enableSecrets && e.key.toLowerCase() === 'a') {{
                secretHeartActive = !secretHeartActive;
                const lottieBox = document.getElementById('lottie-box');
                const container = document.querySelector('.container');
                const bgGlow = document.querySelector('.bg-glow');
                const canvas = document.getElementById('heartCanvas');
                if (secretHeartActive) {{
                    if (lottieBox) lottieBox.style.display = 'none';
                    if (bgGlow) bgGlow.style.display = 'none';
                    if (container) container.classList.add('secret-bottom');
                    canvas.style.display = 'block';
                    cancelHeartAnim = startHeartAnimation(canvas);
                }} else {{
                    if (cancelHeartAnim) cancelHeartAnim();
                    canvas.style.display = 'none';
                    if (container) container.classList.remove('secret-bottom');
                    if (bgGlow) bgGlow.style.display = 'block';
                    if (lottieBox) lottieBox.style.display = 'block';
                }}
            }}
        }});
    </script>
</body>
</html>"""


def _set_native_window_icon(title: str) -> None:
    """Set process AppUserModelID, native Win32 titlebar, taskbar, and window class icons to jarvis_logo.ico."""
    if sys.platform != "win32":
        return

    # 1. Set explicit AppUserModelID so Windows taskbar doesn't group under python.exe
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JARVIS.Desktop.Assistant.1.0")
    except Exception:
        pass

    icon_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "jarvis_logo.ico"))
    if not os.path.exists(icon_path):
        return

    try:
        import ctypes
        WM_SETICON = 0x0080
        ICON_SMALL = 0
        ICON_BIG = 1
        LR_LOADFROMFILE = 0x00000010
        IMAGE_ICON = 1
        GCLP_HICON = -14
        GCLP_HICONSM = -34

        user32 = ctypes.windll.user32

        # Load icon handle
        h_icon = user32.LoadImageW(0, icon_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE)
        if not h_icon:
            return

        # Find all top-level windows belonging to this process or matching title
        hwnds = []
        pid = os.getpid()

        def enum_proc(hwnd, lParam):
            proc_id = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(proc_id))
            if proc_id.value == pid or user32.IsWindowVisible(hwnd):
                # Verify window text matches JARVIS or belongs to process
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buff, length + 1)
                    if "JARVIS" in buff.value or "J.A.R.V.I.S." in buff.value or proc_id.value == pid:
                        hwnds.append(hwnd)
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_ssize_t, ctypes.c_ssize_t)
        user32.EnumWindows(WNDENUMPROC(enum_proc), 0)

        for hwnd in hwnds:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_icon)
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_icon)
            try:
                user32.SetClassLongPtrW(hwnd, GCLP_HICON, h_icon)
                user32.SetClassLongPtrW(hwnd, GCLP_HICONSM, h_icon)
            except Exception:
                pass
        
        logger.debug("native_window_icon_updated", path=icon_path, windows_count=len(hwnds))
    except Exception as e:
        logger.debug("set_native_window_icon_failed", error=str(e))


def _wait_and_load_main_url(win: webview.Window, target_url: str, title: str = "J.A.R.V.I.S. — Voice & Chat Assistant") -> None:
    """Background thread to poll server health until reachable and load target URL."""
    import urllib.request
    health_url = f"{target_url.rstrip('/')}/api/v1/system/health"
    _set_native_window_icon(title)
    while not _is_quitting:
        try:
            req = urllib.request.Request(health_url, headers={"User-Agent": "JARVIS-Desktop"})
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if resp.status == 200:
                    time.sleep(0.4)
                    try:
                        win.load_url(target_url)
                        _set_native_window_icon(title)
                    except Exception as e:
                        logger.debug("win_load_url_exception", error=str(e))
                    break
        except Exception:
            pass
        time.sleep(0.4)


def _wait_for_server(url: str, timeout: float = 45.0) -> bool:
    """Poll server URL until backend initialization is complete and HTTP 200 OK is returned."""
    import urllib.request
    start_time = time.time()
    logger.info("waiting_for_server_readiness", url=url)
    while time.time() - start_time < timeout:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "JARVIS-Desktop-Check"})
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if resp.status == 200:
                    logger.info("server_ready_for_gui", url=url)
                    time.sleep(0.2)
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    logger.warning("server_wait_timeout", url=url)
    return False


def start_desktop_gui(url: str, title: str = "J.A.R.V.I.S. — Voice & Chat Assistant") -> None:
    """
    Start native pywebview desktop window with loading splash screen and setup system tray.

    Args:
        url: The web app URL to load (e.g. http://127.0.0.1:8000/)
        title: Window title text
    """
    global _window

    # 1. Setup system tray icon
    setup_system_tray()

    # Read user theme preference
    from jarvis.config.preferences import get_user_preferences
    prefs = get_user_preferences()
    is_light = prefs.get("theme") == "light"
    enable_secrets = prefs.get("enable_secrets", False)
    bg_color = "#f8fafc" if is_light else "#0c100d"

    # 2. Render splash screen HTML with theme styling
    loading_html = get_loading_screen_html(target_url=url, is_light=is_light, enable_secrets=enable_secrets)

    # 3. Create webview window with splash screen
    _window = webview.create_window(
        title=title,
        html=loading_html,
        width=1280,
        height=820,
        min_size=(800, 600),
        resizable=True,
        shadow=True,
        background_color=bg_color,
    )

    # Attach event handlers
    _window.events.closing += _on_window_closing

    # 4. Launch background monitor thread to navigate window to url when server is ready
    monitor_thread = threading.Thread(
        target=_wait_and_load_main_url,
        args=(_window, url, title),
        daemon=True,
    )
    monitor_thread.start()

    logger.info("starting_native_pywebview_window", url=url)
    webview.start(debug=False)

