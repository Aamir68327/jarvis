"""
JARVIS — Structured Logging Configuration.

Uses `structlog` for structured JSON logging with rich console output
in development mode and JSON output in production.
"""

from __future__ import annotations

import logging
import sys
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from jarvis.config.settings import Settings


def setup_logging(settings: Settings) -> None:
    """
    Configure structured logging for the application.

    In development: colored, human-readable console output.
    In production: JSON-formatted structured logs.

    Args:
        settings: Application settings for log level and environment.
    """
    log_level = getattr(logging, settings.jarvis_log_level.upper(), logging.INFO)

    # Shared processors for all modes
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]

    if settings.is_development:
        # Development: pretty console output
        renderer = structlog.dev.ConsoleRenderer(
            colors=True,
            pad_event=40,
        )
    else:
        # Production: JSON output
        renderer = structlog.processors.JSONRenderer(sort_keys=True)

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Configure standard library logging to work with structlog
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    # Root logger
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(log_level)

    # Suppress noisy third-party loggers
    for logger_name in [
        "uvicorn.access",
        "sqlalchemy.engine",
        "httpx",
        "httpcore",
        "urllib3",
        "asyncio",
        "multipart",
    ]:

        logging.getLogger(logger_name).setLevel(logging.WARNING)

    # Allow SQLAlchemy echo in debug mode
    if settings.database.echo:
        logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """
    Get a named structured logger.

    Args:
        name: Logger name, typically __name__ of the calling module.

    Returns:
        A bound structured logger instance.

    Example:
        >>> logger = get_logger(__name__)
        >>> logger.info("processing_request", user="alex", action="search")
    """
    return structlog.get_logger(name)
