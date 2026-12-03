"""The sign-in page (SPEC section 3)."""

from __future__ import annotations

import reflex as rx

from .state import AppState


def login_page() -> rx.Component:
    return rx.center(
        rx.card(
            rx.form(
                rx.vstack(
                    rx.center(rx.icon("life-buoy", size=22), width="40px", height="40px",
                              border_radius="var(--radius-3)", background=rx.color("accent", 9),
                              color="white"),
                    rx.vstack(
                        rx.heading("Sign in to Helpdesk", size="5", as_="h1"),
                        rx.text("Use your support team account.", size="2", color_scheme="gray"),
                        spacing="1",
                    ),
                    rx.cond(
                        AppState.login_error != "",
                        rx.callout(AppState.login_error, icon="circle-alert", color_scheme="red",
                                   size="1", width="100%", role="alert"),
                    ),
                    rx.vstack(
                        rx.el.label("Username", html_for="username", font_size="var(--font-size-2)",
                                    font_weight="500"),
                        rx.input(id="username", name="username", auto_complete=True,
                                 auto_focus=True, size="3", width="100%"),
                        spacing="1", width="100%",
                    ),
                    rx.vstack(
                        rx.el.label("Password", html_for="password", font_size="var(--font-size-2)",
                                    font_weight="500"),
                        rx.input(id="password", name="password", type="password",
                                 size="3", width="100%"),
                        spacing="1", width="100%",
                    ),
                    rx.button("Sign in", type="submit", size="3", width="100%"),
                    spacing="4", width="100%",
                ),
                on_submit=AppState.login,
                reset_on_submit=False,
            ),
            size="4", width="100%", max_width="400px",
        ),
        min_height="100dvh", padding="16px", background=rx.color("gray", 2),
    )
