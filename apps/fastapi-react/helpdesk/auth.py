"""Sign-in with a signed, HttpOnly session cookie (Starlette's SessionMiddleware)."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from .db import Db
from .schemas import LoginIn, User

router = APIRouter(prefix="/api", tags=["auth"])


def session_secret() -> str:
    """A secret kept next to the app so sessions survive restarts."""
    if env := os.environ.get("HELPDESK_SECRET"):
        return env
    path = Path(__file__).resolve().parent.parent / ".data" / "session.key"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48))
        path.chmod(0o600)
    return path.read_text().strip()


def session_user_id(request: Request) -> int:
    uid = request.session.get("uid")
    if not isinstance(uid, int):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return uid


def current_user(db: Db, uid: Annotated[int, Depends(session_user_id)]) -> User:
    row = db.execute("SELECT id, username, display_name, role FROM users WHERE id = ?", (uid,)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return User(**dict(row))


CurrentUser = Annotated[User, Depends(current_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admins can do this")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


@router.post("/login")
def login(body: LoginIn, request: Request, db: Db) -> User:
    row = db.execute("SELECT id, username, display_name, role, password_sha256 FROM users WHERE username = ?",
                     (body.username.strip(),)).fetchone()
    digest = hashlib.sha256(body.password.encode()).hexdigest()
    if row is None or not hmac.compare_digest(digest, row["password_sha256"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")
    request.session.clear()
    request.session["uid"] = row["id"]
    return User(id=row["id"], username=row["username"], display_name=row["display_name"], role=row["role"])


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request) -> None:
    request.session.clear()


@router.get("/me")
def me(user: CurrentUser) -> User:
    return user
