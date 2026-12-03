"""Live updates over Server-Sent Events.

One background task per process watches `PRAGMA data_version`, which changes whenever any
other connection (this process or another one) commits to the database. Each change is
pushed to every open browser as a `change` event; the React app then refetches what it shows.
"""

from __future__ import annotations

import asyncio
import contextlib
import sqlite3
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent

from .auth import session_user_id
from .db import DB_PATH

router = APIRouter(prefix="/api", tags=["live"])
POLL_SECONDS = 0.2


class Hub:
    def __init__(self) -> None:
        self.version = 0
        self.subscribers: set[asyncio.Queue[int]] = set()

    def subscribe(self) -> asyncio.Queue[int]:
        queue: asyncio.Queue[int] = asyncio.Queue(maxsize=1)
        self.subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[int]) -> None:
        self.subscribers.discard(queue)

    def publish(self) -> None:
        self.version += 1
        for queue in self.subscribers:
            with contextlib.suppress(asyncio.QueueFull):  # a change is already pending: coalesce
                queue.put_nowait(self.version)

    async def watch(self) -> None:
        conn = sqlite3.connect(DB_PATH, isolation_level=None)
        try:
            last = conn.execute("PRAGMA data_version").fetchone()[0]
            while True:
                await asyncio.sleep(POLL_SECONDS)
                current = conn.execute("PRAGMA data_version").fetchone()[0]
                if current != last:
                    last = current
                    self.publish()
        finally:
            conn.close()


hub = Hub()


@router.get("/events", response_class=EventSourceResponse)
async def events(uid: Annotated[int, Depends(session_user_id)]) -> AsyncIterator[ServerSentEvent]:
    queue = hub.subscribe()
    try:
        yield ServerSentEvent(event="ready", data={"version": hub.version}, retry=2000)
        while True:
            version = await queue.get()
            yield ServerSentEvent(event="change", data={"version": version})
    finally:
        hub.unsubscribe(queue)
