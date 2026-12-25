"""A slow or unreachable BigQuery must not freeze the API."""

import asyncio
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime
from types import SimpleNamespace

from app.core.config import Config
from src.infrastructure.messaging import consumers
from src.infrastructure.messaging.event_bus import Message
from src.infrastructure.persistence import repositories


def test_the_event_loop_keeps_running_during_a_slow_load(monkeypatch):
    @asynccontextmanager
    async def session():
        yield None

    async def found(self, upload_id):
        return SimpleNamespace(id=upload_id)

    monkeypatch.setitem(
        sys.modules, "app.database.database", SimpleNamespace(AsyncSessionLocal=session)
    )
    monkeypatch.setattr(repositories.PostgresUploadRepository, "get_by_id", found)
    monkeypatch.setattr(repositories.PostgresClusterRepository, "list_by_upload", found)
    monkeypatch.setattr(Config, "GCP_PROJECT_ID", "p")
    monkeypatch.setattr(consumers, "_claim_event", lambda *a: True)
    loaded = []

    def slow_load(upload, clusters):
        time.sleep(0.5)
        loaded.append(upload)

    monkeypatch.setattr(consumers, "_load_warehouse", slow_load)

    async def run():
        message = Message("e", "upload.completed", {"upload_id": 1}, datetime.now())
        task = asyncio.create_task(consumers.handle_upload_completed_warehouse(message))
        ticks = 0
        while not task.done():
            await asyncio.sleep(0.05)
            ticks += 1
        return ticks

    assert asyncio.run(run()) >= 5
    assert loaded
