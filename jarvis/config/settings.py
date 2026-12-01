"""
JARVIS — Configuration Settings.

All application configuration is loaded from environment variables (.env file)
using Pydantic Settings. Each subsystem has its own settings class, composed
into the top-level `Settings` singleton.
"""

from __future__ import annotations

import os
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

# Find and load the .env file into environment variables before instantiating settings classes
_env_path = Path(".env")
if not _env_path.exists():
    _project_root = Path(__file__).parent.parent.parent
    _env_path = _project_root / ".env"

if _env_path.exists():
    load_dotenv(str(_env_path))



class Environment(str, Enum):
    """Application environment."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class LLMProvider(str, Enum):
    """Supported LLM providers."""

    OLLAMA = "ollama"
    ANTHROPIC = "anthropic"


class PersonalityMode(str, Enum):
    """Personality modes."""

    PROFESSIONAL = "professional"
    CASUAL = "casual"
    FOCUSED = "focused"
    CREATIVE = "creative"
    DEBUG = "debug"


class SearchProvider(str, Enum):
    """Web search providers."""

    TAVILY = "tavily"
    SEARXNG = "searxng"


class EmailProvider(str, Enum):
    """Email providers."""

    GMAIL = "gmail"
    OUTLOOK = "outlook"
    IMAP = "imap"


class CalendarProvider(str, Enum):
    """Calendar providers."""

    GOOGLE = "google"
    OUTLOOK = "outlook"


# ─── Subsystem Settings ─────────────────────────────────────────


class LLMSettings(BaseSettings):
    """LLM provider configuration."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    # The general-purpose local model available to typed chat.
    ollama_model: str = "qwen2.5:3b"
    # The lightweight model used for every voice request. Keeping this separate
    # makes the chat model selector unable to change voice behaviour.
    qwen_model: str = "qwen2.5:3b"
    ollama_enabled: bool = True

    primary_provider: LLMProvider = LLMProvider.OLLAMA



class DatabaseSettings(BaseSettings):
    """Database configuration."""

    model_config = SettingsConfigDict(env_prefix="DATABASE_", extra="ignore")

    url: str = "postgresql+asyncpg://jarvis:jarvis@localhost:5432/jarvis"
    pool_size: int = 10
    max_overflow: int = 20
    echo: bool = False

    @property
    def sync_url(self) -> str:
        """Get synchronous database URL for Alembic."""
        return self.url.replace("+asyncpg", "")


class RedisSettings(BaseSettings):
    """Redis configuration."""

    model_config = SettingsConfigDict(env_prefix="REDIS_", extra="ignore")

    url: str = "redis://localhost:6379/0"
    password: str = ""


class QdrantSettings(BaseSettings):
    """Qdrant vector database configuration."""

    model_config = SettingsConfigDict(env_prefix="QDRANT_", extra="ignore")

    url: str = "http://localhost:6333"
    api_key: str = ""
    collection_prefix: str = "jarvis_"


class VoiceSettings(BaseSettings):
    """Voice system configuration."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    wake_word: str = "jarvis"
    wake_word_threshold: float = 0.8
    stt_model: str = "small"
    stt_device: str = "auto"
    stt_compute_type: str = "int8"
    tts_model: str = "en_US-ryan-high"
    tts_speaker_id: int = 0
    audio_sample_rate: int = 16000
    audio_channels: int = 1
    audio_chunk_size: int = 1024


class VisionSettings(BaseSettings):
    """Vision system configuration."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    camera_index: int = 0
    camera_resolution: str = "1280x720"
    screen_capture_monitor: int = 0
    yolo_model: str = "yolov8n.pt"
    ocr_languages: str = "en"

    @property
    def camera_width(self) -> int:
        return int(self.camera_resolution.split("x")[0])

    @property
    def camera_height(self) -> int:
        return int(self.camera_resolution.split("x")[1])


class ComputerSettings(BaseSettings):
    """Computer control configuration."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    pyautogui_failsafe: bool = True
    pyautogui_pause: float = 0.1
    browser_headless: bool = False
    browser_type: str = "chromium"


class SmartHomeSettings(BaseSettings):
    """Smart home configuration."""

    model_config = SettingsConfigDict(env_prefix="HOME_ASSISTANT_", extra="ignore")

    url: str = "http://homeassistant.local:8123"
    token: str = ""
    enabled: bool = False


class GoogleHomeSettings(BaseSettings):
    """Google Home configuration settings."""

    model_config = SettingsConfigDict(env_prefix="GOOGLE_HOME_", extra="ignore")

    enabled: bool = False
    project_id: str = ""
    device_model_id: str = ""
    credentials_file: str = "./config/google_assistant_credentials.json"
    token_file: str = "./config/google_assistant_token.json"


class EmailSettings(BaseSettings):
    """Email configuration."""

    model_config = SettingsConfigDict(env_prefix="EMAIL_", extra="ignore")

    provider: EmailProvider = EmailProvider.GMAIL
    imap_host: str = "imap.gmail.com"
    smtp_host: str = "smtp.gmail.com"
    username: str = ""
    password: str = ""
    enabled: bool = False


class CalendarSettings(BaseSettings):
    """Calendar configuration."""

    model_config = SettingsConfigDict(env_prefix="CALENDAR_", extra="ignore")

    provider: CalendarProvider = CalendarProvider.GOOGLE
    enabled: bool = False

    # Google-specific
    google_calendar_credentials_file: str = "./config/google_credentials.json"


class SearchSettings(BaseSettings):
    """Web search configuration."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    search_provider: SearchProvider = SearchProvider.TAVILY
    tavily_api_key: str = ""
    searxng_url: str = "http://localhost:8080"


class SecuritySettings(BaseSettings):
    """Security configuration."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    encryption_key: str = ""
    audit_log_dir: str = "./data/audit"
    sandbox_enabled: bool = True
    sandbox_timeout: int = 30
    confirmation_required: bool = True
    rate_limit_per_minute: int = 60


class PersonalitySettings(BaseSettings):
    """Personality configuration."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    default_personality_mode: PersonalityMode = PersonalityMode.PROFESSIONAL
    humor_frequency: float = 0.2
    proactive_suggestions: bool = True


# ─── Top-Level Settings ─────────────────────────────────────────


class Settings(BaseSettings):
    """
    Top-level application settings.

    Composes all subsystem settings and provides a single entry point
    for configuration access throughout the application.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # General
    jarvis_env: Environment = Environment.DEVELOPMENT
    jarvis_debug: bool = True
    jarvis_log_level: str = "INFO"
    jarvis_host: str = "127.0.0.1"
    jarvis_port: int = 8000
    jarvis_data_dir: str = "./data"

    # Subsystem settings (composed)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    qdrant: QdrantSettings = Field(default_factory=QdrantSettings)
    voice: VoiceSettings = Field(default_factory=VoiceSettings)
    vision: VisionSettings = Field(default_factory=VisionSettings)
    computer: ComputerSettings = Field(default_factory=ComputerSettings)
    smart_home: SmartHomeSettings = Field(default_factory=SmartHomeSettings)
    google_home: GoogleHomeSettings = Field(default_factory=GoogleHomeSettings)
    email: EmailSettings = Field(default_factory=EmailSettings)
    calendar: CalendarSettings = Field(default_factory=CalendarSettings)
    search: SearchSettings = Field(default_factory=SearchSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    personality: PersonalitySettings = Field(default_factory=PersonalitySettings)

    @field_validator("jarvis_log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in valid:
            raise ValueError(f"Invalid log level: {v}. Must be one of {valid}")
        return upper

    @property
    def data_path(self) -> Path:
        """Get resolved data directory path."""
        p = Path(self.jarvis_data_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def is_development(self) -> bool:
        return self.jarvis_env == Environment.DEVELOPMENT

    @property
    def is_production(self) -> bool:
        return self.jarvis_env == Environment.PRODUCTION


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Get the application settings singleton.

    Settings are loaded once and cached. The .env file is read from
    the current working directory or the project root.
    """
    # Find .env file — check CWD first, then project root
    env_file = Path(".env")
    if not env_file.exists():
        project_root = Path(__file__).parent.parent.parent
        env_file = project_root / ".env"

    if env_file.exists():
        os.environ.setdefault("ENV_FILE", str(env_file))

    return Settings(_env_file=str(env_file) if env_file.exists() else None)
