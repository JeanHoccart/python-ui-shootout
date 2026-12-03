"""``./build.sh`` step: compile the Tailwind stylesheet once, ahead of time.

Bretzel compiles the production sheet at startup and caches it under
``.bretzel/css/``; running the app's lifespan here fills that cache, so
``./run.sh`` starts on an already-compiled sheet.
"""

from __future__ import annotations

import asyncio

from helpdesk.main import app


async def _lifespan() -> None:
    inbox: asyncio.Queue[dict] = asyncio.Queue()
    await inbox.put({"type": "lifespan.startup"})

    async def send(message: dict) -> None:
        if message["type"] == "lifespan.startup.failed":
            raise SystemExit(message.get("message", "startup failed"))
        if message["type"] == "lifespan.startup.complete":
            await inbox.put({"type": "lifespan.shutdown"})

    await app({"type": "lifespan", "asgi": {"version": "3.0"}, "state": {}}, inbox.get, send)


if __name__ == "__main__":
    asyncio.run(_lifespan())
    print("stylesheet compiled into .bretzel/css/")
