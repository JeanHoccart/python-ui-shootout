"""Who is signed in — read from Bretzel's auth cookie, resolved in the DB."""

from __future__ import annotations

from bretzel.server import auth

from helpdesk.core import db


def me() -> dict:
    """The signed-in user (the guard guarantees there is one)."""
    uid = auth.user_id()
    user = db.user(int(uid)) if uid and uid.isdigit() else None
    return user or {"id": 0, "username": "", "display_name": "", "role": "agent"}


def is_admin() -> bool:
    return me()["role"] == "admin"
