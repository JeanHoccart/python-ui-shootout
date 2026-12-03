"""The ticket list: views, search, filters, infinite AG Grid, bulk status, CSV export."""

import csv
import io
import time

import dash
import dash_ag_grid as dag
import dash_mantine_components as dmc
from dash import ALL, Input, Output, State, callback, clientside_callback, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from helpdesk import db, fmt, urlstate
from helpdesk.panel import assignee_options, options
from helpdesk.ui import icon

dash.register_page(__name__, path_template="/tickets/<view>", title="Tickets · Helpdesk")

BLOCK = 50
CSV_HEADER = ["id", "subject", "customer", "status", "priority", "assignee", "created_at", "updated_at"]
SORT_OPTIONS = [{"value": "newest", "label": "Newest"}, {"value": "oldest", "label": "Oldest"},
                {"value": "priority", "label": "Priority"}]

COLUMNS = [
    {"colId": "select", "headerName": "", "width": 52, "minWidth": 52, "maxWidth": 52, "resizable": False,
     "cellRenderer": "SelectCell", "headerClass": "select-header", "cellClass": "select-cell"},
    {"field": "id", "headerName": "ID", "width": 92, "minWidth": 72, "cellRenderer": "TicketId"},
    {"field": "subject", "headerName": "Subject", "flex": 2.4, "minWidth": 140, "cellRenderer": "SubjectLink"},
    {"field": "customer", "headerName": "Customer", "flex": 1, "minWidth": 150, "cellRenderer": "Highlighted"},
    {"field": "status", "headerName": "Status", "width": 120, "minWidth": 110, "cellRenderer": "StatusPill"},
    {"field": "priority", "headerName": "Priority", "width": 112, "minWidth": 104, "cellRenderer": "PriorityPill"},
    {"field": "assignee", "headerName": "Assignee", "width": 170, "minWidth": 150, "cellRenderer": "Assignee"},
    {"field": "updated", "headerName": "Updated", "width": 118, "minWidth": 104, "cellRenderer": "RelativeTime"},
]

GRID_THEME = {"function": "helpdeskGridTheme(agGrid)"}


def status_toggle(status: str, count: int, pressed: bool) -> dmc.Button:
    return dmc.Button(
        [html.Span(className=f"dot dot-{status}"), status.capitalize(),
         html.Span(f"{count:,}", id={"type": "status-count", "index": status}, className="toggle-count")],
        id={"type": "status-toggle", "index": status},
        variant="light" if pressed else "default",
        color=fmt.STATUS_COLORS[status] if pressed else "gray",
        size="sm",
        className="status-toggle",
        **{"aria-pressed": "true" if pressed else "false", "aria-label": f"{status.capitalize()} {count:,}"},
    )


def layout(view="all", rendered=None, **query):
    params = {k: v for k, v in query.items() if isinstance(v, str)}
    pathname = f"/tickets/{view}"
    key = urlstate.page_key(pathname)
    if rendered == key:
        # Only the search text or the open ticket changed: keep the page (and the grid's scroll).
        return no_update
    state = urlstate.list_state(pathname, params)
    me = current_user.id
    total = db.count_tickets(state, me)
    counts = db.status_counts(state, me)
    filtered = bool(state["status"] or state["priority"] or state["assignee"] or state["q"])

    filters = dmc.Group(
        className="filters", gap="md", align="flex-end", children=[
            html.Div(className="filter", children=[
                dmc.Text("Status", size="xs", fw=500, className="filter-label", **{"aria-hidden": "true"}),
                html.Div(role="group", **{"aria-label": "Status"}, className="status-toggles",
                         children=[status_toggle(s, counts[s], s in state["status"]) for s in db.STATUSES]),
            ]),
            dmc.MultiSelect(id="filter-priority", label="Priority", data=options(db.PRIORITIES[::-1]),
                            value=state["priority"], placeholder="Any" if not state["priority"] else None,
                            size="sm", w=160, clearable=True, comboboxProps={"shadow": "md"},
                            className="filter"),
            dmc.MultiSelect(id="filter-assignee", label="Assignee", data=assignee_options(),
                            value=state["assignee"], placeholder="Anyone" if not state["assignee"] else None,
                            size="sm", w=180, clearable=True, comboboxProps={"shadow": "md"},
                            className="filter"),
            dmc.Button("Clear filters", id="clear-filters-top", variant="subtle", color="gray", size="sm",
                       leftSection=icon("filter-off", 16), display="block" if filtered else "none"),
            dmc.Select(id="filter-sort", label="Sort", data=SORT_OPTIONS, value=state["sort"], size="sm", w=120,
                       allowDeselect=False, comboboxProps={"shadow": "md"}, className="filter filter-sort"),
        ],
    )

    grid = dag.AgGrid(
        id="tickets-grid",
        rowModelType="infinite",
        columnDefs=COLUMNS,
        defaultColDef={"sortable": False, "resizable": True, "suppressHeaderMenuButton": True,
                       "suppressMovable": True},
        getRowId="params.data.rid",
        dashGridOptions={
            "theme": GRID_THEME,
            "rowSelection": {"mode": "multiRow", "checkboxes": False, "headerCheckbox": False,
                             "enableClickSelection": False},
            "cacheBlockSize": BLOCK,
            "infiniteInitialRowCount": BLOCK,
            "maxConcurrentDatasourceRequests": 1,
            "rowBuffer": 15,
            "rowHeight": 46,
            "headerHeight": 40,
            "ensureDomOrder": True,
            "suppressCellFocus": True,
            "animateRows": False,
            "context": {"pathname": pathname},
        },
        className="tickets-grid",
        style={"height": "100%", "width": "100%"},
    )

    return html.Div(className="list-page", children=[
        dcc.Store(id={"type": "page-key", "page": "tickets"}, data=key),
        dcc.Location(id="tickets-url", refresh="callback-nav"),
        dcc.Store(id="tickets-query", data=state),
        dcc.Store(id="grid-sync"),
        dcc.Download(id="export-download"),
        html.Div(className="list-head", children=[
            html.Div([
                dmc.Title(db.VIEWS[state["view"]], order=2, className="page-title"),
                dmc.Text(fmt.plural(total, "ticket"), id="result-count", size="sm", c="dimmed"),
            ], className="title-block"),
            dmc.Group(gap="sm", children=[
                html.Div(id="export-progress-wrap", hidden=True, className="export-progress", children=[
                    dmc.Text("Exporting… 0%", id="export-progress-label", size="xs", c="dimmed"),
                    dmc.Progress(id="export-progress", value=0, size="sm", w=140, animated=True, striped=True,
                                 **{"aria-label": "Export progress"}),
                ]),
                dmc.Button("Export CSV", id="export-btn", variant="default", leftSection=icon("download", 16)),
            ]),
        ]),
        filters,
        html.Div(id="bulk-bar", className="bulk-bar", hidden=True, children=[
            dmc.Text(id="bulk-count", fw=600, size="sm"),
            dmc.Select(id="bulk-status", label="Set status", placeholder="Choose a status",
                       data=options(db.STATUSES), value=None, size="xs", w=180, comboboxProps={"shadow": "md"},
                       className="bulk-select"),
            dmc.Button("Clear selection", id="bulk-clear", variant="subtle", size="xs", color="gray"),
        ]),
        html.Div(id="grid-wrap", className="grid-wrap", hidden=total == 0, children=grid),
        html.Div(id="empty-state", className="empty-state", hidden=total != 0, children=[
            dmc.ThemeIcon(icon("inbox-off", 28), size=56, radius="xl", variant="light", color="gray"),
            dmc.Text("No tickets match these filters", fw=600, size="lg"),
            dmc.Text("Try another search or remove some filters.", c="dimmed", size="sm"),
            dmc.Button("Clear filters", id="clear-filters", variant="light", leftSection=icon("filter-off", 16)),
        ]),
    ])


# ── URL → query, counts, grid data ───────────────────────────────────────

@callback(
    Output("tickets-query", "data"),
    Input("tickets-url", "search"),
    State("tickets-url", "pathname"),
    State("tickets-query", "data"),
    prevent_initial_call=True,
)
def query_from_url(search, pathname, current):
    if not (pathname or "").startswith("/tickets/"):
        raise PreventUpdate
    state = urlstate.list_state(pathname, urlstate.parse(search))
    return no_update if state == current else state


@callback(
    Output("result-count", "children"),
    Output({"type": "status-count", "index": ALL}, "children"),
    Output({"type": "status-toggle", "index": ALL}, "aria-label"),
    Output("grid-wrap", "hidden"),
    Output("empty-state", "hidden"),
    Input("tickets-query", "data"),
    Input("version", "data"),
    prevent_initial_call=True,
)
def refresh_counts(state, _version):
    total = db.count_tickets(state, current_user.id)
    counts = db.status_counts(state, current_user.id)
    return (fmt.plural(total, "ticket"), [f"{counts[s]:,}" for s in db.STATUSES],
            [f"{s.capitalize()} {counts[s]:,}" for s in db.STATUSES], total == 0, total != 0)


def grid_row(r: dict, q: str) -> dict:
    return {
        "id": r["id"],
        "rid": str(r["id"]),
        "subject": r["subject"],
        "subject_hl": fmt.highlight(r["subject"], q),
        "customer": r["customer"],
        "customer_hl": fmt.highlight(r["customer"], q),
        "status": r["status"],
        "status_color": fmt.STATUS_COLORS[r["status"]],
        "priority": r["priority"],
        "priority_color": fmt.PRIORITY_COLORS[r["priority"]],
        "priority_variant": fmt.PRIORITY_VARIANTS[r["priority"]],
        "assignee": r["assignee"],
        "initials": fmt.initials(r["assignee"]),
        "avatar_color": fmt.avatar_color(r["assignee"]),
        "updated": fmt.relative(r["updated_at"]),
        "updated_title": fmt.exact(r["updated_at"]),
    }


@callback(
    Output("tickets-grid", "getRowsResponse"),
    Input("tickets-grid", "getRowsRequest"),
    State("tickets-query", "data"),
    prevent_initial_call=True,
)
def rows(request, state):
    if not request:
        raise PreventUpdate
    start, end = request["startRow"], request["endRow"]
    rows = db.list_tickets(state, current_user.id, start, end - start)
    total = db.count_tickets(state, current_user.id)
    return {"rowData": [grid_row(r, state.get("q", "")) for r in rows], "rowCount": total}


clientside_callback(
    """(query, version) => {
        const triggered = dash_clientside.callback_context.triggered.map(t => t.prop_id);
        dash_ag_grid.getApiAsync("tickets-grid").then(api => {
            if (triggered.includes("tickets-query.data")) {
                api.ensureIndexVisible(0, "top");
                api.deselectAll();
                api.purgeInfiniteCache();
            } else {
                api.refreshInfiniteCache();
            }
        });
        return dash_clientside.no_update;
    }""",
    Output("grid-sync", "data"),
    Input("tickets-query", "data"),
    Input("version", "data"),
    prevent_initial_call=True,
)

# Fewer columns when space is short: on a phone, or when the ticket panel takes half the screen.
clientside_callback(
    """(search) => {
        const panelOpen = new URLSearchParams(search || "").has("ticket");
        const narrow = window.innerWidth < 768;
        dash_ag_grid.getApiAsync("tickets-grid").then(api => {
            api.setColumnsVisible(["select", "customer"], !narrow);
            api.setColumnsVisible(["priority", "assignee", "updated"], !narrow && !panelOpen);
        });
        return dash_clientside.no_update;
    }""",
    Output("grid-sync", "data", allow_duplicate=True),
    Input("tickets-url", "search"),
    prevent_initial_call="initial_duplicate",
)

# A click on a subject (see SubjectLink in assets/dashAgGridComponentFunctions.js) opens the panel.
clientside_callback(
    """(data, search) => {
        if (!data || !data.value) { return dash_clientside.no_update; }
        const params = new URLSearchParams(search || "");
        params.set("ticket", data.value);
        return "?" + params.toString();
    }""",
    Output("tickets-url", "search", allow_duplicate=True),
    Input("tickets-grid", "cellRendererData"),
    State("tickets-url", "search"),
    prevent_initial_call=True,
)


# ── filters → URL ────────────────────────────────────────────────────────

@callback(
    Output("tickets-url", "search", allow_duplicate=True),
    Output("filter-priority", "value"),
    Output("filter-assignee", "value"),
    Output("filter-sort", "value"),
    Output({"type": "status-toggle", "index": ALL}, "variant"),
    Output({"type": "status-toggle", "index": ALL}, "color"),
    Output({"type": "status-toggle", "index": ALL}, "aria-pressed"),
    Output("clear-filters-top", "display"),
    Input("tickets-url", "search"),
    Input({"type": "status-toggle", "index": ALL}, "n_clicks"),
    Input("filter-priority", "value"),
    Input("filter-assignee", "value"),
    Input("filter-sort", "value"),
    State("tickets-url", "pathname"),
    prevent_initial_call=True,
)
def sync_filters(search, _clicks, priority, assignee, sort, pathname):
    """Two-way binding between the filter controls and the URL (one callback, so no cycle)."""
    if not (pathname or "").startswith("/tickets/"):
        raise PreventUpdate
    trigger = ctx.triggered_id
    new_search = no_update
    if isinstance(trigger, dict):  # a status toggle
        if not ctx.triggered[0]["value"]:
            raise PreventUpdate
        current = urlstate.list_state(pathname, urlstate.parse(search))["status"]
        status = trigger["index"]
        chosen = [s for s in current if s != status] if status in current else current + [status]
        new_search = urlstate.with_params(search, status=[s for s in db.STATUSES if s in chosen])
    elif trigger == "filter-priority":
        new_search = urlstate.with_params(search, priority=priority or [])
    elif trigger == "filter-assignee":
        new_search = urlstate.with_params(search, assignee=assignee or [])
    elif trigger == "filter-sort":
        new_search = urlstate.with_params(search, sort=None if sort == "newest" else sort)
    state = urlstate.list_state(pathname, urlstate.parse(search if new_search is no_update else new_search))

    def keep(value, wanted):
        return no_update if (value or []) == wanted else wanted

    pressed = [s in state["status"] for s in db.STATUSES]
    filtered = bool(state["status"] or state["priority"] or state["assignee"] or state["q"])
    return (
        new_search,
        keep(priority, state["priority"]) if trigger != "filter-priority" else no_update,
        keep(assignee, state["assignee"]) if trigger != "filter-assignee" else no_update,
        (state["sort"] if sort != state["sort"] else no_update) if trigger != "filter-sort" else no_update,
        ["light" if p else "default" for p in pressed],
        [fmt.STATUS_COLORS[s] if p else "gray" for s, p in zip(db.STATUSES, pressed, strict=True)],
        ["true" if p else "false" for p in pressed],
        "block" if filtered else "none",
    )


@callback(
    Output("tickets-url", "search", allow_duplicate=True),
    Input("clear-filters", "n_clicks"),
    Input("clear-filters-top", "n_clicks"),
    State("tickets-url", "search"),
    prevent_initial_call=True,
)
def clear_filters(a, b, search):
    if not (a or b):
        raise PreventUpdate
    ticket = urlstate.parse(search).get("ticket")
    return urlstate.build({"ticket": ticket})


# ── selection and bulk status ────────────────────────────────────────────

@callback(
    Output("bulk-bar", "hidden"),
    Output("bulk-count", "children"),
    Input("tickets-grid", "selectedRows"),
)
def selection(selected):
    n = len(selected or [])
    return n == 0, f"{n:,} selected"


@callback(
    Output("tickets-grid", "deselectAll"),
    Input("bulk-clear", "n_clicks"),
    prevent_initial_call=True,
)
def clear_selection(_):
    return True


@callback(
    Output("bulk-status", "value"),
    Output("tickets-grid", "deselectAll", allow_duplicate=True),
    Output("notify", "sendNotifications", allow_duplicate=True),
    Output("result-count", "children", allow_duplicate=True),
    Output("version", "data", allow_duplicate=True),
    Input("bulk-status", "value"),
    State("tickets-grid", "selectedRows"),
    State("tickets-query", "data"),
    prevent_initial_call=True,
)
def bulk_set_status(status, selected, state):
    if not status or not selected:
        raise PreventUpdate
    n = db.bulk_status([r["id"] for r in selected], status, current_user.id)
    return (None, True,
            [{"action": "show", "message": f"{fmt.plural(n, 'ticket')} updated", "color": "green",
              "icon": icon("check", 16)}],
            fmt.plural(db.count_tickets(state, current_user.id), "ticket"), db.fingerprint())


# ── CSV export: a background callback, so the slow export never blocks a worker ──

@callback(
    Output("export-download", "data"),
    Input("export-btn", "n_clicks"),
    State("tickets-query", "data"),
    State("me", "data"),
    background=True,
    running=[
        (Output("export-btn", "loading"), True, False),
        (Output("export-progress-wrap", "hidden"), False, True),
    ],
    progress=[Output("export-progress", "value"), Output("export-progress-label", "children")],
    progress_default=[0, "Exporting… 0%"],
    interval=250,
    prevent_initial_call=True,
)
def export_csv(set_progress, _, state, me):
    total = max(db.count_tickets(state, me), 1)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    done = 0
    for chunk in db.export_rows(state, me):
        writer.writerows([tuple(r) for r in chunk])
        done += len(chunk)
        time.sleep(0.1)  # deliberately slow (SPEC section 9)
        pct = min(100, round(done * 100 / total))
        set_progress((pct, f"Exporting… {pct}%"))
    return dcc.send_string(out.getvalue(), "tickets.csv", type="text/csv")
