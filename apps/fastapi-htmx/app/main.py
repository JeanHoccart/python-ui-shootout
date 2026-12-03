"""The Helpdesk: FastAPI + Jinja2 templates + htmx. Entry point: `app.main:app`."""

from __future__ import annotations

import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .auth import LoginRequired
from .live import broker
from .routes import board, dashboard, export, pages, panel, session

ROOT = Path(__file__).parent


def session_secret() -> str:
    """HELPDESK_SECRET, or a random key kept next to the database across restarts."""
    if secret := os.environ.get("HELPDESK_SECRET"):
        return secret
    path = ROOT.parent / ".data" / "session-secret"
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48))
        path.chmod(0o600)
    return path.read_text().strip()


@asynccontextmanager
async def lifespan(_: FastAPI):
    broker.start()
    yield
    await broker.stop()


app = FastAPI(title="Helpdesk", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=session_secret(), session_cookie="helpdesk_session",
                   max_age=14 * 24 * 3600, same_site="lax", https_only=False)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

for module in (session, pages, panel, board, dashboard, export):
    app.include_router(module.router)


@app.exception_handler(LoginRequired)
async def login_required(request: Request, _: LoginRequired) -> Response:
    if request.headers.get("HX-Request"):
        return Response(status_code=204, headers={"HX-Redirect": "/login"})
    if request.url.path == "/events":
        return Response(status_code=401)
    return RedirectResponse("/login", status_code=303)


@app.middleware("http")
async def no_store(request: Request, call_next):
    """Pages and fragments depend on the session and on HX-Request: never cache them."""
    response = await call_next(request)
    if not request.url.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers["Vary"] = "HX-Request, Cookie"
    return response
