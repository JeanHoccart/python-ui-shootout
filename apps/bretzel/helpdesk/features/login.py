"""The sign-in page — the only public route.

Bretzel carries the signed cookie (``auth.login``); the app owns the
proof: the password is checked by SHA-256 against ``users``.
"""

from __future__ import annotations

import hashlib
import hmac

from bretzel import page, redirect, refreshable, ui
from bretzel.server import auth
from bretzel.state import PageState, field

from helpdesk.core import db

LOGIN_PATH = "/login"


class Credentials(PageState):
    username: str = field(default="")
    password: str = field(default="")
    error: str = field(default="")


def sign_in(form: Credentials) -> None:
    user = db.user_by_username(form.username.strip())
    digest = hashlib.sha256(form.password.encode()).hexdigest()
    form.password = ""
    if user is None or not hmac.compare_digest(digest, user["password_sha256"]):
        form.error = "Invalid username or password"
        return
    form.error = ""
    auth.login(str(user["id"]))
    redirect("/tickets")


def sign_out() -> None:
    auth.logout()
    redirect(LOGIN_PATH)


@refreshable
def sign_in_form() -> None:
    form = Credentials()
    with ui.form(on_submit=sign_in), ui.vstack(gap="md"):
        with ui.form_field(label="Username"):
            ui.input(value=form.username, icon_left="user", autocomplete="username")
        with ui.form_field(label="Password"):
            ui.input(value=form.password, type="password", icon_left="lock",
                     autocomplete="current-password")
        if form.error:
            ui.alert(form.error, color="error", icon="triangle-alert", role="alert")
        ui.button("Sign in", type="submit", color="primary", icon_left="log-in",
                  classes="w-full")


@page(LOGIN_PATH, title="Sign in · Helpdesk")
def login_page() -> None:
    with ui.viewport(), ui.pane(align="center", justify="center", padding="md"):
        with ui.vstack(gap="lg", classes="w-full max-w-sm"):
            with ui.hstack(gap="sm", align="center", justify="center"):
                ui.icon("life-buoy", color="primary", size="lg")
                ui.heading("Helpdesk", level=1, size="xl")
            with ui.card(padding="lg"):
                sign_in_form()
            ui.text("Demo accounts: admin, agent, carol, dave — the password is the username.",
                    size="xs", color="muted", align="center")
