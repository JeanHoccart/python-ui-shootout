"""Sign-in and sign-out, the SSE stream, the live sidebar."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse, StreamingResponse

from .. import tickets as T
from ..auth import User, check_password, current_user
from ..db import get_db
from ..live import broker, stream
from .common import render

router = APIRouter()


@router.get("/")
def root() -> RedirectResponse:
    return RedirectResponse("/tickets", status_code=303)


@router.get("/login")
def login_page(request: Request):
    if request.session.get("uid"):
        return RedirectResponse("/tickets", status_code=303)
    return render(request, "login.html")


@router.post("/login")
def login(request: Request, username: str = Form(""), password: str = Form(""),
          db: sqlite3.Connection = Depends(get_db)):
    user = check_password(db, username, password)
    if user is None:
        return render(request, "login.html", status_code=401, username=username,
                      error="Invalid username or password")
    request.session.clear()
    request.session["uid"] = user.id
    return RedirectResponse("/tickets", status_code=303)


@router.post("/logout")
def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@router.get("/events")
async def events(_: User = Depends(current_user)) -> StreamingResponse:
    return StreamingResponse(stream(broker.subscribe()), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.get("/partials/nav")
def nav(request: Request, active: str = "all", user: User = Depends(current_user),
        db: sqlite3.Connection = Depends(get_db)):
    return render(request, "partials/nav.html", active=active, view_counts=T.view_counts(db, user.id))
