"""
JARVIS — User Preferences Storage Manager.

Stores persistent user preferences (profile, identity, credentials,
voice, wake word, MCP connections) across sessions in ~/.jarvis/preferences.json.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jarvis.config.settings import get_settings

PREFS_DIR = Path.home() / ".jarvis"
PREFS_FILE = PREFS_DIR / "preferences.json"

DEFAULT_PREFERENCES: dict[str, Any] = {
    "theme": "dark",
    "user_name": "User",
    "user_avatar": "",
    "jarvis_address_as": "Sir",
    "enable_secrets": False,
    "email_address": "",
    "email_password": "",
    "voice_model": "en_US-ryan-high",
    "wake_word": "Jarvis",
    "mcp_servers": [
        {
            "id": "filesystem",
            "name": "Local Filesystem MCP",
            "command": "npx -y @modelcontextprotocol/server-filesystem",
            "args": "C:\\Users\\User\\Desktop",
            "status": "connected",
            "enabled": True,
        },
        {
            "id": "github",
            "name": "GitHub Tools MCP",
            "command": "npx -y @modelcontextprotocol/server-github",
            "args": "",
            "status": "connected",
            "enabled": True,
        },
    ],
}


def get_user_preferences() -> dict[str, Any]:
    """Retrieve user preferences dict merged with defaults."""
    prefs = dict(DEFAULT_PREFERENCES)

    if PREFS_FILE.exists():
        try:
            with open(PREFS_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    prefs.update(loaded)
        except Exception:
            pass

    # Fallback to system settings for email if empty in preferences
    try:
        settings = get_settings()
        if not prefs.get("email_address") and settings.email.username:
            prefs["email_address"] = settings.email.username
        if not prefs.get("email_password") and settings.email.password:
            prefs["email_password"] = settings.email.password
    except Exception:
        pass

    return prefs


def _update_env_file(updates: dict[str, str]) -> None:
    """Update or add key=value pairs in the project's .env file."""
    try:
        env_path = Path(__file__).resolve().parent.parent.parent / ".env"
        if not env_path.exists():
            return

        lines = env_path.read_text(encoding="utf-8").splitlines()
        new_lines = []
        updated_keys = set()

        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                key, _ = stripped.split("=", 1)
                key = key.strip()
                if key in updates:
                    new_lines.append(f"{key}={updates[key]}")
                    updated_keys.add(key)
                    continue
            new_lines.append(line)

        # Append any key that wasn't found in existing file
        for key, val in updates.items():
            if key not in updated_keys:
                new_lines.append(f"{key}={val}")

        env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    except Exception:
        pass


def save_user_preferences(prefs: dict[str, Any]) -> None:
    """Save/update user preferences dict and sync to .env file."""
    try:
        PREFS_DIR.mkdir(parents=True, exist_ok=True)
        current = get_user_preferences()
        current.update(prefs)
        with open(PREFS_FILE, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=2)

        # Sync email, voice model, and wake word updates directly into .env file
        env_updates = {}
        if "email_address" in prefs:
            env_updates["EMAIL_USERNAME"] = prefs["email_address"]
        if "email_password" in prefs:
            env_updates["EMAIL_PASSWORD"] = prefs["email_password"]
        if "voice_model" in prefs:
            env_updates["TTS_MODEL"] = prefs["voice_model"]
        if "wake_word" in prefs:
            env_updates["WAKE_WORD"] = prefs["wake_word"]

        if "email_address" in prefs or "email_password" in prefs:
            env_updates["EMAIL_ENABLED"] = "true"

        if env_updates:
            _update_env_file(env_updates)

        # Sync runtime settings for email & voice
        try:
            from jarvis.config.settings import get_settings
            get_settings.cache_clear()
            settings = get_settings()
            if "email_address" in prefs and prefs["email_address"]:
                settings.email.username = prefs["email_address"]
            if "email_password" in prefs and prefs["email_password"]:
                settings.email.password = prefs["email_password"]
            if "voice_model" in prefs and prefs["voice_model"]:
                settings.voice.tts_model = prefs["voice_model"]
        except Exception:
            pass
    except Exception:
        pass


def clear_all_user_data() -> None:
    """Reset user preferences to defaults and clear all data files."""
    try:
        PREFS_DIR.mkdir(parents=True, exist_ok=True)
        with open(PREFS_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_PREFERENCES, f, indent=2)
    except Exception:
        pass



