"""Live updates: watch the database, tell every open browser over SSE.

One background task polls `PRAGMA data_version`, which changes whenever any
other connection (this process or another one) commits. On a change it sends
a `changed` event to every subscriber; the pages listen with the htmx SSE
extension (`hx-trigger="sse:changed"`) and re-fetch their own fragments.
Bursts of writes are coalesced into one event per poll interval.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging

from .db import connect

POLL_SECONDS = 0.25
PING_SECONDS = 15

log = logging.getLogger("helpdesk.live")


class Broker:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[str]] = set()
        self._task: asyncio.Task | None = None

    def subscribe(self) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=8)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[str]) -> None:
        self._subscribers.discard(queue)

    def publish(self, event: str) -> None:
        for queue in self._subscribers:
            with contextlib.suppress(asyncio.QueueFull):  # a slow client still gets one pending event
                queue.put_nowait(event)

    async def _watch(self) -> None:
        conn = connect()
        try:
            version = conn.execute("PRAGMA data_version").fetchone()[0]
            while True:
                await asyncio.sleep(POLL_SECONDS)
                try:
                    current = conn.execute("PRAGMA data_version").fetchone()[0]
                except Exception:  # database replaced or locked: keep watching
                    log.exception("data_version poll failed")
                    conn.close()
                    conn = connect()
                    current = None
                if current != version:
                    version = current
                    self.publish("changed")
        finally:
            conn.close()

    def start(self) -> None:
        self._task = asyncio.create_task(self._watch())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task


broker = Broker()


async def stream(queue: asyncio.Queue[str]):
    """The text/event-stream body for one browser."""
    try:
        yield "retry: 1000\n\n"
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), PING_SECONDS)
            except TimeoutError:
                yield ": ping\n\n"
                continue
            yield f"event: {event}\ndata: {event}\n\n"
    finally:
        broker.unsubscribe(queue)
