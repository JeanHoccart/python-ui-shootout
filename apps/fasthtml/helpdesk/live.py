"""Live updates: every write publishes the ids it touched; each browser holds one SSE stream."""

from __future__ import annotations

import asyncio
import sqlite3
import time
from datetime import UTC, datetime, timedelta

from fasthtml.common import sse_message

from . import db


class Hub:
    def __init__(self):
        self.queues: set[asyncio.Queue] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.last_local = 0.0

    async def start(self):
        self.loop = asyncio.get_running_loop()
        self.watcher = asyncio.create_task(self.watch_other_processes())

    def publish(self, *ids: int):
        """Safe to call from the worker threads that run sync handlers."""
        self.last_local = time.monotonic()
        if self.loop is not None:
            self.loop.call_soon_threadsafe(self._fanout, tuple(ids))

    async def watch_other_processes(self):
        """Writes made by another process sharing the database bump SQLite's data_version."""
        conn = sqlite3.connect(db.DB_PATH, timeout=5)
        version = conn.execute("PRAGMA data_version").fetchone()[0]
        while True:
            await asyncio.sleep(0.5)
            try:
                now = conn.execute("PRAGMA data_version").fetchone()[0]
                if now == version:
                    continue
                version = now
                if time.monotonic() - self.last_local < 1.5:  # our own write, already published
                    continue
                since = (datetime.now(UTC) - timedelta(seconds=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
                ids = [r[0] for r in conn.execute("SELECT id FROM tickets WHERE updated_at >= ?", (since,))]
                self._fanout(tuple(ids))
            except sqlite3.Error:
                continue

    def _fanout(self, ids):
        for queue in self.queues:
            queue.put_nowait(ids)

    async def stream(self):
        queue = asyncio.Queue()
        self.queues.add(queue)
        try:
            yield ": connected\n\n"
            while True:
                try:
                    ids = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                while not queue.empty():  # coalesce bursts (bulk edits)
                    ids += queue.get_nowait()
                yield sse_message("changed", event="changed")
                for tid in dict.fromkeys(ids):
                    yield sse_message("changed", event=f"ticket-{tid}")
        finally:
            self.queues.discard(queue)


hub = Hub()
