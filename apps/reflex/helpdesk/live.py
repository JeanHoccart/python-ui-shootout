"""Change notifications for live updates (SPEC section 11).

Every write made through this app calls `bump()`, which wakes the per-tab
watcher background tasks at once (see `AppState.watch_changes`). A lifespan
task also polls SQLite's `PRAGMA data_version`, which changes when another
connection commits, so writes from other processes sharing the database are
picked up within about a second too.
"""

from __future__ import annotations

import asyncio
import contextlib
import sqlite3
from typing import Any

from . import db

app: Any = None  # the rx.App, set by helpdesk.py
_revision = 0
_changed = asyncio.Event()
_watch_conn: sqlite3.Connection | None = None
_seen_version = -1


def revision() -> int:
    return _revision


def bump() -> None:
    """Signal that the database changed; wake every waiting watcher."""
    global _revision, _changed, _seen_version
    _revision += 1
    _changed.set()
    _changed = asyncio.Event()
    if _watch_conn is not None:  # our own write: no need to signal it twice
        with contextlib.suppress(sqlite3.Error):
            _seen_version = db.data_version(_watch_conn)


def is_connected(token: str) -> bool:
    """Whether the browser tab with this client token still has a websocket open."""
    namespace = app.event_namespace if app is not None else None
    return namespace is None or token in namespace.token_to_sid


async def wait_for_change(seen: int, timeout: float) -> int:
    """Return the current revision once it differs from `seen` (or after `timeout`)."""
    if _revision == seen:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(_changed.wait(), timeout)
    return _revision


async def watch_database() -> None:
    """Lifespan task: notice commits made by other processes."""
    global _watch_conn, _seen_version
    _watch_conn = sqlite3.connect(db.DB_PATH, timeout=10)
    _seen_version = db.data_version(_watch_conn)
    try:
        while True:
            await asyncio.sleep(1)
            with contextlib.suppress(sqlite3.Error):
                version = db.data_version(_watch_conn)
                if version != _seen_version:
                    _seen_version = version
                    bump()
    finally:
        _watch_conn.close()
        _watch_conn = None
