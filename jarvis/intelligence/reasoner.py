"""
JARVIS — Reasoning Engine.

Processes user messages through the intelligence pipeline:
message → memory recall → LLM reasoning → tool execution → response.
"""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import datetime
from typing import Any

import structlog

from jarvis.config.settings import get_settings
from jarvis.intelligence.code_switching import interpret_code_switched_message
from jarvis.intelligence.prompts import JARVIS_SYSTEM_PROMPT

logger = structlog.get_logger(__name__)

_TOOL_EXECUTION_TIMEOUT_SECONDS = 30.0

_BACKGROUND_TAB_SUFFIX = re.compile(
    r"\s+(?:in|on)(?:\s+(?:my|the))?(?:\s+browser)?"
    r"(?:\s+(?:in|on))?(?:\s+(?:my|the))?\s+background"
    r"(?:\s+tab)?\s*[.!?]*$",
    re.IGNORECASE,
)

_OPEN_IN_APP_PATTERN = re.compile(
    r"^(?:please\s+)?open\s+(?:the\s+)?(?:file\s+|project\s+|folder\s+|document\s+)?(.+?)\s+in\s+(vscode|code|vs\s*code|notepad|word|excel|powerpoint|vlc|paint|steam|spotify|discord)\s*[.!?]*$",
    re.IGNORECASE,
)
_OPEN_APP_WITH_PATTERN = re.compile(
    r"^(?:please\s+)?open\s+(vscode|code|vs\s*code|notepad|word|excel|powerpoint|vlc|paint|steam|spotify|discord)\s+(?:with|for)\s+(?:the\s+)?(?:file\s+|project\s+|folder\s+|document\s+)?(.+?)\s*[.!?]*$",
    re.IGNORECASE,
)


_ORDINAL_MAP = {
    "first": 1, "1st": 1, "one": 1, "top": 1,
    "second": 2, "2nd": 2, "two": 2,
    "third": 3, "3rd": 3, "three": 3,
    "fourth": 4, "4th": 4, "four": 4,
    "fifth": 5, "5th": 5, "five": 5,
}

_ORDINAL_PATTERN = re.compile(
    r"^(?:please\s+)?(?:open\s+)?(?:the\s+)?(first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|top)\s*(?:one|result|file|folder|path)?\s*[.!?]*$",
    re.IGNORECASE,
)

_OPEN_FILE_REF_PATTERN = re.compile(
    r"^(?:please\s+)?open\s+(?:that|this|the)\s+(file|folder|path|one)\s*[.!?]*$",
    re.IGNORECASE,
)

_OPEN_FILE_EXPLICIT_PATTERN = re.compile(
    r"^(?:please\s+)?open\s+(?:the\s+)?file\s+(.+?)\s*[.!?]*$",
    re.IGNORECASE,
)


def get_ordinal_reference(message: str) -> tuple[int, bool] | None:
    """Extract requested item ordinal (1-indexed) and whether file is preferred."""
    normalized = " ".join(message.strip().split()).lower()

    m1 = _ORDINAL_PATTERN.match(normalized)
    if m1:
        ord_word = m1.group(1).lower()
        idx = _ORDINAL_MAP.get(ord_word, 1)
        prefer_file = "file" in normalized
        return idx, prefer_file

    m2 = _OPEN_FILE_REF_PATTERN.match(normalized)
    if m2:
        kind = m2.group(1).lower()
        prefer_file = kind == "file"
        return 1, prefer_file

    return None


def get_open_file_explicit_target(message: str) -> str | None:
    """Extract file query from 'open file <target>' or 'open <target> file'."""
    normalized = " ".join(message.strip().split())
    m = _OPEN_FILE_EXPLICIT_PATTERN.match(normalized)
    if m:
        target = m.group(1).strip(" .!?\"'")
        if not re.search(r"\b(in|with|using)\s+(vscode|code|notepad|word|excel|powerpoint)\b", target, re.I):
            return target
    return None


def find_paths_in_history(messages: list[dict]) -> list[tuple[str, str]]:
    """Scan conversation history backwards to find recent tool output with file/folder paths."""
    paths = []
    for msg in reversed(messages):
        content = str(msg.get("content", ""))
        if "-> Path: " in content or "Located matching" in content:
            lines = content.splitlines()
            for line in lines:
                if "-> Path: " in line:
                    item_type = "DIR" if "[DIR]" in line else "FILE"
                    path_str = line.split("-> Path: ")[1].strip()
                    paths.append((item_type, path_str))
            if paths:
                break
    return paths


def get_background_tab_target(message: str) -> str | None:
    """Extract an explicit background-tab command without asking the LLM."""
    normalized = " ".join(message.strip().split())
    lower = normalized.lower()
    if "background" not in lower or "tab" not in lower:
        return None

    command = re.match(r"^(?:please\s+)?(?:open|launch|visit|go to)\s+(.+)$", normalized, re.I)
    if not command:
        return None

    target = _BACKGROUND_TAB_SUFFIX.sub("", command.group(1)).strip(" .!?")
    return target or None


def get_open_in_app_target(message: str) -> tuple[str, str] | None:
    """Extract app and target file/project for explicit open commands without asking the LLM."""
    normalized = " ".join(message.strip().split())

    m1 = _OPEN_IN_APP_PATTERN.match(normalized)
    if m1:
        target = m1.group(1).strip(" .!?\"'")
        app_raw = m1.group(2).strip().lower()
        app_name = "vscode" if app_raw in ["code", "vs code", "vs  code", "vscode"] else app_raw
        return app_name, target

    m2 = _OPEN_APP_WITH_PATTERN.match(normalized)
    if m2:
        app_raw = m2.group(1).strip().lower()
        target = m2.group(2).strip(" .!?\"'")
        app_name = "vscode" if app_raw in ["code", "vs code", "vs  code", "vscode"] else app_raw
        return app_name, target

    return None



def is_conversational_message(content: str) -> bool:
    """Detect simple conversational greetings, small talk, and basic courtesy lines."""
    text = content.strip().lower()
    clean = text.strip("!?.,:;")
    if not clean:
        return True

    exact_greetings = {
        "hi", "hello", "hey", "hola", "namaste", "sup", "yo", "good morning",
        "good afternoon", "good evening", "good night", "how are you", "how r u",
        "how's it going", "how is it going", "what's up", "whats up", "who are you",
        "what are you", "what can you do", "tell me a joke", "tell a joke", "thanks",
        "thank you", "thank u", "thx", "bye", "goodbye", "ok", "okay", "cool", "nice",
        "awesome", "great", "yes", "no", "sure", "who created you", "who made you"
    }
    if clean in exact_greetings:
        return True

    greeting_prefixes = (
        "hi ", "hello ", "hey ", "good morning ", "good afternoon ", "good evening ",
        "how are you", "what is your name", "who are you"
    )
    if clean.startswith(greeting_prefixes) and len(clean) < 35:
        return True

    return False


def filter_relevant_tools(query: str, all_tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Filter tools based on keywords in the query to reduce prompt evaluation time on local LLMs."""
    query_lower = query.lower()

    # Map keywords to tool names
    keyword_mapping = {
        # System
        "get_system_info": ["system", "spec", "hardware", "laptop", "cpu", "ram", "gpu", "memory", "disk", "storage", "performance", "temp", "temperature", "specs"],
        # Web Search
        "web_search": ["search", "google", "web", "find", "lookup", "info", "latest", "weather", "news", "who is", "what is", "how good", "review", "game", "rating", "forza", "horizon"],
        # File Ops
        "read_file": ["read", "file", "view", "cat"],
        "write_file": ["write", "file", "create", "save", "edit", "update"],
        "find_files": ["find", "file", "search", "locate"],
        "open_path": ["open path", "launch path", "folder", "directory"],
        "list_directory": ["list", "dir", "ls", "folder", "directory"],
        # Notes
        "create_note": ["note", "journal", "write note", "create note"],
        "list_notes": ["note", "journal", "list notes", "show notes"],
        "search_notes": ["note", "journal", "search notes", "find note"],
        # Projects
        "create_project": ["create project", "new project", "start project", "add project"],
        "add_project_milestone": ["milestone", "add milestone"],
        "update_project_progress": ["update progress", "set progress", "change progress", "update project progress"],
        "list_projects": ["project", "projects", "list projects", "my projects", "show projects", "all projects", "project status", "view projects"],
        "get_project_report": [
            "progress report", "project report", "report", "show progress report", "get progress report",
            "give me progress report", "status report", "show project report", "show me project report",
            "get project report", "summary of project", "project summary", "project details", "how is my project",
            "project progress", "progress"
        ],
        "clear_project": ["clear project", "delete project", "remove project", "drop project", "clear all projects", "delete all projects", "clear the project", "delete the project"],

        # Calendar
        "create_calendar_event": ["calendar", "meeting", "event", "schedule", "appointment", "google calendar", "gcal","assignment","task","deadline"],
        "get_today_schedule": ["calendar", "meeting", "schedule", "today", "tomorrow", "google calendar", "gcal", "what's on"],
        # App Control
        "close_app": ["close", "kill", "terminate", "exit"],
        "open_app": ["open", "launch", "run", "start", "app", "application", "browser", "notepad", "calculator", "calc", "steam", "spotify", "discord", "vlc", "paint", "word", "excel", "powerpoint", "vscode", "code"],
        "open_website": ["open", "website", "site", "browse", "go to", "visit", "url", "link", "web", "browser", "email", "mail", "gmail", "outlook", "youtube", "channel", "facebook", "instagram", "twitter", "reddit", "github", "google", "amazon", "netflix", "twitch", "linkedin", "tiktok", "whatsapp", "telegram", "chatgpt", "slack", "notion", "stackoverflow", "background", "tab"],
        "show_route_on_google_maps": ["route", "directions", "navigate", "navigation", "way to", "get to", "between", "google maps", "maps"],
        # Keyboard & Mouse Control
        "type_text": ["type", "write", "keyboard", "input", "enter text", "insert text", "notepad"],
        "press_hotkey": ["hotkey", "key", "press", "combination", "shortcut", "save", "paste", "ctrl", "alt", "shift"],
        "mouse_click": ["click", "mouse", "double click", "right click", "left click", "coordinate", "position"],
        # Reminders, Timers & Alarms
        "set_reminder": ["reminder", "remind", "alert", "schedule reminder"],
        "clear_reminders": ["clear reminders", "delete reminders", "clear all reminders", "remove reminders", "clear reminder", "delete reminder"],
        "set_timer": ["timer", "countdown", "set timer"],
        "set_alarm": ["alarm", "set alarm", "wake up", "wake me"],
        "pause_timer": ["pause timer", "pause the timer", "hold timer", "pause countdown"],
        "resume_timer": ["resume timer", "resume the timer", "unpause timer", "continue timer", "start timer again"],
        "repeat_timer": ["repeat timer", "repeat the timer", "restart timer", "reset timer", "replay timer"],
        "snooze_alarm": ["snooze", "snooze alarm", "add 5 minutes", "snooze 5 minutes"],
        "dismiss_timer": ["dismiss timer", "cancel timer", "stop timer", "clear timer", "turn off timer", "dismiss alarm", "stop alarm", "cancel alarm", "dismiss timers", "cancel reminders", "dismiss reminders", "dismiss", "cancel", "turn off alarm", "stop ringing"],
        "list_active_reminders": ["show reminders", "list reminders", "reminders", "timers", "active reminders", "show timers", "alarms", "show alarms", "list alarms", "active alarms"],
        # Shell
        "run_command": ["command", "run", "execute", "cmd", "shell", "powershell", "bash", "npm", "pip", "git"],
        # Smart Home
        "list_smart_home_devices": ["smart home", "device", "light", "switch", "home assistant", "google home"],
        "control_smart_home_device": ["smart home", "device", "light", "switch", "turn on", "turn off", "dim", "temperature"],
        "execute_google_home_command": ["google home", "assistant", "broadcast", "turn off", "turn on"],
        # Email
        "read_emails": ["email", "mail", "gmail", "outlook", "inbox", "read message", "unread"],
        "send_email": ["email", "mail", "gmail", "outlook", "send", "write to", "message to"],
        "search_emails": ["email", "mail", "gmail", "outlook", "search", "find", "query", "look up", "journey", "ticket", "train", "flight", "booking"],
        # Vision & Camera
        "capture_screen": ["screenshot", "take screenshot", "capture screen", "snap screen", "print screen", "save screen"],
        "describe_screen": ["describe screen", "what is on my screen", "what am i looking at", "explain screen", "describe what you see on screen", "look at my screen", "screen analysis", "see my screen"],
        "describe_camera": ["describe camera", "what does camera see", "what do you see in camera", "look at camera", "camera feed", "webcam see"],
        "read_screen_text": ["ocr", "read screen", "read text on screen", "extract text from screen", "get screen text", "screen text"],
        "capture_camera": ["take photo", "take picture", "webcam photo", "snap photo", "camera picture", "capture camera", "take a picture"]
    }

    # If the user is asking to retry, repeat, or try again, include all tools so any context tool can be used
    retry_keywords = ["try again", "retry", "again", "repeat", "redo", "once more", "one more time"]
    if any(rk in query_lower for rk in retry_keywords):
        return all_tools

    selected_tool_names = set()
    for tool_name, keywords in keyword_mapping.items():
        if any(keyword in query_lower for keyword in keywords):
            selected_tool_names.add(tool_name)

    # If no tool keywords match and query is purely conversational, return no tools (skip tool schema evaluation)
    if not selected_tool_names:
        if is_conversational_message(query):
            return []
        selected_tool_names.update(["web_search", "get_system_info", "send_email"])

    return [t for t in all_tools if t["function"]["name"] in selected_tool_names]


async def _async_post_response_storage(
    conversation_id: str,
    content: str,
    result_text: str,
    tool_calls_executed: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    model_name: str,
    tokens_used: int,
) -> None:
    """Asynchronously persist messages, tools, facts, and semantic memory in background without blocking prompt response."""
    try:
        from jarvis.memory.short_term import get_short_term_memory

        stm = get_short_term_memory()
        await stm.add_message(conversation_id, "user", content)

        for tc in tool_calls_executed:
            tool_name = tc.get("function", {}).get("name", "")
            tool_content = ""
            for m in messages:
                if m.get("role") == "tool" and m.get("tool_call_id") == tc.get("id"):
                    tool_content = m.get("content", "")
                    break
            if tool_content:
                summary = tool_content[:1500]
                if len(tool_content) > 1500:
                    summary += "... (truncated)"
                await stm.add_message(
                    conversation_id,
                    "system",
                    f"[Tool: {tool_name}] {summary}",
                )

        await stm.add_message(conversation_id, "assistant", result_text)
    except Exception as e:
        logger.debug("memory_store_skipped", error=str(e))

    try:
        from jarvis.memory.long_term import get_long_term_memory

        ltm = get_long_term_memory()
        await ltm.store_message(
            conversation_id=conversation_id,
            role="user",
            content=content,
            model_used=model_name,
        )
        await ltm.store_message(
            conversation_id=conversation_id,
            role="assistant",
            content=result_text,
            model_used=model_name,
            tokens_used=tokens_used,
        )
    except Exception as e:
        logger.debug("ltm_store_skipped", error=str(e))

    try:
        from jarvis.memory.manager import get_memory_manager

        mem_mgr = get_memory_manager()
        await mem_mgr.store(
            content=f"User: {content}\nAssistant: {result_text}",
            content_type="message",
            metadata={"conversation_id": conversation_id},
        )
    except Exception as e:
        logger.debug("semantic_store_skipped", error=str(e))

    try:
        from jarvis.memory.user_profile import get_user_profile_memory

        profile_mem = get_user_profile_memory()
        await profile_mem.extract_preferences_from_text(content)
    except Exception:
        pass


async def process_message(
    content: str,
    conversation_id: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """
    Process a user message through the full intelligence pipeline.

    Pipeline:
    1. Get/create conversation context
    2. Recall relevant memories
    3. Build context-aware prompt
    4. Generate LLM response (with tool use)
    5. Store conversation in memory
    6. Return response

    Args:
        content: The user's message text.
        conversation_id: Optional existing conversation ID.
        model: Optional model override. If None, uses the configured default.

    Returns:
        Dict with response, conversation_id, and tools used.
    """
    from jarvis.intelligence.llm_provider import LLMProvider

    # Create or continue conversation
    if conversation_id is None:
        conversation_id = str(uuid.uuid4())

    logger.info(
        "processing_message",
        content=content[:100],
        conversation_id=conversation_id,
        model_override=model,
    )

    # Preserve the original wording while making common Roman-script
    # Hindi/Gujarati/Marathi commands reliable for local keyword routing.
    interpreted_message = interpret_code_switched_message(content)
    if interpreted_message.interpretation:
        logger.debug("code_switched_message_interpreted", gloss=interpreted_message.interpretation)

    # Local models occasionally say an action was completed without emitting a
    # tool call. Background-tab requests must never follow that path: execute
    # their explicit command directly and report the real tool result.
    background_tab_target = get_background_tab_target(content)
    if background_tab_target:
        from jarvis.tools.registry import execute_tool

        logger.info("reasoner_executing_background_tab", target=background_tab_target)
        try:
            result = await asyncio.wait_for(
                execute_tool(
                    "open_website",
                    {"target": background_tab_target, "in_background": True},
                ),
                timeout=_TOOL_EXECUTION_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            result = "Opening the background tab timed out. Please try again."
        except Exception as e:
            logger.error("background_tab_request_failed", error=str(e))
            result = f"Failed to open a background tab: {str(e)}"

        return {
            "response": str(result),
            "conversation_id": conversation_id,
            "tools_used": ["open_website"],
            "model": "deterministic-router",
            "tokens": 0,
        }

    # Deterministic router for explicit "open <target> in <app>" requests
    open_in_app = get_open_in_app_target(content)
    if open_in_app:
        app_name, target = open_in_app
        from jarvis.tools.registry import execute_tool

        logger.info("reasoner_executing_open_in_app", app=app_name, target=target)
        try:
            result = await asyncio.wait_for(
                execute_tool(
                    "open_app",
                    {"app_name_or_path": app_name, "args": [target]},
                ),
                timeout=_TOOL_EXECUTION_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            result = f"Opening '{target}' in {app_name} timed out."
        except Exception as e:
            logger.error("open_in_app_request_failed", error=str(e))
            result = f"Failed to open '{target}' in {app_name}: {str(e)}"

        return {
            "response": str(result),
            "conversation_id": conversation_id,
            "tools_used": ["open_app"],
            "model": "deterministic-router",
            "tokens": 0,
        }

    # Deterministic router for ordinal reference requests ("the first one", "open that file")
    ordinal_ref = get_ordinal_reference(content)
    if ordinal_ref:
        idx, prefer_file = ordinal_ref
        try:
            from jarvis.memory.short_term import ShortTermMemory
            from jarvis.tools.registry import execute_tool

            stm = ShortTermMemory()
            history = await stm.get_history(conversation_id)
            recent_paths = find_paths_in_history(history)

            if recent_paths:
                chosen_path = None
                if prefer_file:
                    file_paths = [p for p in recent_paths if p[0] == "FILE"]
                    if file_paths and len(file_paths) >= idx:
                        chosen_path = file_paths[idx - 1][1]
                if not chosen_path and len(recent_paths) >= idx:
                    chosen_path = recent_paths[idx - 1][1]

                if chosen_path:
                    logger.info("reasoner_executing_ordinal_open_path", chosen_path=chosen_path, ordinal=idx)
                    result = await execute_tool("open_path", {"path": chosen_path})
                    return {
                        "response": str(result),
                        "conversation_id": conversation_id,
                        "tools_used": ["open_path"],
                        "model": "deterministic-router",
                        "tokens": 0,
                    }
        except Exception as e:
            logger.error("ordinal_reference_routing_failed", error=str(e))

    # Deterministic router for explicit "open file <target>" requests
    open_file_target = get_open_file_explicit_target(content)
    if open_file_target:
        from jarvis.tools.registry import execute_tool

        logger.info("reasoner_executing_open_file_explicit", target=open_file_target)
        try:
            result = await asyncio.wait_for(
                execute_tool("open_path", {"path": open_file_target}),
                timeout=_TOOL_EXECUTION_TIMEOUT_SECONDS,
            )
        except Exception as e:
            result = f"Failed to open file '{open_file_target}': {str(e)}"

        return {
            "response": str(result),
            "conversation_id": conversation_id,
            "tools_used": ["open_path"],
            "model": "deterministic-router",
            "tokens": 0,
        }

    # Build context


    context_parts = [
        f"Current time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Conversation ID: {conversation_id}",
    ]

    # Try to recall relevant memories (skip vector search for simple conversational messages)
    memory_context = ""
    if not is_conversational_message(content):
        try:
            from jarvis.memory.manager import get_memory_manager

            manager = get_memory_manager()
            memories = await manager.recall(query=content, limit=5, current_conversation_id=conversation_id)
            if memories:
                memory_context = "\n\nRelevant memories & past conversation context:\n"
                for mem in memories:
                    memory_context += f"- {mem.get('content', '')}\n"
                context_parts.append(memory_context)
        except Exception as e:
            logger.debug("memory_recall_skipped", error=str(e))

    # Try to get user profile and preferences
    try:
        from jarvis.memory.user_profile import get_user_profile_memory

        profile = get_user_profile_memory()
        user_info = await profile.get_profile()
        if user_info.get("user_name"):
            context_parts.append(f"User: {user_info['user_name']}")
        prefs = user_info.get("preferences")
        if prefs and isinstance(prefs, dict) and prefs:
            pref_items = [f"{k}: {v}" for k, v in prefs.items()]
            context_parts.append("User Preferences & Stored Profile Facts:\n- " + "\n- ".join(pref_items))
    except Exception as e:
        logger.debug("user_profile_skipped", error=str(e))

    # Build system prompt with context
    context_str = "\n".join(context_parts)
    system_prompt = JARVIS_SYSTEM_PROMPT.format(context=context_str)

    # Build messages
    messages = [
        {"role": "system", "content": system_prompt},
    ]

    # Add conversation history from short-term memory (capped to 15 recent messages)
    try:
        from jarvis.memory.short_term import get_short_term_memory

        stm = get_short_term_memory()
        history = await stm.get_history(conversation_id, limit=15)
        messages.extend(history)
    except Exception:
        pass

    # Add current message
    messages.append({"role": "user", "content": interpreted_message.llm_content})

    # Generate response
    try:
        from jarvis.tools.registry import get_all_tools, execute_tool
        from jarvis.intelligence.llm_provider import get_llm_provider

        llm = get_llm_provider()
        await llm.initialize()

        # Filter tools to only those relevant to the user query to prevent evaluation timeout on local LLMs
        registered_tools = filter_relevant_tools(
            interpreted_message.routing_text,
            get_all_tools(),
        )
        max_iterations = 5
        tool_calls_executed = []
        last_response = None

        for i in range(max_iterations):
            response = await llm.generate(
                messages=messages,
                tools=registered_tools if registered_tools else None,
                model=model,
                temperature=0.7,
                max_tokens=4096,
            )
            last_response = response

            # Add assistant response to system reasoning context history
            messages.append({
                "role": "assistant",
                "content": response.content,
                "tool_calls": response.tool_calls
            })

            if not response.tool_calls:
                break
                
            # Define tool execution priority so data gathering runs before actions
            def get_tool_priority(tc):
                name = tc.get("function", {}).get("name", "")
                if name in ["web_search", "get_system_info", "read_file", "list_directory", "find_files"]:
                    return 0
                if name in ["open_app", "open_path", "open_website"]:
                    return 1
                return 2
                
            sorted_tool_calls = sorted(response.tool_calls, key=get_tool_priority)

            # Execute tool calls
            for tc in sorted_tool_calls:
                tool_name = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"]["arguments"]) if isinstance(tc["function"]["arguments"], str) else tc["function"]["arguments"]
                except Exception:
                    args = {}

                logger.info("reasoner_executing_tool", tool=tool_name, arguments=args)
                try:
                    tool_result = await asyncio.wait_for(
                        execute_tool(tool_name, args),
                        timeout=_TOOL_EXECUTION_TIMEOUT_SECONDS,
                    )
                except asyncio.TimeoutError:
                    logger.warning(
                        "reasoner_tool_timeout",
                        tool=tool_name,
                        timeout_seconds=_TOOL_EXECUTION_TIMEOUT_SECONDS,
                    )
                    tool_result = (
                        f"Tool '{tool_name}' timed out after "
                        f"{_TOOL_EXECUTION_TIMEOUT_SECONDS:.0f} seconds."
                    )
                except Exception as e:
                    tool_result = f"Error executing tool: {str(e)}"

                tool_calls_executed.append(tc)

                # Append tool response to context history
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "name": tool_name,
                    "content": str(tool_result)
                })

        # Extract tool outputs if available
        tool_outputs = [
            str(m.get("content")) for m in messages
            if m.get("role") == "tool" and m.get("content")
        ]

        result_text = last_response.content if (last_response and last_response.content) else ""
        result_lower = result_text.lower().strip()

        # Check if response is just a generic fallback phrase from local LLMs
        is_generic = any(gp in result_lower for gp in [
            "action executed", "action completed", "tool executed", "done, sir", "done sir",
            "task executed", "task completed", "i have executed", "i have completed",
            "command executed", "operation complete"
        ])

        if (not result_text or is_generic) and tool_outputs:
            result_text = "\n\n".join(tool_outputs)

        if not result_text:
            result_text = "Action executed, sir."

        # Launch memory persistence asynchronously in background so response returns instantly
        asyncio.create_task(
            _async_post_response_storage(
                conversation_id=conversation_id,
                content=content,
                result_text=result_text,
                tool_calls_executed=tool_calls_executed,
                messages=messages,
                model_name=last_response.model if last_response else "unknown",
                tokens_used=last_response.total_tokens if last_response else 0,
            )
        )

        return {
            "response": result_text,
            "conversation_id": conversation_id,
            "tools_used": [tc.get("function", {}).get("name", "") for tc in tool_calls_executed],
            "model": last_response.model if last_response else "unknown",
            "tokens": last_response.total_tokens if last_response else 0,
        }

    except Exception as e:
        logger.error("reasoning_error", error=str(e))
        return {
            "response": "I apologize, sir. I've encountered an issue processing your request. "
                        f"The error was: {str(e)}. Shall I try a different approach?",
            "conversation_id": conversation_id,
            "tools_used": [],
            "error": str(e),
        }
