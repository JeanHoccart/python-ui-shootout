"""Shared FT components: icons, pills, avatars, times, toasts and the app shell."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from fasthtml.common import *
from fasthtml.svg import Svg, Use

from . import db

STATUS_LABEL = {s: s.capitalize() for s in db.STATUSES}
PRIORITY_LABEL = {p: p.capitalize() for p in db.PRIORITIES}


def Icon(name: str, cls: str = "", **kw):
    """A Lucide icon from the bundled sprite (static/icons.svg)."""
    return Svg(Use(href=f"/icons.svg#{name}"), cls=f"icon {cls}".strip(), aria_hidden="true", **kw)


def StatusPill(status: str):
    return Span(STATUS_LABEL[status], cls=f"pill s-{status}")


def PriorityPill(priority: str):
    return Span(PRIORITY_LABEL[priority], cls=f"pill p-{priority}")


def initials(name: str) -> str:
    return "".join(w[0] for w in name.split()[:2]).upper()


def Avatar(name: str | None, size: str = ""):
    if not name:
        return Span(Icon("circle-dashed"), cls=f"avatar empty {size}".strip(), aria_hidden="true")
    hue = sum(map(ord, name)) * 47 % 360
    return Span(initials(name), cls=f"avatar {size}".strip(), style=f"--hue:{hue}", aria_hidden="true")


def Person(name: str | None):
    return Span(Avatar(name), Span(name or "Unassigned", cls=None if name else "muted"), cls="person")


def parse_ts(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def relative(ts: str, now: datetime | None = None) -> str:
    """SPEC 2: just now, 5 min ago, 3 h ago, yesterday, Oct 3, Oct 3, 2025."""
    now = now or datetime.now(UTC)
    dt = parse_ts(ts)
    secs = (now - dt).total_seconds()
    if secs < 60:
        return "just now"
    if secs < 3600:
        return f"{int(secs // 60)} min ago"
    if secs < 86400:
        return f"{int(secs // 3600)} h ago"
    if dt.date() == (now - timedelta(days=1)).date():
        return "yesterday"
    label = f"{dt:%b} {dt.day}"
    return label if dt.year == now.year else f"{label}, {dt.year}"


def RelTime(ts: str):
    return Time(relative(ts), datetime=ts, title=parse_ts(ts).strftime("%Y-%m-%d %H:%M:%S UTC"))


def Highlight(text: str, needle: str):
    """Wrap case-insensitive matches of the search in <mark>."""
    if not needle:
        return text
    parts = re.split(f"({re.escape(needle)})", text, flags=re.IGNORECASE)
    return tuple(Mark(p) if i % 2 else p for i, p in enumerate(parts) if p)


def Toast(*content, kind: str = "success", timeout: int = 5):
    """A notification; it removes itself when its CSS exit animation ends."""
    return Div(Icon("circle-check-big" if kind == "success" else "trash-2"), Div(*content, cls="toast-body"),
               cls=f"toast {kind}", style=f"--toast-life:{timeout}s",
               hx_on_animationend="if (event.animationName == 'toast-out') this.remove()")


def OobToast(*content, **kw):
    """A toast added to #toasts from any htmx response."""
    return Div(Toast(*content, **kw), hx_swap_oob="beforeend:#toasts")


# ── shell ─────────────────────────────────────────────────────────────────

NAV_ICONS = {"all": "inbox", "mine": "user-round", "unassigned": "circle-dashed", "urgent": "flame"}


def Sidebar(me: int, active: str):
    counts = db.view_counts(me)
    views = [Li(A(Icon(NAV_ICONS[v]), Span(label, cls="label"), " ", Span(f"{counts[v]:,}", cls="count"),
                  href=db.ListState(view=v).url(), aria_current="page" if active == v else None))
             for v, (label, _) in db.VIEWS.items()]
    pages = [Li(A(Icon(icon), Span(label, cls="label"), href=href, aria_current="page" if active == key else None))
             for key, label, icon, href in (("board", "Board", "square-kanban", "/board"),
                                            ("dashboard", "Dashboard", "layout-dashboard", "/dashboard"))]
    return (Ul(*views, cls="views"), Small("Workspace", cls="nav-heading"), Ul(*pages))


def SearchInput(state: db.ListState, oob: bool = False):
    """The top-bar search; applied as the user types on the list and the board."""
    live = {"tickets": "/tickets/results", "board": "/board/columns"}.get(state.page)
    attrs = dict(hx_get=live, hx_trigger="input changed delay:250ms, search", hx_target=(
        "#results" if state.page == "tickets" else "#board"), hx_include="#filters",
        hx_indicator="#loading", form="filters") if live else {}
    return Input(type="search", id="search", name="q", value=state.q, placeholder="Search tickets…",
                 aria_label="Search", autocomplete="off", hx_swap_oob="true" if oob else None, **attrs)


def SearchBox(state: db.ListState):
    live = state.page in ("tickets", "board")
    return Form(Icon("search"), SearchInput(state), Kbd("Ctrl K", cls="hint", aria_hidden="true"),
                action="/tickets", method="get", role="search", cls="search",
                onsubmit="return false" if live else None)


def UserMenu(user):
    return Details(
        Summary(Avatar(user["display_name"]), Span(user["display_name"], cls="label"),
                role="button", aria_haspopup="menu", aria_label=user["display_name"], cls="user-button"),
        Ul(Li(Small(user["role"].capitalize(), cls="muted")),
           Li(Form(Button(Icon("log-out"), "Sign out", type="submit", role="menuitem", cls="menu-item"),
                   method="post", action="/logout")),
           role="menu", dir="rtl"),
        cls="dropdown user-menu")


def TopBar(user, state: db.ListState):
    return Header(
        Button(Icon("menu"), aria_label="Menu", aria_controls="sidebar", aria_expanded="false",
               cls="menu-button secondary outline", onclick="toggleNav(this)"),
        SearchBox(state),
        Div(cls="spacer"),
        Button(Icon("plus"), Span("New ticket", cls="label"), hx_get="/tickets/new", hx_target="#modal",
               hx_include="#filters", cls="new-ticket", aria_label="New ticket"),
        Button(Icon("sun", cls="light-only"), Icon("moon", cls="dark-only"), aria_label="Toggle theme",
               title="Toggle theme", cls="theme-toggle secondary outline", onclick="toggleTheme()"),
        UserMenu(user),
        cls="topbar")


def EmptyPanel():
    return Div(id="panel", cls="panel-slot")


def Shell(user, state: db.ListState, *content, active: str, panel=None, flash=None):
    """Every signed-in page: sidebar, top bar, page content, panel slot, toasts and the SSE stream."""
    return (Title(f"Helpdesk · {db.VIEWS.get(active, (active.capitalize(),))[0]}"),
            Div(Aside(A(Icon("life-buoy"), Span("Helpdesk"), href="/tickets", cls="brand"),
                      Nav(*Sidebar(user["id"], active), id="sidebar-nav", aria_label="Views",
                          hx_get=f"/nav?active={active}", hx_trigger="sse:changed delay:150ms", hx_disinherit="*"),
                      id="sidebar", cls="sidebar"),
                Div(cls="scrim", onclick="toggleNav()"),
                Div(TopBar(user, state),
                    Div(Main(*content, cls="content", id="content"), panel or EmptyPanel(), cls=f"workspace on-{state.page}"),
                    cls="main"),
                cls="app", hx_ext="sse", sse_connect="/events"),
            Div(Div(id="loading-bar"), id="loading", cls="loading", aria_hidden="true"),
            Div(Toast(flash) if flash else None, id="toasts", aria_live="polite", cls="toasts"),
            Div(id="modal"))
