"""The board: four status columns, drag and drop and a "Move to" menu on each card.

Each column is an AG Grid with a card renderer (BoardCard in
assets/dashAgGridComponentFunctions.js). Cards are then plain React rows:
a live update only diffs `rowData` by ticket id instead of re-mounting
hundreds of Dash components, which keeps the board instant (see README).
"""

import dash
import dash_ag_grid as dag
import dash_mantine_components as dmc
from dash import ALL, Input, Output, State, callback, clientside_callback, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from helpdesk import db, fmt, urlstate

dash.register_page(__name__, path="/board", title="Board · Helpdesk")

CARD_COLUMN = [{"field": "id", "cellRenderer": "BoardCard", "flex": 1, "autoHeight": True,
                "cellClass": "board-cell"}]


def card_data(t: dict) -> dict:
    return {
        "id": t["id"], "rid": str(t["id"]), "subject": t["subject"], "customer": t["customer"],
        "status": t["status"], "priority": t["priority"],
        "priority_color": fmt.PRIORITY_COLORS[t["priority"]],
        "priority_variant": fmt.PRIORITY_VARIANTS[t["priority"]],
        "assignee": t["assignee"], "initials": fmt.initials(t["assignee"]),
        "avatar_color": fmt.avatar_color(t["assignee"]),
        "moves": [s for s in db.STATUSES if s != t["status"]],
    }


def more_link(status: str, more: int, q: str):
    if more <= 0:
        return None
    href = "/tickets/all" + urlstate.build({"status": status, "q": q})
    return dcc.Link(f"+{more:,} more", className="col-more", href=href)


def column(status: str, col: dict, q: str) -> html.Section:
    return html.Section(
        className=f"board-col board-col-{status}",
        **{"aria-labelledby": f"col-title-{status}", "data-status": status},
        children=[
            html.Header(id=f"col-title-{status}", className="col-head", children=[
                html.Span(className=f"dot dot-{status}"),
                html.Span(status.capitalize(), className="col-name"),
                dmc.Badge(f"{col['total']:,}", id={"type": "col-count", "status": status}, variant="light",
                          color=fmt.STATUS_COLORS[status], radius="sm"),
            ]),
            dag.AgGrid(
                id={"type": "board-grid", "status": status},
                columnDefs=CARD_COLUMN,
                rowData=[card_data(t) for t in col["cards"]],
                getRowId="params.data.rid",
                dashGridOptions={
                    "theme": {"function": "helpdeskBoardTheme(agGrid)"},
                    "headerHeight": 0,
                    "suppressCellFocus": True,
                    "suppressRowHoverHighlight": True,
                    "suppressRowVirtualisation": True,
                    "animateRows": True,
                    "localeText": {"noRowsToShow": "No tickets here"},
                },
                className="col-grid",
                style={"height": "100%"},
            ),
            html.Div(more_link(status, col["total"] - len(col["cards"]), q),
                     id={"type": "col-more", "status": status}),
        ],
    )


def layout(rendered=None, **query):
    params = {k: v for k, v in query.items() if isinstance(v, str)}
    key = urlstate.page_key("/board")
    if rendered == key:
        return no_update
    q = (params.get("q") or "").strip()
    data = db.board(q)
    return html.Div(className="board-page", children=[
        dcc.Store(id={"type": "page-key", "page": "board"}, data=key),
        dcc.Location(id="board-url", refresh="callback-nav"),
        dcc.Store(id="board-q", data=q),
        dcc.Store(id="board-drop"),
        html.Div(className="list-head", children=[
            html.Div([
                dmc.Title("Board", order=2, className="page-title"),
                dmc.Text("Drag a card to another column, or use its Move to menu.", size="sm", c="dimmed"),
            ], className="title-block"),
        ]),
        html.Div([column(s, data[s], q) for s in db.STATUSES], className="board"),
    ])


@callback(Output("board-q", "data"), Input("board-url", "search"), State("board-q", "data"), prevent_initial_call=True)
def q_from_url(search, current):
    q = urlstate.parse(search).get("q", "").strip()
    return no_update if q == current else q


@callback(
    Output({"type": "board-grid", "status": ALL}, "rowData"),
    Output({"type": "col-count", "status": ALL}, "children"),
    Output({"type": "col-more", "status": ALL}, "children"),
    Input("board-q", "data"),
    Input("version", "data"),
    prevent_initial_call=True,
)
def refresh(q, _version):
    q = q or ""
    data = db.board(q)
    return ([[card_data(t) for t in data[s]["cards"]] for s in db.STATUSES],
            [f"{data[s]['total']:,}" for s in db.STATUSES],
            [more_link(s, data[s]["total"] - len(data[s]["cards"]), q) for s in db.STATUSES])


@callback(
    Output("version", "data", allow_duplicate=True),
    Input("board-drop", "data"),
    prevent_initial_call=True,
)
def move(drop):
    """A card was dropped on a column, or moved with its Move to menu (assets/board.js)."""
    if not drop or drop.get("status") not in db.STATUSES:
        raise PreventUpdate
    db.update_ticket(int(drop["id"]), current_user.id, status=drop["status"])
    return db.fingerprint()  # the board (and every other open screen) refreshes from it


# A click on a card's subject opens the ticket panel (the URL gains ?ticket=).
clientside_callback(
    """(clicks, search) => {
        const hit = (clicks || []).filter(Boolean).sort((a, b) => b.timestamp - a.timestamp)[0];
        if (!hit) { return dash_clientside.no_update; }
        const params = new URLSearchParams(search || "");
        params.set("ticket", hit.value);
        return "?" + params.toString();
    }""",
    Output("board-url", "search", allow_duplicate=True),
    Input({"type": "board-grid", "status": ALL}, "cellRendererData"),
    State("board-url", "search"),
    prevent_initial_call=True,
)
