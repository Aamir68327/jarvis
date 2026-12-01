"""
JARVIS — Database Session Management.

Provides async SQLAlchemy session factory, connection pooling,
and transaction management utilities.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from jarvis.config.settings import DatabaseSettings

logger = structlog.get_logger(__name__)

# Module-level engine and session factory
_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


async def init_db(settings: DatabaseSettings) -> None:
    """
    Initialize the database engine and session factory.

    Creates the async engine with connection pooling and
    sets up the session factory for use throughout the application.

    Args:
        settings: Database configuration settings.
    """
    global _engine, _session_factory

    try:
        _engine = create_async_engine(
            settings.url,
            pool_size=settings.pool_size,
            max_overflow=settings.max_overflow,
            echo=settings.echo,
            pool_pre_ping=True,  # Verify connections before use
            pool_recycle=3600,  # Recycle connections after 1 hour
        )

        _session_factory = async_sessionmaker(
            bind=_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

        # Test connection
        async with _engine.begin() as conn:
            await conn.run_sync(lambda _: None)

        logger.info("database_engine_created", pool_size=settings.pool_size)

    except Exception as e:
        logger.warning("postgresql_connection_failed_falling_back_to_sqlite", error=str(e))
        from pathlib import Path
        from jarvis.config.settings import get_settings

        app_settings = get_settings()
        data_dir = app_settings.data_path
        db_file = data_dir / "jarvis.db"
        sqlite_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

        _engine = create_async_engine(
            sqlite_url,
            echo=settings.echo,
        )
        _session_factory = async_sessionmaker(
            bind=_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        await create_tables()
        logger.info("sqlite_database_initialized", db_path=str(db_file))


async def ensure_db_initialized() -> None:
    """Ensure database engine and session factory are initialized."""
    global _session_factory
    if _session_factory is None:
        from jarvis.config.settings import get_settings
        settings = get_settings()
        await init_db(settings.database)


async def close_db() -> None:
    """Close the database engine and release all connections."""
    global _engine, _session_factory

    if _engine:
        await _engine.dispose()
        _engine = None
        _session_factory = None
        logger.info("database_engine_closed")


def get_engine() -> AsyncEngine:
    """Get the current database engine."""
    if _engine is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    return _engine


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Get an async database session.

    Usage:
        async with get_session() as session:
            result = await session.execute(select(User))
            users = result.scalars().all()

    Yields:
        AsyncSession: A database session that auto-commits on success
                     and auto-rolls-back on exception.
    """
    if _session_factory is None:
        await ensure_db_initialized()

    session = _session_factory()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@asynccontextmanager
async def get_readonly_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Get a read-only database session (no auto-commit).

    Use this for SELECT queries where you don't need transactions.

    Yields:
        AsyncSession: A read-only database session.
    """
    if _session_factory is None:
        await ensure_db_initialized()

    session = _session_factory()
    try:
        yield session
    finally:
        await session.close()


async def create_tables() -> None:
    """
    Create all tables defined in the ORM models.

    This is intended for initial setup and testing.
    In production, use Alembic migrations instead.
    """
    from jarvis.db.models import Base

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("database_tables_created")


async def drop_tables() -> None:
    """
    Drop all tables. USE WITH EXTREME CAUTION.

    Only for testing and development.
    """
    from jarvis.db.models import Base

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    logger.warning("database_tables_dropped")
