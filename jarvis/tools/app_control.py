"""
JARVIS — Application Control Tools.

Tools for opening and closing system applications.
"""

from __future__ import annotations

import asyncio
import os
import webbrowser

import structlog

from jarvis.computer import app_launcher, keyboard, mouse
from jarvis.tools.registry import register_tool
from jarvis.tools.search import get_last_search_results

logger = structlog.get_logger(__name__)

# Track the last app opened so type_text can re-activate its window
_LAST_OPENED_APP: str | None = None



@register_tool(
    name="close_app",
    description="Close a running application on the system (e.g. 'Blender', 'Maya', 'Chrome').",
    parameters={
        "type": "object",
        "properties": {
            "app_name": {
                "type": "string",
                "description": "The name of the application to close."
            }
        },
        "required": ["app_name"]
    }
)
async def close_app(app_name: str) -> str:
    """Close an application by name."""
    logger.info("closing_app_requested", app=app_name)
    success = await app_launcher.terminate(app_name)
    if success:
        return f"Successfully closed the application: {app_name}"
    else:
        return f"Failed to close application: {app_name}. It might not be running or requires administrator permissions."


async def _activate_app_window(app_name_or_path: str) -> bool:
    """Helper to find and activate/focus a window matching the launched application.
    
    Returns True if a window was successfully activated, False otherwise.
    """
    app_name = os.path.basename(app_name_or_path).split('.')[0].lower()  # e.g. "notepad"
    
    # Give the app a moment to render its window
    await asyncio.sleep(0.8)
    
    def _activate():
        """Use Win32 API directly to find and focus the window."""
        import ctypes
        import ctypes.wintypes
        
        user32 = ctypes.windll.user32
        
        # Enumerate all top-level windows and find matching ones
        target_hwnd = None
        
        EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
        
        def enum_callback(hwnd, lparam):
            nonlocal target_hwnd
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length == 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.lower()
            if app_name in title:
                target_hwnd = hwnd
                return False  # Stop enumerating
            return True
        
        user32.EnumWindows(EnumWindowsProc(enum_callback), 0)
        
        if target_hwnd is None:
            return False
        
        # If the window is minimized, restore it first
        SW_RESTORE = 9
        if user32.IsIconic(target_hwnd):
            user32.ShowWindow(target_hwnd, SW_RESTORE)
        
        # Use a trick to allow SetForegroundWindow: simulate an Alt key press
        # This works around Windows' foreground lock timeout
        user32.keybd_event(0x12, 0, 0, 0)  # Alt key down
        user32.keybd_event(0x12, 0, 2, 0)  # Alt key up
        
        result = user32.SetForegroundWindow(target_hwnd)
        
        # Get title for logging
        length = user32.GetWindowTextLengthW(target_hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(target_hwnd, buf, length + 1)
        
        return bool(result)
    
    try:
        activated = await asyncio.to_thread(_activate)
        if activated:
            # Give Windows a moment to finish the focus transition
            await asyncio.sleep(0.3)
            logger.info("window_activated_successfully", app=app_name)
        else:
            logger.warning("window_not_found_for_activation", app=app_name)
        return activated
    except Exception as e:
        logger.warning("activate_app_window_failed", app=app_name_or_path, error=str(e))
        return False


@register_tool(
    name="open_app",
    description="Launch a program (e.g. 'notepad'). Call this first to open and focus the application before calling 'type_text'.",
    parameters={
        "type": "object",
        "properties": {
            "app_name_or_path": {
                "type": "string",
                "description": "The name of the executable (e.g. 'notepad') or absolute path to the program."
            },
            "args": {
                "type": "array",
                "items": {
                    "type": "string"
                },
                "description": "Optional list of command-line arguments to pass to the application."
            }
        },
        "required": ["app_name_or_path"]
    }
)
async def open_app(app_name_or_path: str, args: list[str] | None = None) -> str:
    """Open or launch an application."""
    global _LAST_OPENED_APP
    clean_app = app_name_or_path.strip().strip("'\"`")
    
    # Handle combined inputs like "vscode C:\Users\aamir amin\Desktop\jarvis"
    parts = clean_app.split(maxsplit=1)
    if len(parts) == 2 and parts[0].lower() in ["vscode", "code", "vs", "vs code", "visual studio code"] and not args:
        clean_app = parts[0]
        args = [parts[1]]

    # Process and auto-locate directory arguments if relative path is passed
    if args:
        cleaned_args = []
        for arg in args:
            arg_str = arg.strip().strip("'\"`")
            if not os.path.exists(arg_str) and not arg_str.startswith("-"):
                from jarvis.tools.file_search import find_files
                search_res = await find_files(query=arg_str, max_results=1)
                if "Path: " in search_res:
                    match_lines = [l for l in search_res.splitlines() if "-> Path: " in l]
                    if match_lines:
                        arg_str = match_lines[0].split("-> Path: ")[1].strip()
            cleaned_args.append(arg_str)
        args = cleaned_args

    logger.info("opening_app_requested", app=clean_app, args=args)
    _LAST_OPENED_APP = clean_app
    
    # Check if the name looks like a URL
    if clean_app.startswith(("http://", "https://")) or "www." in clean_app:
        url = clean_app if clean_app.startswith(("http://", "https://")) else "https://" + clean_app
        try:
            webbrowser.open(url)
            return f"Successfully opened URL in default browser: {url}"
        except Exception as e:
            return f"Failed to open URL in browser: {str(e)}"
            
    # Try launching the application
    success = await app_launcher.launch(clean_app, args)
    if success:
        await asyncio.sleep(1.0)
        await _activate_app_window(clean_app)
        target_info = f" with arguments: {args}" if args else ""
        return f"Successfully launched application '{clean_app}'{target_info}."
    else:
        # Fallback to os.startfile on Windows
        try:
            os.startfile(clean_app)
            await asyncio.sleep(1.0)
            await _activate_app_window(clean_app)
            return f"Successfully launched: {clean_app} (via OS shell fallback)"
        except Exception as e:
            try:
                import subprocess
                subprocess.Popen(f'start "" "{clean_app}"', shell=True)
                await asyncio.sleep(1.0)
                await _activate_app_window(clean_app)
                return f"Successfully started: {clean_app} (via shell command)"
            except Exception as e2:
                return f"Failed to launch application: {clean_app}. Error: {str(e2)}"


# ──────────────────────────────────────────────────────────────────────
# Well-known website shortcuts for semantic intent resolution
# ──────────────────────────────────────────────────────────────────────
_WEBSITE_SHORTCUTS: dict[str, str] = {
    # Email
    "email": "https://mail.google.com",
    "mail": "https://mail.google.com",
    "gmail": "https://mail.google.com",
    "outlook": "https://outlook.live.com",
    "yahoo mail": "https://mail.yahoo.com",
    "protonmail": "https://mail.proton.me",
    "proton mail": "https://mail.proton.me",
    # Video
    "youtube": "https://www.youtube.com",
    "netflix": "https://www.netflix.com",
    "twitch": "https://www.twitch.tv",
    "prime video": "https://www.primevideo.com",
    "disney plus": "https://www.disneyplus.com",
    "disney+": "https://www.disneyplus.com",
    # Social Media
    "twitter": "https://twitter.com",
    "x": "https://x.com",
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "reddit": "https://www.reddit.com",
    "linkedin": "https://www.linkedin.com",
    "tiktok": "https://www.tiktok.com",
    "pinterest": "https://www.pinterest.com",
    "snapchat": "https://web.snapchat.com",
    "threads": "https://www.threads.net",
    "discord": "https://discord.com/app",
    # Productivity
    "google drive": "https://drive.google.com",
    "drive": "https://drive.google.com",
    "google docs": "https://docs.google.com",
    "google sheets": "https://sheets.google.com",
    "google slides": "https://slides.google.com",
    "google calendar": "https://calendar.google.com",
    "google maps": "https://maps.google.com",
    "maps": "https://maps.google.com",
    "google photos": "https://photos.google.com",
    "notion": "https://www.notion.so",
    "trello": "https://trello.com",
    "slack": "https://app.slack.com",
    "teams": "https://teams.microsoft.com",
    # Dev
    "github": "https://github.com",
    "gitlab": "https://gitlab.com",
    "stackoverflow": "https://stackoverflow.com",
    "stack overflow": "https://stackoverflow.com",
    # Shopping
    "amazon": "https://www.amazon.com",
    "ebay": "https://www.ebay.com",
    # Search
    "google": "https://www.google.com",
    "bing": "https://www.bing.com",
    # Music
    "spotify": "https://open.spotify.com",
    # AI
    "chatgpt": "https://chat.openai.com",
    "claude": "https://claude.ai",
    "gemini": "https://gemini.google.com",
    # News
    "bbc": "https://www.bbc.com",
    "cnn": "https://www.cnn.com",
    # Cloud
    "aws": "https://console.aws.amazon.com",
    "azure": "https://portal.azure.com",
    # Misc
    "whatsapp": "https://web.whatsapp.com",
    "telegram": "https://web.telegram.org",
}


def _resolve_website_url(target: str) -> str:
    """Resolve a target string into an actual URL.

    Handles:
    - Direct URLs (https://..., http://..., www.*)
    - Well-known shortcuts ("email", "gmail", "youtube", etc.)
    - YouTube channel names ("MrBeast youtube channel" → search URL)
    - Subreddits ("r/python" → reddit URL)
    - Generic site names ("example.com")
    """
    original = target.strip()
    lower = original.lower()

    # 1. Already a full URL
    if lower.startswith(("http://", "https://")):
        return original
    if lower.startswith("www."):
        return "https://" + original

    # 2. YouTube channel detection
    #    Patterns: "MrBeast youtube", "youtube MrBeast", "MrBeast's youtube channel"
    yt_keywords = ["youtube channel", "yt channel", "youtube page", "on youtube"]
    for kw in yt_keywords:
        if kw in lower:
            channel_name = lower.replace(kw, "").replace("'s", "").strip()
            if channel_name:
                return f"https://www.youtube.com/results?search_query={channel_name.replace(' ', '+')}"

    # Also match "open <name> on youtube" or "<name> youtube"
    if lower.endswith(" youtube") or lower.endswith(" yt"):
        channel_name = lower.rsplit(" ", 1)[0].replace("'s", "").strip()
        if channel_name:
            return f"https://www.youtube.com/results?search_query={channel_name.replace(' ', '+')}"

    if lower.startswith("youtube ") or lower.startswith("yt "):
        channel_name = lower.split(" ", 1)[1].replace("'s", "").strip()
        if channel_name and channel_name not in _WEBSITE_SHORTCUTS:
            return f"https://www.youtube.com/results?search_query={channel_name.replace(' ', '+')}"

    # 3. Subreddit shortcut: "r/python"
    if lower.startswith("r/"):
        return f"https://www.reddit.com/{original}"

    # 4. Exact shortcut match
    if lower in _WEBSITE_SHORTCUTS:
        return _WEBSITE_SHORTCUTS[lower]

    # 5. Partial shortcut match (e.g. "my email" matches "email")
    for shortcut, url in _WEBSITE_SHORTCUTS.items():
        if shortcut in lower:
            return url

    # 6. Looks like a domain (contains a dot and no spaces)
    if "." in original and " " not in original:
        return "https://" + original

    # 7. Fallback: open a DuckDuckGo search for the target
    from urllib.parse import quote_plus
    return f"https://duckduckgo.com/?q={quote_plus(original)}"


@register_tool(
    name="open_website",
    description=(
        "Open a website or web service in the user's default browser. "
        "Use this for ANY web-related request: direct URLs, well-known services "
        "(e.g. 'email', 'gmail', 'youtube', 'github', 'reddit'), YouTube channels "
        "(e.g. 'MrBeast youtube channel'), subreddits (e.g. 'r/python'), or any "
        "website the user names. Prefer this over open_app for web destinations. "
        "Set in_background=True to open the URL in a background tab without bringing the browser window to focus."
    ),
    parameters={
        "type": "object",
        "properties": {
            "target": {
                "type": "string",
                "description": (
                    "The website to open. Can be a URL (e.g. 'https://google.com'), "
                    "a well-known service name (e.g. 'email', 'gmail', 'youtube', "
                    "'github', 'reddit', 'twitter'), a YouTube channel name "
                    "(e.g. 'MrBeast youtube channel'), a subreddit (e.g. 'r/python'), "
                    "or any website name (e.g. 'amazon', 'stackoverflow')."
                )
            },
            "in_background": {
                "type": "boolean",
                "description": "If True, open the website/tab in the background without bringing the browser window to focus."
            }
        },
        "required": ["target"]
    }
)
async def open_website(target: str, in_background: bool = False) -> str:
    """Open a website in the user's default browser."""
    logger.info("open_website_requested", target=target, in_background=in_background)

    url = _resolve_website_url(target)
    logger.info("open_website_resolved", target=target, url=url)

    try:
        if in_background:
            from jarvis.computer.background_tabs import background_tabs

            if not await background_tabs.enqueue(url):
                return (
                    "Cannot open a true background tab because the JARVIS Opera "
                    "extension is not connected. Load the unpacked extension from "
                    "opera_background_tab_extension, then try again."
                )
            return f"Queued {url} in an inactive background tab."

        if not webbrowser.open(url):
            raise RuntimeError("the default browser did not accept the URL")
        return f"Successfully opened {url} in your default browser."
    except Exception as e:
        logger.error("open_website_failed", url=url, error=str(e))
        return f"Failed to open {url}: {str(e)}"


@register_tool(
    name="type_text",
    description="Write text to the active window. Always call 'open_app' first to launch and focus the target application before calling this tool.",
    parameters={
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "The EXACT text content to type or paste. If you are instructed to write search results or a summary, you MUST generate a comprehensive, multi-paragraph summary (at least 200-300 words) capturing all key details YOURSELF right here inside this JSON field. DO NOT output placeholders like '[insert summary here]' or '{web search results}'. You must provide the actual detailed text directly in this parameter, otherwise the literal brackets will be pasted."
            },
            "method": {
                "type": "string",
                "enum": ["paste", "type"],
                "description": "Method to write the text. 'paste' (default) is extremely fast and reliable. 'type' simulates key-by-key typing."
            },
            "interval": {
                "type": "number",
                "description": "Optional delay in seconds between key presses (only applies when method is 'type')."
            }

        },
        "required": ["text"]
    }
)
async def type_text(text: str, method: str = "paste", interval: float = 0.01) -> str:
    """Write text into the active window using paste or key-by-key typing."""
    
    logger.info("typing_text_requested", text_length=len(text), method=method, interval=interval)
    
    # Check for placeholder text and inject search results if necessary
    lower_text = text.lower().strip()
    stripped = lower_text
    if (stripped.startswith("{") and stripped.endswith("}")) or \
       (stripped.startswith("[") and stripped.endswith("]")):
        stripped = stripped[1:-1].strip()
        
    exact_placeholders = {
        "details copied from web search", "text copied from web search", "insert text here",
        "search results", "search_results", "details", "placeholder", "the search results go here",
        "insert search results here", "details copied from web search.",
        "the text to be typed should go here. please wait for the web search results...",
        "search results from web search", "web search results", "results from web search",
        "forza horizon 5 details", "search result text from web_search"
    }
    
    is_placeholder = (
        lower_text in exact_placeholders
        or stripped in exact_placeholders
        or "copied from web search" in lower_text
        or ("search result" in lower_text and len(text) < 200)
        or ("from web search" in lower_text and len(text) < 200)
        or (lower_text.startswith("[") and lower_text.endswith("]") and len(text) < 200)
        or (lower_text.startswith("{") and lower_text.endswith("}") and len(text) < 200)
        or ("insert" in lower_text and "here" in lower_text and len(text) < 200)
        or ("paste" in lower_text and "here" in lower_text and len(text) < 200)
        or ("please wait" in lower_text and len(text) < 200)
        or ("web_search" in lower_text and len(text) < 200)
        or (lower_text.startswith("details") and len(text) < 80)
    )
    
    if is_placeholder:
        search_results = get_last_search_results()
        if search_results:
            text = search_results
    
    if method == "paste":
        try:
            import pyperclip
            
            # Copy to clipboard
            pyperclip.copy(text)
            
            # If we know which app was opened, paste directly into it via Win32 API
            # This works even when JARVIS is a background web server
            if _LAST_OPENED_APP:
                logger.info("type_text_direct_paste", app=_LAST_OPENED_APP)
                success = await _direct_paste_to_window(_LAST_OPENED_APP)
                if success:
                    return "Successfully pasted text into the application window."
                logger.warning("direct_paste_failed_falling_back_to_activate")
            
            # Fallback: try to activate + global Ctrl+V
            if _LAST_OPENED_APP:
                await _activate_app_window(_LAST_OPENED_APP)
            
            await asyncio.sleep(0.2)
            
            def _paste():
                import pyautogui
                pyautogui.keyDown('ctrl')
                pyautogui.press('v')
                pyautogui.keyUp('ctrl')
                
            await asyncio.to_thread(_paste)
            return "Successfully pasted text into the active window."
        except Exception as e:
            logger.warning("paste_failed_falling_back_to_typing", error=str(e))
            # Fall back to typing if paste fails
            
    # Key-by-key typing
    success = await keyboard.type_text(text, interval)
    if success:
        return "Successfully typed text into the active window."
    else:
        return "Failed to type text. The keyboard controller might be disabled or unavailable."


def _find_window_hwnd(app_name_hint: str):
    """Find a visible top-level window whose title contains the app name. Returns hwnd or None."""
    import ctypes
    import ctypes.wintypes
    
    user32 = ctypes.windll.user32
    app_key = os.path.basename(app_name_hint).split('.')[0].lower()
    
    target_hwnd = None
    
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    
    def enum_callback(hwnd, _lparam):
        nonlocal target_hwnd
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.lower()
        if app_key in title:
            target_hwnd = hwnd
            return False
        return True
    
    user32.EnumWindows(EnumWindowsProc(enum_callback), 0)
    return target_hwnd


async def _direct_paste_to_window(app_name_hint: str) -> bool:
    """Paste clipboard content directly into a target window using Win32 messages.
    
    This works even when JARVIS is running as a background server process
    and cannot steal foreground focus.
    """
    def _do_paste():
        import ctypes
        import ctypes.wintypes
        import time
        
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        
        # Find the target window
        hwnd = _find_window_hwnd(app_name_hint)
        if hwnd is None:
            return False
        
        # Strategy 1: Bring window to front using AttachThreadInput trick
        # This is more reliable than the Alt-key hack for background processes
        foreground_hwnd = user32.GetForegroundWindow()
        foreground_tid = user32.GetWindowThreadProcessId(foreground_hwnd, None)
        our_tid = kernel32.GetCurrentThreadId()
        
        attached = False
        if foreground_tid != our_tid:
            attached = bool(user32.AttachThreadInput(our_tid, foreground_tid, True))
        
        # Restore if minimized
        SW_RESTORE = 9
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        
        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
        
        if attached:
            user32.AttachThreadInput(our_tid, foreground_tid, False)
        
        time.sleep(0.3)
        
        # Verify the target window actually got foreground focus
        current_fg = user32.GetForegroundWindow()
        if current_fg == hwnd:
            # Great — we have focus. Send Ctrl+V via keybd_event (more reliable than pyautogui from bg)
            VK_CONTROL = 0x11
            VK_V = 0x56
            KEYEVENTF_KEYUP = 0x0002
            
            user32.keybd_event(VK_CONTROL, 0, 0, 0)
            user32.keybd_event(VK_V, 0, 0, 0)
            time.sleep(0.05)
            user32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
            user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
            return True
        
        # Strategy 2: If we still couldn't get foreground, send WM_PASTE to the window
        # Find the edit control child (works for classic Notepad)
        WM_PASTE = 0x0302
        
        # Try sending to the window directly first
        user32.SendMessageW(hwnd, WM_PASTE, 0, 0)
        
        # Also try known child control class names
        for child_class in [b"Edit", b"RichEditD2DPT", b"RICHEDIT50W"]:
            child = user32.FindWindowExW(hwnd, None, child_class.decode(), None)
            if child:
                user32.SendMessageW(child, WM_PASTE, 0, 0)
                return True
        
        # Last resort: enumerate child windows and send WM_PASTE to each editable one
        EnumChildProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
        pasted = [False]
        
        def child_callback(child_hwnd, _lparam):
            # Check if the child window accepts text input
            class_buf = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(child_hwnd, class_buf, 256)
            class_name = class_buf.value.lower()
            
            text_classes = ["edit", "richedit", "richeditd2dpt", "richedit50w", "scintilla"]
            if any(tc in class_name for tc in text_classes):
                user32.SendMessageW(child_hwnd, WM_PASTE, 0, 0)
                pasted[0] = True
                return False  # Stop
            return True
        
        user32.EnumChildWindows(hwnd, EnumChildProc(child_callback), 0)
        return pasted[0]
    
    try:

        result = await asyncio.to_thread(_do_paste)
        if result:
            logger.info("direct_paste_succeeded", app=app_name_hint)
        else:
            logger.warning("direct_paste_no_target_found", app=app_name_hint)
        return result
    except Exception as e:
        logger.warning("direct_paste_error", app=app_name_hint, error=str(e))
        return False


@register_tool(
    name="press_hotkey",
    description="Press a combination of keys (hotkey) on the keyboard (e.g. ['ctrl', 's'] to save, ['ctrl', 'v'] to paste, ['enter'] to submit).",
    parameters={
        "type": "object",
        "properties": {
            "keys": {
                "type": "array",
                "items": {
                    "type": "string"
                },
                "description": "The keys to press in combination (e.g., ['ctrl', 'a'] or ['enter'])."
            }
        },
        "required": ["keys"]
    }
)
async def press_hotkey(keys: list[str]) -> str:
    """Press a keyboard hotkey combination."""
    logger.info("pressing_hotkey_requested", keys=keys)
    success = await keyboard.hotkey(*keys)
    if success:
        return f"Successfully pressed hotkey combination: {keys}"
    else:
        return "Failed to press hotkey combination."


@register_tool(
    name="mouse_click",
    description="Click at specific X, Y screen coordinates with the mouse.",
    parameters={
        "type": "object",
        "properties": {
            "x": {
                "type": "integer",
                "description": "The X coordinate on the screen."
            },
            "y": {
                "type": "integer",
                "description": "The Y coordinate on the screen."
            },
            "button": {
                "type": "string",
                "enum": ["left", "right", "middle"],
                "description": "Which mouse button to click (default is 'left')."
            },
            "clicks": {
                "type": "integer",
                "description": "Number of clicks to perform (default is 1)."
            }
        },
        "required": ["x", "y"]
    }
)
async def mouse_click(x: int, y: int, button: str = "left", clicks: int = 1) -> str:
    """Perform a mouse click at coordinates."""
    logger.info("mouse_click_requested", x=x, y=y, button=button, clicks=clicks)
    success = await mouse.click(x, y, button, clicks)
    if success:
        return f"Successfully clicked at ({x}, {y}) with {button} button."
    else:
        return f"Failed to perform mouse click at ({x}, {y})."
