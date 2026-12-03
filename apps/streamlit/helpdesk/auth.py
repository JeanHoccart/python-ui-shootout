"""Server-side sessions keyed by an HttpOnly cookie.

Streamlit cannot set a cookie from a script (st.login is OIDC only), so the
sign-in form and sign-out are two small Starlette routes on st.App (see
asgi_app.py). The Streamlit script reads the cookie with st.context.cookies.
"""

from __future__ import annotations

import secrets
import threading

COOKIE = "helpdesk_sid"

_lock = threading.Lock()
_sessions: dict[str, int] = {}  # session id -> user id (process memory)


def user_id(sid: str | None) -> int | None:
    if not sid:
        return None
    with _lock:
        return _sessions.get(sid)


def sign_in(uid: int) -> str:
    """Start a session for a user; returns a fresh session id for the cookie."""
    sid = secrets.token_urlsafe(32)
    with _lock:
        _sessions[sid] = uid
    return sid


def sign_out(sid: str | None) -> None:
    with _lock:
        _sessions.pop(sid or "", None)
