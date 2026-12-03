"""Sign-in with Flask-Login, plus the Flask routes that sit next to Dash."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
from urllib.parse import urlparse

from flask import Flask, abort, redirect, request, send_file
from flask_login import LoginManager, UserMixin, current_user, login_required, logout_user

from . import db

# Callbacks an anonymous visitor may run: the sign-in form and the page router.
PUBLIC_OUTPUT_PREFIXES = ("login-", "_pages_", "rendered-page")
PUBLIC_PATH_PREFIXES = ("/login", "/_dash-", "/assets/", "/_favicon", "/_reload-hash")


class User(UserMixin):
    def __init__(self, row: dict):
        self.id = row["id"]
        self.username = row["username"]
        self.display_name = row["display_name"]
        self.role = row["role"]

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def check_password(username: str, password: str) -> User | None:
    row = db.user_by_username((username or "").strip())
    if not row:
        return None
    digest = hashlib.sha256((password or "").encode()).hexdigest()
    return User(row) if hmac.compare_digest(digest, row["password_sha256"]) else None


def safe_next(target: str | None) -> str:
    parsed = urlparse(target or "")
    if parsed.scheme or parsed.netloc or not (target or "").startswith("/") or target.startswith("/login"):
        return "/tickets/all"
    return target


def _outputs_are_public(payload: dict) -> bool:
    outputs = payload.get("outputs") or []
    if isinstance(outputs, dict):
        outputs = [outputs]
    ids = []
    for out in outputs:
        oid = out.get("id") if isinstance(out, dict) else None
        ids.append(json.dumps(oid) if isinstance(oid, dict) else str(oid))
    return bool(ids) and all(i.startswith(PUBLIC_OUTPUT_PREFIXES) for i in ids)


def init(server: Flask) -> None:
    manager = LoginManager(server)

    @manager.user_loader
    def load_user(user_id: str) -> User | None:
        row = db.user_by_id(int(user_id)) if user_id.isdigit() else None
        return User(row) if row else None

    @server.before_request
    def guard():
        path = request.path
        if current_user.is_authenticated:
            if path in ("/", "/tickets", "/tickets/"):
                return redirect("/tickets/all")
            if path.startswith("/login"):
                return redirect("/tickets/all")
            return None
        if path.startswith("/_dash-update-component"):
            if not _outputs_are_public(request.get_json(silent=True) or {}):
                abort(401)
            return None
        if not path.startswith(PUBLIC_PATH_PREFIXES):
            target = request.full_path.rstrip("?")
            return redirect("/login" + ("" if path == "/" else f"?next={target}"))
        return None

    @server.route("/logout")
    def logout():
        logout_user()
        return redirect("/login")

    @server.route("/attachments/<int:aid>")
    @login_required
    def download(aid: int):
        att = db.attachment(aid)
        if not att:
            abort(404)
        return send_file(io.BytesIO(att["data"]), mimetype=att["content_type"], as_attachment=True,
                         download_name=att["filename"])
