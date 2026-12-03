"""The frame of every signed-in page: sidebar, top bar, outlet.

``ui.viewport`` + ``ui.pane``: the sidebar and the top bar stay put, the
content scrolls. On a phone (``Screen().is_mobile``) the sidebar becomes
an overlay opened by the **Menu** button.
"""

from __future__ import annotations

from bretzel import Screen, layout, refreshable, ui
from bretzel.state import ClientExpression
from bretzel.theme import ColorScheme

from helpdesk.core import db
from helpdesk.core.domain import USER_COLOR, VIEWS, view_path
from helpdesk.features.login import sign_out
from helpdesk.features.new_ticket import new_ticket_dialog, open_new_ticket
from helpdesk.features.panel import undo_toast
from helpdesk.features.session import me
from helpdesk.features.state import Rev, Search
from helpdesk.features.tickets_logic import set_search


@refreshable
def view_links() -> None:
    """The four views with their live counts, then Board and Dashboard."""
    Rev().n  # every write bumps it: this zone follows the database
    counts = db.view_counts(me()["id"])
    with ui.sidebar_section(label="Views"):
        for key, label, icon in VIEWS:
            # The rail mode names an item by its label alone; here the count
            # is part of what the link says ("My tickets 666").
            badge = ui.badge(f"{counts[key]:,}", size="xs", variant="soft",
                             color="red" if key == "urgent" and counts[key] else "gray",
                             classes="tabular-nums")
            ui.sidebar_item(label, icon=icon, href=view_path(key), badge=badge,
                            attrs={"aria-label": f"{label} {counts[key]:,}"},
                            # The default highlight is a path PREFIX match, so
                            # /tickets would light up on /tickets/mine too.
                            active=ClientExpression(f"current_path === '{view_path(key)}'"))
    with ui.sidebar_section(label="Workspace"):
        ui.sidebar_item("Board", icon="square-kanban", href="/board")
        ui.sidebar_item("Dashboard", icon="chart-column", href="/dashboard")


def user_menu(mobile: bool) -> None:
    user = me()
    face = ui.avatar(name=user["display_name"], size="xs",
                     color=USER_COLOR.get(user["id"], "gray"))
    if mobile:
        # The avatar alone, still named by the user's display name.
        trigger = ui.button(face, variant="ghost", size="sm",
                            attrs={"aria-label": user["display_name"]})
    else:
        trigger = ui.button(user["display_name"], variant="ghost", size="sm",
                            icon_right="chevron-down", icon_left=face)
    with ui.dropdown(trigger=trigger, align="end"):
        ui.dropdown_item(label="Light theme", icon_left="sun", on_click=ColorScheme.set("light"))
        ui.dropdown_item(label="Dark theme", icon_left="moon", on_click=ColorScheme.set("dark"))
        ui.dropdown_item(label="System theme", icon_left="monitor",
                         on_click=ColorScheme.set("system"))
        ui.dropdown_item(label="Sign out", icon_left="log-out", color="error", on_click=sign_out)


#: The two page-wide shortcuts. Bretzel has no global-shortcut helper, so
#: one listener is registered once, by hand:
#: - Ctrl+K / ⌘K focuses the search box from anywhere;
#: - Escape closes the ticket panel, unless a dialog or menu takes it.
SHORTCUTS = (
    "window.__hdKeys || (window.__hdKeys = true, window.addEventListener('keydown', e => {"
    " if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {"
    "  const box = document.querySelector('#search input, input#search');"
    "  if (box) { e.preventDefault(); box.focus(); box.select(); } }"
    " else if (e.key === 'Escape' && !e.defaultPrevented && ![...document.querySelectorAll("
    "  '[role=dialog], [role=listbox], [role=menu]')].some(el => el.checkVisibility("
    "  { visibilityProperty: true, opacityProperty: true }))) {"
    "  const close = document.querySelector('[aria-label=\"Close panel\"]');"
    "  if (close) close.click(); } }))")


def top_bar(sidebar: object, mobile: bool) -> None:
    with ui.hstack(gap="sm", align="center",
                   classes="sticky top-0 z-20 h-14 shrink-0 bg-background px-4 "
                           "border-b border-text/10"):
        if mobile:
            ui.sidebar_trigger(sidebar, icon="menu")
        ui.input(value=Search().q, type="search", placeholder="Search subject or customer…",
                 icon_left="search", on_input=set_search, debounce=250, size="sm",
                 suffix=None if mobile else "Ctrl K",
                 attrs={"aria-label": "Search", "id": "search", "bz-init": SHORTCUTS},
                 classes="flex-1 max-w-lg min-w-0")
        with ui.hstack(gap="xs", align="center", classes="ml-auto shrink-0"):
            if mobile:
                ui.icon_button("plus", color="primary", variant="solid", size="sm",
                               on_click=open_new_ticket(), attrs={"aria-label": "New ticket"})
            else:
                ui.button("New ticket", color="primary", size="sm", icon_left="plus",
                          on_click=open_new_ticket())
            ui.icon_button("sun-moon", variant="ghost", size="sm", color="muted",
                           on_click=ColorScheme.toggle(), attrs={"aria-label": "Toggle theme"},
                           tooltip="Light or dark theme")
            user_menu(mobile)


@layout
def shell() -> None:
    mobile = Screen().is_mobile
    with ui.viewport():
        sidebar = ui.sidebar(collapsible="overlay" if mobile else "rail", open=not mobile)
        with sidebar:
            ui.sidebar_title("Helpdesk", icon=ui.icon("life-buoy", color="primary"),
                             href="/tickets")
            view_links()
        with ui.pane(gap="none", classes="scroll-pt-16"):
            top_bar(sidebar, mobile)
            ui.outlet()
    new_ticket_dialog()
    undo_toast()
