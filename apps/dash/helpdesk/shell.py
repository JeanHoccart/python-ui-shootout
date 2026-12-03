"""The app shell: header, sidebar, live-update poll, URL/search sync, notifications."""

from __future__ import annotations

import dash
import dash_mantine_components as dmc
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from . import db, urlstate
from .new_ticket import new_ticket_modal
from .panel import ticket_panel
from .ui import icon

VIEW_ICONS = {"all": "inbox", "mine": "user", "unassigned": "user-question", "urgent": "flame"}
POLL_MS = 1000


def nav_link(label: str, href: str, icon_name: str, id_: dict, count: int | None = None) -> dmc.NavLink:
    extra = {}
    if count is not None:
        extra = {
            "rightSection": dmc.Badge(f"{count:,}", id={"type": "view-count", "view": id_["view"]},
                                      variant="light", color="gray", radius="sm", size="sm",
                                      className="nav-count"),
            "aria-label": f"{label} {count:,}",
        }
    return dmc.NavLink(id=id_, label=label, href=href, leftSection=icon(icon_name), className="nav-link",
                       **extra)


def navbar(me: int) -> dmc.AppShellNavbar:
    counts = db.view_counts(me)
    views = [nav_link(label, f"/tickets/{view}", VIEW_ICONS[view], {"type": "nav", "view": view}, counts[view])
             for view, label in db.VIEWS.items()]
    return dmc.AppShellNavbar(
        p="sm",
        children=[
            dmc.Text("Views", size="xs", fw=700, c="dimmed", tt="uppercase", px="sm", pt="xs", pb=4),
            *views,
            dmc.Divider(my="sm"),
            dmc.Text("Workspace", size="xs", fw=700, c="dimmed", tt="uppercase", px="sm", pb=4),
            nav_link("Board", "/board", "layout-kanban", {"type": "nav", "view": "board"}),
            nav_link("Dashboard", "/dashboard", "chart-bar", {"type": "nav", "view": "dashboard"}),
        ],
    )


def header(user) -> dmc.AppShellHeader:
    search = dmc.TextInput(
        id="search",
        placeholder="Search tickets",
        leftSection=icon("search", 16),
        rightSection=dmc.Kbd("Ctrl K", size="xs", visibleFrom="sm"),
        rightSectionWidth=64,
        debounce=250,
        autoComplete="off",
        className="search",
        **{"aria-label": "Search"},
    )
    user_menu = dmc.Menu(
        position="bottom-end",
        width=200,
        shadow="md",
        children=[
            dmc.MenuTarget(dmc.Button(
                [dmc.Avatar(user.display_name[0] + user.display_name.split()[-1][0], size="sm", radius="xl",
                            color="indigo"),
                 dmc.Text(user.display_name, size="sm", fw=500, visibleFrom="md", ml=8)],
                variant="subtle", color="gray", px=6, rightSection=icon("chevron-down", 14),
                **{"aria-label": user.display_name},
            )),
            dmc.MenuDropdown([
                dmc.MenuLabel(f"Signed in as {user.username}"),
                dmc.MenuItem("Sign out", href="/logout", refresh=True, leftSection=icon("logout", 16)),
            ]),
        ],
    )
    return dmc.AppShellHeader(
        dmc.Group(
            [
                dmc.Burger(id="burger", size="sm", hiddenFrom="sm", **{"aria-label": "Menu"}),
                dmc.Anchor(
                    dmc.Group([dmc.ThemeIcon(icon("lifebuoy", 18), size="md", radius="md", variant="filled"),
                               dmc.Text("Helpdesk", fw=700, size="lg")], gap=8),
                    href="/tickets/all", underline="never", c="inherit", visibleFrom="sm",
                    **{"aria-label": "Helpdesk home"},
                ),
                html.Div(search, className="search-wrap"),
                dmc.Group(
                    [
                        dmc.Button("New ticket", id="new-ticket-btn", leftSection=icon("plus", 16),
                                   visibleFrom="sm"),
                        dmc.ActionIcon(icon("plus", 18), id="new-ticket-btn-mobile", size="lg", hiddenFrom="sm",
                                       **{"aria-label": "New ticket"}),
                        dmc.ColorSchemeToggle(id="theme-toggle", lightIcon=icon("moon", 18), darkIcon=icon("sun", 18),
                                              variant="default", size="lg", **{"aria-label": "Toggle theme"}),
                        user_menu,
                    ],
                    gap=8, wrap="nowrap",
                ),
            ],
            h="100%", px="md", gap="sm", wrap="nowrap", justify="space-between",
        )
    )


def shell(user) -> dmc.AppShell:
    return dmc.AppShell(
        id="appshell",
        header={"height": 60},
        navbar={"width": 240, "breakpoint": "sm", "collapsed": {"mobile": True}},
        padding=0,
        children=[
            dcc.Location(id="url", refresh="callback-nav"),
            dcc.Store(id="version", data=db.fingerprint()),
            dcc.Store(id="me", data=user.id),
            dcc.Interval(id="poll", interval=POLL_MS),
            header(user),
            navbar(user.id),
            dmc.AppShellMain(html.Div([html.Div(dash.page_container, className="page"), ticket_panel(user)],
                                      className="workspace")),
            new_ticket_modal(),
            dmc.NotificationContainer(id="notify", position="bottom-right", autoClose=4000),
            undo_toast(),
        ],
    )


def undo_toast():
    return html.Div(
        id="undo-toast",
        className="undo-toast",
        **{"aria-live": "polite"},
        hidden=True,
        children=[
            dcc.Store(id="undo-data"),
            dcc.Interval(id="undo-timer", interval=10_000, max_intervals=1, disabled=True),
            dmc.Paper(shadow="lg", radius="md", p="sm", withBorder=True, children=dmc.Group(
                wrap="nowrap", gap="sm", children=[
                    dmc.ThemeIcon(icon("trash", 16), color="red", variant="light", radius="xl"),
                    dmc.Text(id="undo-message", size="sm", fw=500, style={"flex": 1}),
                    dmc.Button("Undo", id="undo-btn", size="compact-sm", variant="light",
                               leftSection=icon("arrow-back-up", 14)),
                ])),
        ],
    )


# ── live updates ─────────────────────────────────────────────────────────

@callback(Output("version", "data"), Input("poll", "n_intervals"), State("version", "data"),
          prevent_initial_call=True)
def poll(_, current):
    value = db.fingerprint()
    return no_update if value == current else value


@callback(
    Output({"type": "view-count", "view": ALL}, "children"),
    Output({"type": "nav", "view": ALL}, "aria-label"),
    Input("version", "data"),
    State({"type": "nav", "view": ALL}, "id"),
    prevent_initial_call=True,
)
def refresh_view_counts(_, ids):
    counts = db.view_counts(current_user.id)
    labels = [f"{db.VIEWS[i['view']]} {counts[i['view']]:,}" if i["view"] in counts else no_update
              for i in ids]
    return [f"{counts[view]:,}" for view in db.VIEWS], labels


@callback(
    Output({"type": "nav", "view": ALL}, "active"),
    Output("burger", "opened"),
    Input("url", "pathname"),
    State({"type": "nav", "view": ALL}, "id"),
)
def highlight_nav(pathname, ids):
    current = urlstate.view_of(pathname) if (pathname or "").startswith("/tickets") else (pathname or "").strip("/")
    return [i["view"] == current for i in ids], False


@callback(Output("appshell", "navbar"), Input("burger", "opened"), State("appshell", "navbar"))
def toggle_navbar(opened, navbar):
    return {**navbar, "collapsed": {"mobile": not opened}}


# ── the search box and the URL ───────────────────────────────────────────

@callback(
    Output("url", "pathname", allow_duplicate=True),
    Output("url", "search", allow_duplicate=True),
    Output("search", "value"),
    Input("search", "value"),
    Input("url", "search"),
    State("url", "pathname"),
    prevent_initial_call="initial_duplicate",
)
def sync_search(value, search, pathname):
    """Typing searches at once (debounced by the input); the URL keeps the text."""
    in_url = urlstate.parse(search).get("q", "")
    if ctx.triggered_id == "search":
        value = (value or "").strip()
        if value == in_url:
            raise PreventUpdate
        if (pathname or "").startswith(("/tickets", "/board")):
            return no_update, urlstate.with_params(search, q=value), no_update
        return "/tickets/all", urlstate.build({"q": value}), no_update
    return no_update, no_update, (in_url if in_url != (value or "").strip() else no_update)

