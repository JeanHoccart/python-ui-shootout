"""The dashboard: four tiles, two Plotly charts and the top customers table."""

import dash
import dash_mantine_components as dmc
import plotly.graph_objects as go
from dash import ALL, Input, Output, State, callback, ctx, dcc, html
from dash.exceptions import PreventUpdate

from helpdesk import db
from helpdesk.ui import icon

dash.register_page(__name__, path="/dashboard", title="Dashboard · Helpdesk")

RANGES = [7, 30, 90]
STATUS_HEX = {"open": "#228be6", "pending": "#fab005", "resolved": "#40c057", "closed": "#868e96"}
LINE_HEX = "#4c6ef5"
GRAPH_CONFIG = {"displayModeBar": False, "responsive": True}


def trend(now: int, before: int, label: str):
    """A `+12%` style badge (no extra plain number on the tile)."""
    if before == 0:
        return dmc.Text(label, size="xs", c="dimmed")
    pct = round((now - before) * 100 / before)
    sign = "+" if pct > 0 else ("−" if pct < 0 else "±")
    color = "teal" if pct > 0 else ("red" if pct < 0 else "gray")
    return dmc.Group(gap=6, children=[
        dmc.Badge(f"{sign}{abs(pct)}%", color=color, variant="light", size="sm", radius="sm",
                  leftSection=icon("trending-up" if pct >= 0 else "trending-down", 12)),
        dmc.Text(label, size="xs", c="dimmed"),
    ])


def tiles(t: dict) -> list:
    spec = [
        ("Open tickets", t["open"], "inbox", "blue", dmc.Text("Open and pending", size="xs", c="dimmed")),
        ("Urgent open", t["urgent"], "flame", "red", dmc.Text("Handle these first", size="xs", c="dimmed")),
        ("Created today", t["today"], "ticket", "indigo", trend(t["today"], t["yesterday"], "vs yesterday")),
        ("Resolved this week", t["resolved_week"], "circle-check", "green",
         trend(t["resolved_week"], t["resolved_prev"], "vs previous week")),
    ]
    return [
        dmc.Paper(withBorder=True, radius="md", p="md", className="tile", children=[
            dmc.Group(justify="space-between", wrap="nowrap", children=[
                dmc.Text(title, size="sm", c="dimmed", fw=500),
                dmc.ThemeIcon(icon(icon_name, 18), variant="light", color=color, radius="md", size="lg"),
            ]),
            dmc.Text(f"{value:,}", className="tile-number"),
            note,
        ])
        for title, value, icon_name, color, note in spec
    ]


# Neutral greys read well on both colour schemes, so the charts need no theme callback.
AXIS = {"gridcolor": "rgba(134, 142, 150, 0.18)", "linecolor": "rgba(134, 142, 150, 0.35)", "zeroline": False,
        "tickfont": {"color": "#868e96", "size": 12}}


def chart_layout(fig: go.Figure) -> go.Figure:
    fig.update_layout(
        template="none",
        margin={"l": 8, "r": 8, "t": 8, "b": 8},
        height=280,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        font={"family": "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
              "color": "#868e96"},
        hoverlabel={"font": {"family": "Inter, sans-serif"}},
    )
    fig.update_yaxes(rangemode="tozero", automargin=True, **AXIS)
    fig.update_xaxes(automargin=True, showgrid=False, **{k: v for k, v in AXIS.items() if k != "gridcolor"})
    return fig


def status_chart(by_status: dict) -> go.Figure:
    labels = [s.capitalize() for s in by_status]
    fig = go.Figure(go.Bar(
        x=labels, y=list(by_status.values()), marker_color=[STATUS_HEX[s] for s in by_status],
        marker_cornerradius=6, text=[f"{v:,}" for v in by_status.values()], textposition="outside",
        textfont={"color": "#868e96"},
        cliponaxis=False, hovertemplate="%{x}: %{y:,}<extra></extra>"))
    return chart_layout(fig)


def per_day_chart(points: list) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=[d for d, _ in points], y=[n for _, n in points], mode="lines+markers" if len(points) <= 31 else "lines",
        line={"color": LINE_HEX, "width": 2.5, "shape": "spline", "smoothing": 0.6}, marker={"size": 5},
        fill="tozeroy", fillcolor="rgba(76, 110, 245, 0.12)",
        hovertemplate="%{x|%b %-d}: %{y:,} tickets<extra></extra>"))
    fig.update_xaxes(tickformat="%b %-d")
    return chart_layout(fig)


def top_table(top: list):
    return dmc.Table(
        highlightOnHover=True, verticalSpacing="sm", className="top-table",
        children=[
            dmc.TableThead(dmc.TableTr([dmc.TableTh("Customer"), dmc.TableTh("Company"),
                                        dmc.TableTh("Open tickets", ta="right")])),
            dmc.TableTbody([
                dmc.TableTr([
                    dmc.TableTd(dmc.Text(r["name"], fw=500, size="sm")),
                    dmc.TableTd(dmc.Text(r["company"], c="dimmed", size="sm")),
                    dmc.TableTd(dmc.Badge(f"{r['n']:,}", variant="light", radius="sm"), ta="right"),
                ]) for r in top
            ]),
        ],
    )


def card(title, *children, extra=None):
    return dmc.Paper(withBorder=True, radius="md", p="md", className="chart-card", children=[
        dmc.Group(justify="space-between", mb="sm", wrap="wrap", children=[
            dmc.Text(title, fw=600) if isinstance(title, str) else title, extra]),
        *children,
    ])


def range_button(days: int, pressed: bool):
    return dmc.Button(f"{days} days", id={"type": "range", "days": days}, size="xs",
                      variant="filled" if pressed else "default", **{"aria-pressed": "true" if pressed else "false"})


def layout(**_):
    days = 30
    data = db.dashboard(days)
    return html.Div(className="dashboard-page", children=[
        dcc.Store(id="dash-range", data=days),
        html.Div(className="list-head", children=[
            html.Div([dmc.Title("Dashboard", order=2, className="page-title"),
                      dmc.Text("How the support queue is doing right now", size="sm", c="dimmed")],
                     className="title-block"),
        ]),
        dmc.SimpleGrid(tiles(data["tiles"]), id="dash-tiles", cols={"base": 1, "xs": 2, "lg": 4}, spacing="md"),
        dmc.SimpleGrid(cols={"base": 1, "md": 2}, spacing="md", mt="md", children=[
            card("Tickets by status",
                 dcc.Graph(id="status-chart", figure=status_chart(data["by_status"]),
                           config=GRAPH_CONFIG, className="graph")),
            card(dmc.Text("Tickets created per day (last 30 days)", id="perday-title", fw=600),
                 dcc.Graph(id="perday-chart", figure=per_day_chart(data["per_day"]),
                           config=GRAPH_CONFIG, className="graph"),
                 extra=dmc.ButtonGroup([range_button(d, d == days) for d in RANGES],
                                       **{"aria-label": "Range"})),
        ]),
        dmc.Box(mt="md", children=card("Top customers", html.Div(top_table(data["top"]), id="top-customers"),
                                       extra=dmc.Text("Most open or pending tickets", size="xs", c="dimmed"))),
    ])


@callback(
    Output("dash-range", "data"),
    Output({"type": "range", "days": ALL}, "variant"),
    Output({"type": "range", "days": ALL}, "aria-pressed"),
    Input({"type": "range", "days": ALL}, "n_clicks"),
    State({"type": "range", "days": ALL}, "id"),
    prevent_initial_call=True,
)
def choose_range(clicks, ids):
    if not ctx.triggered_id or not any(clicks):
        raise PreventUpdate
    days = ctx.triggered_id["days"]
    return (days, ["filled" if i["days"] == days else "default" for i in ids],
            ["true" if i["days"] == days else "false" for i in ids])


@callback(
    Output("dash-tiles", "children"),
    Output("status-chart", "figure"),
    Output("perday-chart", "figure"),
    Output("perday-title", "children"),
    Output("top-customers", "children"),
    Input("version", "data"),
    Input("dash-range", "data"),
)
def refresh(_version, days):
    data = db.dashboard(days or 30)
    return (tiles(data["tiles"]), status_chart(data["by_status"]),
            per_day_chart(data["per_day"]), f"Tickets created per day (last {days} days)",
            top_table(data["top"]))
