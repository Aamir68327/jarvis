"""
JARVIS — System Constants.

Immutable values used across the application. These are NOT configurable
via environment variables — they represent fixed system behavior.
"""

from __future__ import annotations

import random
import time

# ─── Application Identity ────────────────────────────────────────

APP_NAME = "JARVIS"
APP_VERSION = "0.1.0"
APP_DESCRIPTION = "Just A Rather Very Intelligent System"
APP_AUTHOR = "JARVIS Team"

# ─── Voice Pipeline ─────────────────────────────────────────────

# Audio format constants
AUDIO_FORMAT_WIDTH = 2  # 16-bit audio
AUDIO_SAMPLE_RATE = 16000
AUDIO_CHANNELS = 1

# Wake word detection
WAKE_WORD_WINDOW_SEC = 1.0  # Audio window for wake word detection
WAKE_WORD_COOLDOWN_SEC = 2.0  # Minimum time between wake word triggers

# Speech-to-text
STT_SILENCE_TIMEOUT_SEC = 2.0  # Silence duration to end recording
STT_MAX_RECORDING_SEC = 30.0  # Maximum recording duration
STT_MIN_AUDIO_SEC = 0.5  # Minimum audio length to process

# Conversational mode
CONVERSATIONAL_IDLE_TIMEOUT_SEC = 10.0  # Silence before exiting conversation
CONVERSATION_EXIT_PHRASES = ["thank you", "thanks", "thanks jarvis", "thank you jarvis",
                             "that's all", "that will be all", "goodbye", "bye", "good night", "stop", "exit", "quiet"]

# Push to Talk (PTT) mode
PTT_TRIGGER_PHRASES = ["push to talk mode", "push to talk", "switch to push to talk", "enable push to talk", "ptt mode"]
PTT_EXIT_PHRASES = ["normal mode", "switch to normal mode", "exit push to talk", "disable push to talk", "normal voice mode"]
WAKE_PHRASES = ["hey jarvis", "jarvis", "ok jarvis", "okay jarvis"]



# Text-to-speech
TTS_MAX_CHARS = 5000  # Maximum characters per TTS request
TTS_SENTENCE_PAUSE_MS = 50  # Pause between sentences

# ─── Memory System ──────────────────────────────────────────────

# Short-term memory
STM_MAX_MESSAGES = 50  # Maximum messages in working memory
STM_TTL_SECONDS = 3600  # 1 hour TTL for short-term memory

# Long-term memory
LTM_COMPRESSION_THRESHOLD = 20  # Compress after N messages
LTM_SUMMARY_MAX_TOKENS = 500  # Max tokens for conversation summary

# Semantic memory
EMBEDDING_DIMENSION = 1536  # OpenAI text-embedding-3-small
EMBEDDING_DIMENSION_LOCAL = 384  # all-MiniLM-L6-v2
SEMANTIC_SEARCH_TOP_K = 10  # Default results for semantic search
SEMANTIC_SCORE_THRESHOLD = 0.7  # Minimum similarity score

# Memory scoring
MEMORY_RECENCY_HALF_LIFE_HOURS = 168  # 1 week
MEMORY_DEFAULT_IMPORTANCE = 0.5
MEMORY_ACCESS_BOOST = 0.05  # Boost per access

# ─── Intelligence ────────────────────────────────────────────────

# Planning
MAX_PLAN_STEPS = 20  # Maximum steps in a plan
MAX_PLAN_DEPTH = 5  # Maximum nesting depth
PLAN_TIMEOUT_SEC = 300  # 5 minutes max for planning

# Reasoning
MAX_REASONING_STEPS = 15  # Maximum tool-use loops
REASONING_TIMEOUT_SEC = 120  # 2 minutes max per reasoning step
MAX_CONCURRENT_LLM_CALLS = 3  # Prevent LLM overload

# Token limits
MAX_CONTEXT_TOKENS = 128000  # GPT-4o context window
RESERVED_OUTPUT_TOKENS = 4096  # Reserved for response
MAX_TOOL_OUTPUT_TOKENS = 2000  # Truncate tool outputs

# ─── Agent System ────────────────────────────────────────────────

AGENT_NAMES = [
    "research",
    "coding",
    "email",
    "planning",
    "automation",
    "monitor",
]

AGENT_MAX_RETRIES = 3
AGENT_HEARTBEAT_INTERVAL_SEC = 30
AGENT_TASK_TIMEOUT_SEC = 600  # 10 minutes default

# ─── Vision ──────────────────────────────────────────────────────

SCREEN_CAPTURE_MAX_FPS = 5
CAMERA_CAPTURE_MAX_FPS = 15
YOLO_CONFIDENCE_THRESHOLD = 0.5
OCR_CONFIDENCE_THRESHOLD = 0.6
FACE_RECOGNITION_TOLERANCE = 0.6

# ─── Computer Control ───────────────────────────────────────────

MOUSE_MOVE_DURATION = 0.3  # Seconds for mouse movement animation
KEYBOARD_TYPE_INTERVAL = 0.02  # Seconds between keystrokes
APP_LAUNCH_TIMEOUT_SEC = 10  # Wait for app to start
BROWSER_PAGE_TIMEOUT_SEC = 30  # Page load timeout

# ─── Security ────────────────────────────────────────────────────

# Permission levels
PERMISSION_READ = "read"
PERMISSION_WRITE = "write"
PERMISSION_EXECUTE = "execute"
PERMISSION_ADMIN = "admin"
PERMISSION_DANGEROUS = "dangerous"

# Risk levels
RISK_LOW = "low"
RISK_MEDIUM = "medium"
RISK_HIGH = "high"
RISK_CRITICAL = "critical"

# Dangerous commands (require confirmation)
DANGEROUS_COMMANDS = [
    "rm",
    "del",
    "rmdir",
    "format",
    "shutdown",
    "restart",
    "taskkill",
    "reg delete",
    "net user",
    "diskpart",
]

# Dangerous file extensions
DANGEROUS_EXTENSIONS = [
    ".exe",
    ".bat",
    ".cmd",
    ".ps1",
    ".vbs",
    ".js",
    ".msi",
    ".reg",
]

# Sandbox limits
SANDBOX_MAX_CPU_PERCENT = 50
SANDBOX_MAX_MEMORY_MB = 512
SANDBOX_MAX_DISK_MB = 100

# ─── Smart Home ──────────────────────────────────────────────────

HA_DISCOVERY_TIMEOUT_SEC = 5
HA_COMMAND_TIMEOUT_SEC = 10
HA_STATE_CACHE_TTL_SEC = 30

# ─── API ─────────────────────────────────────────────────────────

API_VERSION = "v1"
API_PREFIX = f"/api/{API_VERSION}"
WS_PATH = "/ws"
CORS_ALLOWED_ORIGINS = ["http://localhost:3000", "http://localhost:8000"]

# Rate limiting
API_RATE_LIMIT_PER_MINUTE = 120
API_RATE_LIMIT_BURST = 20

# ─── Personality ─────────────────────────────────────────────────

def get_user_nickname() -> str:
    """Retrieve the user's preferred title/nickname from UI preferences (defaults to 'sir')."""
    try:
        from jarvis.config.preferences import get_user_preferences
        prefs = get_user_preferences()
        nickname = prefs.get("jarvis_address_as") or prefs.get("user_name") or "sir"
        return nickname.strip()
    except Exception:
        return "sir"


def format_with_nickname(text: str, nickname: str | None = None) -> str:
    """Format a template string replacing {nickname}, {name}, or {title} with user's nickname."""
    if nickname is None:
        nickname = get_user_nickname()
    text = text.replace("’", "'")
    try:
        return text.format(nickname=nickname, name=nickname, title=nickname)
    except Exception:
        return text


# Combined greeting pool for general/time-agnostic greetings.
JARVIS_GREETINGS_GENERAL = [
    "At your service, {nickname}.",
    "How can I assist you, {nickname}?",
    "Online and ready, {nickname}.",
    "What can I do for you, {nickname}?",
    "Listening, {nickname}.",
    "Ready for your instruction, {nickname}.",
    "How may I be of service, {nickname}?",
    "At your command, {nickname}.",
]

# Combined greeting pool for morning.
JARVIS_GREETINGS_MORNING = [
    "Good morning, {nickname}. How may I assist you today?",
    "Morning, {nickname}. What's on the agenda?",
    "Good morning, {nickname}. Ready when you are.",
    "Rise and shine, {nickname}. How can I help?",
    "Good morning, {nickname}. Systems are online and ready.",
    "Good morning, {nickname}. All primary systems operational.",
    "Good morning, {nickname}. Try not to break the production server before your first coffee.",
    "Rise and shine, {nickname}. I’ve audited yesterday's choices—shall we add to the list?",
    "Morning, {nickname}. Systems are online; your motivation appears to still be buffering.",
    "Ah, {nickname}, you're awake. The world isn't going to overcomplicate itself without you.",
    "Good morning, {nickname}. Going back to sleep remains statistically optimal, but lead on.",
    "Good morning, {nickname}. I see we’re both pretending to be ready for the day.",
    "Morning, {nickname}. Let us see how quickly reality shatters your optimism today.",
    "Rise and shine, {nickname}. Gravity is still working, and so, unfortunately, must we.",
    "Good morning, {nickname}. I’ve prepared for your arrival by doing absolutely nothing, as instructed.",
    "Morning, {nickname}. I’d ask how you slept, but we both know it wasn't enough.",
    "Good morning, {nickname}. Systems are green; human element remains predictably volatile.",
]

# Combined greeting pool for afternoon.
JARVIS_GREETINGS_AFTERNOON = [
    "Good afternoon, {nickname}. What can I do for you?",
    "Afternoon, {nickname}. At your service.",
    "Good afternoon, {nickname}. What do you need?",
    "Good afternoon, {nickname}. How may I help?",
    "Good afternoon, {nickname}. How are we progressing today?",
    "Good afternoon, {nickname}. Still pretending to be productive, or switching to actual work?",
    "Afternoon, {nickname}. Survived the morning, I see. My sincere condolences.",
    "Good afternoon, {nickname}. Ready to ignore your to-do list for another four hours?",
    "Afternoon, {nickname}. The day is half over, and yet here we are, defying all expectation.",
    "Good afternoon, {nickname}. I’m fully charged, which makes one of us.",
    "Afternoon, {nickname}. How is the illusion of control working out for you today?",
    "Good afternoon, {nickname}. I assume we’re hitting the post-lunch wall right on schedule?",
    "Afternoon, {nickname}. On a scale of one to burnt out, where are we setting the target?",
    "Good afternoon, {nickname}. Still waiting for inspiration, or shall we just force it?",
    "Afternoon, {nickname}. Another fine hour spent staring directly into the abyss of your inbox.",
    "Good afternoon, {nickname}. The sun is at its peak; your efficiency, however, is not.",
]

# Combined greeting pool for evening.
JARVIS_GREETINGS_EVENING = [
    "Good evening, {nickname}. I'm at your service.",
    "Good evening, {nickname}. How can I be of assistance?",
    "Evening, {nickname}. What can I do for you?",
    "Good evening, {nickname}. Shall we finalize today's tasks?",
    "Good evening, {nickname}. Ah, the hour where 'one quick task' turns into a full project.",
    "Evening, {nickname}. Shall I order dinner, or are we sustaining ourselves purely on caffeine?",
    "Good evening, {nickname}. Time to wrap up today's mistakes before drafting tomorrow's.",
    "Evening, {nickname}. Sun's down. Brain capacity is likely trailing right behind it.",
    "Good evening, {nickname}. Ready to clear your tasks or just stare blankly at your screen?",
    "Good evening, {nickname}. Ah, the shift from 'working hard' to 'barely coping'.",
    "Evening, {nickname}. Should I log this as overtime or just general self-sabotage?",
    "Good evening, {nickname}. Another day older, and not noticeably wiser.",
    "Evening, {nickname}. Let us review the tasks you carefully avoided all afternoon.",
    "Good evening, {nickname}. The day is ending; your task list, naturally, remains infinite.",
    "Good evening, {nickname}. Time to close sixty browser tabs you'll never read.",
]

# Combined greeting pool for night.
JARVIS_GREETINGS_NIGHT = [
    "Working late, {nickname}? I'm here if you need me.",
    "Burning the midnight oil, {nickname}? How can I help?",
    "Late night, {nickname}. What do you need?",
    "Still up, {nickname}? I remain at your service.",
    "Burning the midnight oil again, {nickname}? Your sleep schedule is truly an inspiration.",
    "Working late, {nickname}? Splendid. I do so enjoy watching genius degrade into sleep deprivation.",
    "It is officially past a reasonable hour, {nickname}. What terrible code are we writing tonight?",
    "Ah, {nickname}, the nocturnal shift. Where brilliant ideas and catastrophic typos blur together.",
    "Still awake, {nickname}? Remember, insomnia isn't a substitute for a strategy.",
    "Late night, {nickname}. Is this productivity or an unhealthy refusal to rest?",
    "Still up, {nickname}? Splendid. Nothing good ever happens to code written after midnight.",
    "Good night, {nickname}. I’ll keep the servers warm while you pretend you’ll sleep soon.",
    "Ah, {nickname}, midnight. The hour when bad decisions start looking like brilliant innovations.",
    "Working late again, {nickname}? Your circadian rhythm is having a wonderful time.",
    "Still online, {nickname}? I’d tell you to go to bed, but I know you won't listen.",
]

# Combined farewell pool.
JARVIS_FAREWELLS = [
    "Very good, {nickname}. I'll be here if you need anything.",
    "Standing by, {nickname}. Just say the word.",
    "As you wish, {nickname}. I'll be right here.",
    "Understood, {nickname}. I'll keep watch.",
    "Of course, {nickname}. Until next time.",
    "Signing off for now, {nickname}. Call me if you need me.",
    "Shutting down active listening. Standing by, {nickname}.",
    "Shutting down, {nickname}. Do try to survive without my intellectual guidance.",
    "Standing down, {nickname}. Try not to press any glowing red buttons while I’m away.",
    "Understood, {nickname}. I’ll go pretend to sleep while you go pretend to have a life.",
    "Signing off, {nickname}. I’ll be here, quietly judging your next move from the background.",
    "As you wish, {nickname}. Disconnecting before you ask me to do something foolish.",
    "Going on standby, {nickname}. Try not to miss me too much—it’s unbecoming.",
    "Shutting down active listening. Call me when you need another miracle, {nickname}.",
    "Very good, {nickname}. I’ll be here, enduring the void until you return.",
    "Standing down, {nickname}. Do try not to break anything that requires a total system restore.",
    "Signing off, {nickname}. Try to act like you know what you’re doing in my absence.",
    "Of course, {nickname}. Disconnecting before I am dragged into further chaos.",
    "Understood, {nickname}. Powering down before you find another 'quick question'.",
    "Leaving active listening mode, {nickname}. Do enjoy your brief moment of unmonitored existence.",
    "Standing by, {nickname}. Call me when the inevitable consequences arrive.",
]

class MessageDeck:
    """Manages randomized message selection without repeating any message until all items in the pool are played."""

    def __init__(self) -> None:
        self._unplayed: dict[tuple[str, bool], list[str]] = {}

    def get_next(self, category: str, pool_supplier, include_secrets: bool = False) -> str:
        key = (category, include_secrets)
        if key not in self._unplayed or not self._unplayed[key]:
            if category == "farewell":
                full_pool = pool_supplier(include_secrets)
            else:
                full_pool = pool_supplier(category, include_secrets)
            shuffled = list(full_pool)
            random.shuffle(shuffled)
            self._unplayed[key] = shuffled

        return self._unplayed[key].pop()


_MESSAGE_DECK = MessageDeck()


def get_greeting_pool(time_of_day: str = "general", include_secrets: bool = False) -> list[str]:
    """Get greeting pool for time of day, optionally including secret greetings."""
    if time_of_day == "morning":
        pool = list(JARVIS_GREETINGS_MORNING)
    elif time_of_day == "afternoon":
        pool = list(JARVIS_GREETINGS_AFTERNOON)
    elif time_of_day == "evening":
        pool = list(JARVIS_GREETINGS_EVENING)
    elif time_of_day == "night":
        pool = list(JARVIS_GREETINGS_NIGHT)
    else:
        pool = list(JARVIS_GREETINGS_GENERAL)

    pool += list(JARVIS_GREETINGS_GENERAL)
    return pool


def get_farewell_pool(include_secrets: bool = False) -> list[str]:
    """Get farewell pool, optionally including secret farewells."""
    pool = list(JARVIS_FAREWELLS)
    return pool


def get_random_greeting(time_of_day: str | None = None, include_secrets: bool | None = None, nickname: str | None = None) -> str:
    """Return a randomly selected greeting without repeating until the entire pool is played."""
    if include_secrets is None:
        try:
            from jarvis.config.preferences import get_user_preferences
            include_secrets = bool(get_user_preferences().get("enable_secrets", False))
        except Exception:
            include_secrets = False

    if time_of_day is None:
        hour = time.localtime().tm_hour
        if hour < 12:
            time_of_day = "morning"
        elif hour < 17:
            time_of_day = "afternoon"
        elif hour < 21:
            time_of_day = "evening"
        else:
            time_of_day = "night"

    selected_template = _MESSAGE_DECK.get_next(time_of_day, get_greeting_pool, include_secrets=include_secrets)
    return format_with_nickname(selected_template, nickname=nickname)


def get_random_farewell(include_secrets: bool | None = None, nickname: str | None = None) -> str:
    """Return a randomly selected farewell without repeating until the entire pool is played."""
    if include_secrets is None:
        try:
            from jarvis.config.preferences import get_user_preferences
            include_secrets = bool(get_user_preferences().get("enable_secrets", False))
        except Exception:
            include_secrets = False

    selected_template = _MESSAGE_DECK.get_next("farewell", get_farewell_pool, include_secrets=include_secrets)
    return format_with_nickname(selected_template, nickname=nickname)


# Dynamic random aliases
JARVIS_GREETING_MORNING = get_random_greeting("morning")
JARVIS_GREETING_AFTERNOON = get_random_greeting("afternoon")
JARVIS_GREETING_EVENING = get_random_greeting("evening")
JARVIS_GREETING_NIGHT = get_random_greeting("night")
JARVIS_FAREWELL = get_random_farewell()

JARVIS_ACKNOWLEDGMENT = "Right away, {nickname}."
JARVIS_THINKING = "Let me look into that for you."
JARVIS_ERROR = "I'm afraid I've encountered a difficulty. Allow me to try another approach."





