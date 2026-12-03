"""Sign-in: signed, HttpOnly cookie session (Starlette's SessionMiddleware)."""

from __future__ import annotations

import hashlib
import hmac
import sqlite3
from dataclasses import dataclass

from fastapi import Depends, Request

from .db import get_db


class LoginRequired(Exception):
    """Raised by `current_user`; turned into a redirect to /login in main.py."""


@dataclass(frozen=True)
class User:
    id: int
    username: str
    display_name: str
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def check_password(conn: sqlite3.Connection, username: str, password: str) -> User | None:
    row = conn.execute("SELECT id, username, display_name, role, password_sha256 FROM users"
                       " WHERE username = ?", (username.strip(),)).fetchone()
    digest = hashlib.sha256(password.encode()).hexdigest()
    if row is None or not hmac.compare_digest(digest, row["password_sha256"]):
        return None
    return User(row["id"], row["username"], row["display_name"], row["role"])


def current_user(request: Request, db: sqlite3.Connection = Depends(get_db)) -> User:
    uid = request.session.get("uid")
    row = uid and db.execute("SELECT id, username, display_name, role FROM users WHERE id = ?",
                             (uid,)).fetchone()
    if not row:
        raise LoginRequired
    return User(row["id"], row["username"], row["display_name"], row["role"])
