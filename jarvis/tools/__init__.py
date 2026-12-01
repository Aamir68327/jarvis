"""
JARVIS — Tool Ecosystem Package.

Imports all tool modules to trigger their registration decorators.
"""

from __future__ import annotations

from jarvis.tools import file_ops
from jarvis.tools import search
from jarvis.tools import shell
from jarvis.tools import notes_ops
from jarvis.tools import project_ops
from jarvis.tools import calendar_ops
from jarvis.tools import app_control
from jarvis.tools import file_search
from jarvis.tools import smart_home
from jarvis.tools import system_ops
from jarvis.tools import email_ops
from jarvis.tools import reminder_ops
from jarvis.tools import maps
from jarvis.tools import vision_ops

__all__ = [
    "file_ops",
    "search",
    "shell",
    "notes_ops",
    "project_ops",
    "calendar_ops",
    "app_control",
    "file_search",
    "smart_home",
    "system_ops",
    "email_ops",
    "reminder_ops",
    "maps",
    "vision_ops",
]
