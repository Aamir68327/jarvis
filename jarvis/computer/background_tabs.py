"""Cross-process queue for the local Opera GX background-tab extension."""

from __future__ import annotations

import asyncio
import sqlite3
import time
from pathlib import Path


class BackgroundTabQueue:
    """Deliver URLs while the local Opera extension is actively polling or connected via WebSocket."""

    def __init__(self, database_path: Path | None = None) -> None:
        project_root = Path(__file__).resolve().parents[2]
        self._database_path = database_path or project_root / "data" / "background_tabs.sqlite3"

    async def enqueue(self, url: str) -> bool:
        """Queue a URL when an Opera extension has checked in recently or WebSocket is connected."""
        queued = await asyncio.to_thread(self._enqueue, url)
        if queued:
            await self._broadcast_ws(url)
        return queued

    async def _broadcast_ws(self, url: str) -> None:
        """Broadcast background tab URL over active WebSockets for instant delivery."""
        try:
            from jarvis.core.gateway import ws_manager
            await ws_manager.broadcast({
                "type": "computer.open_background_tab",
                "url": url,
            })
        except Exception:
            pass

    def _enqueue(self, url: str) -> bool:
        with self._connect() as connection:
            self._initialize(connection)
            heartbeat = connection.execute(
                "SELECT checked_at FROM background_tab_extension WHERE id = 1"
            ).fetchone()
            
            has_recent_heartbeat = heartbeat is not None and (time.time() - heartbeat[0] <= 90.0)
            has_active_ws = self._has_active_ws()

            if not (has_recent_heartbeat or has_active_ws):
                return False
            connection.execute(
                "INSERT INTO background_tab_urls (url) VALUES (?)",
                (url,),
            )
            return True

    @staticmethod
    def _has_active_ws() -> bool:
        try:
            from jarvis.core.gateway import ws_manager
            return ws_manager.active_count > 0
        except Exception:
            return False

    async def record_heartbeat(self) -> None:
        """Record an extension heartbeat (called via HTTP or WebSocket)."""
        await asyncio.to_thread(self._record_heartbeat)

    def _record_heartbeat(self) -> None:
        with self._connect() as connection:
            self._initialize(connection)
            connection.execute(
                "INSERT INTO background_tab_extension (id, checked_at) VALUES (1, ?) "
                "ON CONFLICT(id) DO UPDATE SET checked_at = excluded.checked_at",
                (time.time(),),
            )
            connection.commit()

    async def take_pending(self) -> list[str]:
        """Record an extension heartbeat and atomically return pending URLs."""
        return await asyncio.to_thread(self._take_pending)

    def _take_pending(self) -> list[str]:
        with self._connect() as connection:
            self._initialize(connection)
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute(
                    "INSERT INTO background_tab_extension (id, checked_at) VALUES (1, ?) "
                    "ON CONFLICT(id) DO UPDATE SET checked_at = excluded.checked_at",
                    (time.time(),),
                )
                rows = connection.execute(
                    "SELECT id, url FROM background_tab_urls ORDER BY id"
                ).fetchall()
                if rows:
                    connection.executemany(
                        "DELETE FROM background_tab_urls WHERE id = ?",
                        [(row[0],) for row in rows],
                    )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return [row[1] for row in rows]

    def _connect(self) -> sqlite3.Connection:
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self._database_path, timeout=5.0)

    @staticmethod
    def _initialize(connection: sqlite3.Connection) -> None:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS background_tab_extension "
            "(id INTEGER PRIMARY KEY CHECK (id = 1), checked_at REAL NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS background_tab_urls "
            "(id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL)"
        )


background_tabs = BackgroundTabQueue()

