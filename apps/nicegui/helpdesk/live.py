"""Live updates: one NiceGUI Event that every connected page subscribes to.

Writes made by this process emit the event directly. Writes made by another
process on the same SQLite file are noticed through `PRAGMA data_version`,
polled once a second, and re-emitted as "something changed".
"""

from __future__ import annotations

import asyncio

from nicegui import Event, app, background_tasks

from . import db

# argument: the ids of the changed tickets, or None when anything may have changed
tickets_changed: Event[list[int] | None] = Event()


def changed(*ids: int) -> None:
    tickets_changed.emit(list(ids))


async def _watch_other_processes() -> None:
    version = db.data_version()
    while True:
        await asyncio.sleep(1)
        current = db.data_version()
        if current != version:
            version = current
            tickets_changed.emit(None)


app.on_startup(lambda: background_tasks.create(_watch_other_processes(), name='watch-db'))
