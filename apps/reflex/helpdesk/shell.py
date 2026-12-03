"""The signed-in frame: sidebar, top bar, new-ticket dialog and keyboard shortcuts."""

from __future__ import annotations

from collections.abc import Callable

import reflex as rx
from reflex_base.style import set_color_mode

from . import ui
from .new_ticket import new_ticket_dialog
from .state import AppState, NewTicketState

NARROW = "@media (max-width: 767px)"
WIDE = "@media (min-width: 768px)"

VIEWS = [
    ("all", "All tickets", "inbox", "/tickets"),
    ("mine", "My tickets", "user-round", "/tickets?view=mine"),
    ("unassigned", "Unassigned", "circle-dashed", "/tickets?view=unassigned"),
    ("urgent", "Urgent", "flame", "/tickets?view=urgent"),
]
PAGES = [
    ("board", "Board", "square-kanban", "/board"),
    ("dashboard", "Dashboard", "chart-column", "/dashboard"),
]


def nav_link(key: str, label: str, icon: str, href: str, counted: bool) -> rx.Component:
    active = AppState.active_nav == key
    count = AppState.view_labels[key]
    return rx.link(
        rx.icon(icon, size=17),
        rx.text(label, size="2", weight="medium", flex="1"),
        rx.cond(AppState.counts_loaded,
                rx.text(count, size="1", weight="medium", color_scheme="gray",
                        class_name="tabular"),
                rx.skeleton(width="28px", height="12px")) if counted else rx.fragment(),
        href=href,
        aria_label=rx.cond(AppState.counts_loaded, f"{label} " + count, label) if counted else label,
        aria_current=rx.cond(active, "page", "false"),
        underline="none",
        display="flex", align_items="center", gap="10px",
        padding="7px 10px", border_radius="var(--radius-3)",
        color=rx.cond(active, rx.color("accent", 11), rx.color("gray", 12)),
        background=rx.cond(active, rx.color("accent", 3), "transparent"),
        _hover={"background": rx.cond(active, rx.color("accent", 4), rx.color("gray", 3))},
    )


def sidebar() -> rx.Component:
    return rx.el.nav(
        rx.hstack(
            rx.center(rx.icon("life-buoy", size=18), width="30px", height="30px",
                      border_radius="var(--radius-3)", background=rx.color("accent", 9),
                      color="white"),
            rx.heading("Helpdesk", size="4", weight="bold"),
            align="center", spacing="2", padding="4px 6px 18px",
        ),
        rx.text("Views", size="1", weight="medium", color_scheme="gray", padding="0 10px 4px"),
        *[nav_link(key, label, icon, href, True) for key, label, icon, href in VIEWS],
        rx.text("Workspace", size="1", weight="medium", color_scheme="gray",
                padding="18px 10px 4px"),
        *[nav_link(key, label, icon, href, False) for key, label, icon, href in PAGES],
        aria_label="Main",
        display="flex", flex_direction="column", gap="2px",
        padding="16px 12px", background=rx.color("gray", 2),
        border_right=f"1px solid {rx.color('gray', 5)}",
        overflow_y="auto",
        style={NARROW: {
            "display": rx.cond(AppState.menu_open, "flex", "none"),
            "position": "fixed", "inset": "0 auto 0 0", "width": "272px", "z_index": "40",
            "box_shadow": "var(--shadow-5)",
        }},
    )


def search_box() -> rx.Component:
    return rx.debounce_input(
        rx.input(
            rx.input.slot(rx.icon("search", size=16)),
            rx.input.slot(rx.badge("Ctrl K", variant="outline", color_scheme="gray"), display=["none", "none", "flex"]),
            id="search",
            value=AppState.search,
            on_change=AppState.set_search,
            placeholder="Search subject or customer…",
            aria_label="Search",
            type="search",
            size="2",
            width="100%",
            max_width="420px",
        ),
        debounce_timeout=250,
    )


def theme_menu() -> rx.Component:
    return rx.menu.root(
        rx.menu.trigger(
            rx.icon_button(rx.color_mode.icon(), variant="ghost", color_scheme="gray",
                           aria_label="Theme", title="Theme"),
        ),
        rx.menu.content(
            rx.menu.item(rx.icon("sun", size=14), "Light", on_select=set_color_mode("light")),
            rx.menu.item(rx.icon("moon", size=14), "Dark", on_select=set_color_mode("dark")),
            rx.menu.item(rx.icon("monitor", size=14), "System",
                         on_select=set_color_mode("system")),
            align="end",
        ),
    )


def user_menu() -> rx.Component:
    return rx.menu.root(
        rx.menu.trigger(
            rx.button(
                rx.avatar(fallback=AppState.initials, size="1", radius="full", variant="solid"),
                rx.text(AppState.display_name, size="2", display=["none", "none", "inline"]),
                rx.icon("chevron-down", size=14),
                variant="ghost", color_scheme="gray", aria_label=AppState.display_name,
            ),
        ),
        rx.menu.content(
            rx.box(rx.text(AppState.display_name, size="2", weight="medium"),
                   rx.text(AppState.username, " · ", AppState.role, size="1", color_scheme="gray"),
                   padding="4px 12px 6px"),
            rx.menu.separator(),
            rx.menu.item(rx.icon("log-out", size=14), "Sign out", on_select=AppState.logout),
            align="end",
        ),
    )


def topbar() -> rx.Component:
    return rx.hstack(
        rx.icon_button(rx.icon("menu", size=18), variant="ghost", color_scheme="gray",
                       aria_label="Menu", on_click=AppState.toggle_menu,
                       display=["inline-flex", "inline-flex", "none"]),
        rx.box(search_box(), flex="1", min_width="0"),
        rx.button(rx.icon("plus", size=16), rx.text("New ticket", display=["none", "inline"]),
                  on_click=NewTicketState.open_dialog,
                  aria_label="New ticket"),
        theme_menu(),
        user_menu(),
        align="center", spacing="3", padding="10px 16px", height="56px",
        border_bottom=f"1px solid {rx.color('gray', 5)}",
        background=rx.color("gray", 1),
    )


def loading_screen() -> rx.Component:
    return rx.center(rx.spinner(size="3"), height="100dvh")


def shell(content: Callable[[], rx.Component]) -> rx.Component:
    """Wrap a page in the app frame, once the user is known to be signed in."""
    return rx.cond(
        AppState.user_id != 0,
        rx.box(
            ui.KeyboardShortcuts.create(),
            sidebar(),
            rx.cond(AppState.menu_open,
                    rx.box(on_click=AppState.close_menu, position="fixed", inset="0",
                           z_index="30", background=rx.color("black", 8, alpha=True),
                           display=["block", "block", "none"])),
            rx.flex(
                topbar(),
                rx.box(content(), flex="1", min_height="0", position="relative"),
                direction="column", min_width="0", height="100dvh",
            ),
            new_ticket_dialog(),
            on_mount=AppState.watch_changes,
            display="grid",
            grid_template_columns=["minmax(0, 1fr)", "minmax(0, 1fr)", "232px minmax(0, 1fr)"],
            height="100dvh", overflow="hidden",
            background=rx.color("gray", 1),
        ),
        loading_screen(),
    )
