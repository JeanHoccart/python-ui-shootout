"""The ASGI app: the JSON API under /api and the built React app for every other path."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from . import auth, insights, live, tickets

DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    watcher = asyncio.create_task(live.hub.watch())
    yield
    watcher.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await watcher


app = FastAPI(title="Helpdesk", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json",
              redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(SessionMiddleware, secret_key=auth.session_secret(), session_cookie="helpdesk_session",
                   same_site="lax", max_age=14 * 24 * 3600)

for module in (auth, tickets, insights, live):
    app.include_router(module.router)

if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.middleware("http")
async def cache_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
    response: Response = await call_next(request)
    if request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"  # hashed file names
    return response


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str, request: Request) -> Response:
    """Client-side routes get index.html; anonymous visitors are sent to /login first."""
    if path.startswith("api/"):
        raise HTTPException(404, "Not found")
    static = (DIST / path).resolve()
    if path and static.is_file() and static.is_relative_to(DIST):
        return FileResponse(static)
    signed_in = isinstance(request.session.get("uid"), int)
    if not signed_in and path != "login":
        return RedirectResponse("/login", status_code=303)
    if signed_in and path in ("", "login"):
        return RedirectResponse("/tickets", status_code=303)
    index = DIST / "index.html"
    if not index.exists():
        return Response("Frontend not built: run ./build.sh", status_code=503, media_type="text/plain")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
