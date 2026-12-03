"""ASGI entry point: the Streamlit app plus what a Streamlit script cannot do.

* /login and /logout: a plain HTML sign-in form that sets an HttpOnly session
  cookie. Streamlit has no API to set cookies or redirect, st.login only speaks
  OIDC, and the referee looks the password field up by label, which also
  matches the "Show password" toggle st.text_input(type="password") always adds.
* SessionMiddleware sends anonymous page loads to /login.
* /files/attachments/{id} streams an attachment from SQLite with its original
  name and content type, so BLOBs are never held in session memory.
"""

from __future__ import annotations

import html
from pathlib import Path
from urllib.parse import quote

import altair  # noqa: F401  (imported once at start-up so the first dashboard view is not slow)
import pandas  # noqa: F401
import streamlit as st
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

from helpdesk import auth, db

LOGIN_HTML = (Path(__file__).parent / "helpdesk" / "login.html").read_text()

# Path segments that are not app pages (Streamlit assets, websocket, health, our routes).
# The frontend probes them under the page path too (e.g. /tickets/_stcore/health).
NOT_PAGES = {"_stcore", "static", "media", "component", "app", "files", "login", "logout"}


def is_page(path: str) -> bool:
    parts = [p for p in path.split("/") if p]
    return not (set(parts) & NOT_PAGES or (parts and "." in parts[-1]))


class SessionMiddleware:
    """Anonymous visitors asking for an app page are sent to the sign-in form."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and is_page(scope["path"]):
            request = Request(scope)
            if auth.user_id(request.cookies.get(auth.COOKIE)) is None:
                return await RedirectResponse("/login", status_code=302)(scope, receive, send)
            if scope["path"] in ("", "/"):
                return await RedirectResponse("/tickets", status_code=302)(scope, receive, send)
        return await self.app(scope, receive, send)


def login_page(error: str = "", username: str = "", status: int = 200) -> HTMLResponse:
    box = f'<p class="error" role="alert">{html.escape(error)}</p>' if error else ""
    body = LOGIN_HTML.replace("{error}", box).replace("{username}", html.escape(username))
    return HTMLResponse(body, status_code=status)


async def login(request: Request) -> Response:
    if request.method == "GET":
        if auth.user_id(request.cookies.get(auth.COOKIE)) is not None:
            return RedirectResponse("/tickets", status_code=302)
        return login_page()
    form = await request.form()
    username, password = str(form.get("username", "")), str(form.get("password", ""))
    user = db.check_password(username, password)
    if user is None:
        return login_page("Invalid username or password", username, status=401)
    auth.sign_out(request.cookies.get(auth.COOKIE))
    response = RedirectResponse("/tickets", status_code=303)
    response.set_cookie(auth.COOKIE, auth.sign_in(user.id), httponly=True, samesite="lax", path="/")
    return response


async def logout(request: Request) -> Response:
    auth.sign_out(request.cookies.get(auth.COOKIE))
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(auth.COOKIE, path="/")
    return response


async def download_attachment(request: Request) -> Response:
    if auth.user_id(request.cookies.get(auth.COOKIE)) is None:
        return PlainTextResponse("Sign in first", status_code=401)
    row = db.attachment(request.path_params["att_id"])
    if row is None:
        return PlainTextResponse("Not found", status_code=404)
    return Response(row["data"], media_type=row["content_type"], headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(row['filename'])}"})


app = st.App(
    "streamlit_app.py",
    routes=[
        Route("/login", login, methods=["GET", "POST"]),
        Route("/logout", logout, methods=["GET", "POST"]),
        Route("/files/attachments/{att_id:int}", download_attachment),
    ],
    middleware=[Middleware(SessionMiddleware)],
)
