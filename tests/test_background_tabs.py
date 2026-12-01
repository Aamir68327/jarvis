"""Tests for the true Opera GX background-tab queue."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest

from jarvis.computer.background_tabs import BackgroundTabQueue


@pytest.mark.asyncio
async def test_queue_only_accepts_urls_from_a_connected_extension() -> None:
    database_path = Path('data') / f'jarvis-background-tabs-{uuid4()}.sqlite3'
    producer = BackgroundTabQueue(database_path)
    consumer = BackgroundTabQueue(database_path)

    assert not await producer.enqueue("https://example.com")
    assert await consumer.take_pending() == []

    assert await producer.enqueue("https://example.com")
    assert await consumer.take_pending() == ["https://example.com"]
