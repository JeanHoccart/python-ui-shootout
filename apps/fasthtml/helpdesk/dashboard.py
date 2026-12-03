"""The dashboard (SPEC 10): tiles, and charts drawn on the server with fasthtml.svg."""

from __future__ import annotations

from datetime import datetime

from fasthtml.common import *
from fasthtml import svg

from . import db
from .panel import panel_for
from .tickets import state_of
from .ui import Icon, Shell, STATUS_LABEL

ar = APIRouter()

RANGES = (7, 30, 90)


def Trend(now: int, before: int, period: str):
    """A +12% style badge: never a plain number (SPEC 10)."""
    if before == 0:
        return Small("new" if now else "flat", " vs ", period, cls="trend flat")
    pct = round((now - before) * 100 / before)
    kind = "up" if pct > 0 else "down" if pct < 0 else "flat"
    sign = "+" if pct >= 0 else "−"
    return Small(Span(f"{sign}{abs(pct)}%", cls="badge"), f" vs {period}", cls=f"trend {kind}")


def Tile(title: str, value: int, icon: str, note, tone: str = ""):
    return Article(Div(Icon(icon), Span(title, cls="tile-title"), cls="tile-head"),
                   Strong(f"{value:,}", cls="tile-value"), note, cls=f"tile {tone}".strip())


def StatusBars(by_status: dict[str, int]):
    top = max(by_status.values()) or 1
    rows, h = [], 34
    for i, s in enumerate(db.STATUSES):
        n, y = by_status[s], i * h
        width = 380 * n / top
        rows.append(svg.G(
            svg.Text(STATUS_LABEL[s], x=0, y=y + 21, cls="axis-label"),
            svg.Rect(width=380, height=20, x=90, y=y + 6, rx=4, cls="bar-track"),
            svg.Rect(width=max(width, 2), height=20, x=90, y=y + 6, rx=4, cls=f"bar s-{s}"),
            svg.Text(f"{n:,}", x=90 + width + 8, y=y + 21, cls="bar-value"),
            svg.ft_svg("title", f"{STATUS_LABEL[s]}: {n:,} tickets")))
    return svg.Svg(*rows, viewBox=f"0 0 540 {h * 4}", cls="chart bars", role="img",
                   aria_label="Tickets by status: " + ", ".join(f"{STATUS_LABEL[s]} {by_status[s]}" for s in db.STATUSES))


def CreatedLine(series: list[tuple[str, int]]):
    W, H, L, B, T = 1100, 240, 34, 26, 12
    top = max((n for _, n in series), default=0)
    top = max(5, (top + 4) // 5 * 5)
    step = (W - L - 8) / max(len(series) - 1, 1)
    pts = [(L + i * step, T + (H - B - T) * (1 - n / top)) for i, (_, n) in enumerate(series)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"{L},{H - B} {line} {pts[-1][0]:.1f},{H - B}"
    grid = []
    for k in range(0, 6):
        y = T + (H - B - T) * k / 5
        grid += [svg.Line(L, y, W - 8, y, cls="grid"),
                 svg.Text(str(round(top * (5 - k) / 5)), x=L - 6, y=y + 4, cls="axis-label", text_anchor="end")]
    every = max(1, len(series) // 6)
    labels = [svg.Text(_short(d), x=x, y=H - 6, cls="axis-label", text_anchor="end" if i == len(series) - 1 else "middle")
              for i, ((d, _), (x, _)) in enumerate(zip(series, pts)) if (len(series) - 1 - i) % every == 0]
    dots = [svg.G(svg.Circle(3 if len(series) <= 30 else 2, x, y, cls="dot"),
                  svg.ft_svg("title", f"{_short(d)}: {n} created"))
            for (d, n), (x, y) in zip(series, pts)]
    return svg.Svg(*grid, svg.Polygon(points=area, cls="area"), svg.Polyline(points=line, cls="line"), *dots, *labels,
                   viewBox=f"0 0 {W} {H}", cls="chart line-chart", role="img",
                   aria_label=f"Tickets created per day over the last {len(series)} days")


def _short(day: str) -> str:
    d = datetime.strptime(day, "%Y-%m-%d")
    return f"{d:%b} {d.day}"


def DashContent(days: int):
    d = db.dashboard(days)
    tiles = Div(
        Tile("Open tickets", d["open"], "inbox", Small("open and pending", cls="trend flat")),
        Tile("Urgent open", d["urgent"], "flame", Small("needs attention first", cls="trend flat"), tone="urgent"),
        Tile("Created today", d["today"], "plus", Trend(d["today"], d["yesterday"], "yesterday")),
        Tile("Resolved this week", d["week"], "circle-check-big", Trend(d["week"], d["prev_week"], "last week")),
        cls="tiles")
    ranges = Div(*[Button(f"{n} days", type="button", aria_pressed="true" if n == days else "false",
                          hx_get=f"/dashboard/content?days={n}", hx_target="#dash", cls="secondary outline small")
                   for n in RANGES], role="group", aria_label="Range", cls="range")
    top = Table(Thead(Tr(Th("Customer"), Th("Company"), Th("Open", cls="num"))),
                Tbody(*[Tr(Td(r["name"]), Td(r["company"], cls="muted"), Td(f"{r['n']:,}", cls="num"))
                        for r in d["top"]]), cls="striped compact")
    return (Hgroup(H1("Dashboard"), P("Live overview of the support queue.")),
            tiles,
            Div(Article(Header(H3("Tickets by status")), StatusBars(d["by_status"]), cls="chart-card"),
                Article(Header(H3(f"Tickets created per day (last {days} days)"), ranges),
                        CreatedLine(d["series"]), cls="chart-card wide"),
                Article(Header(H3("Top customers"), Small("most open and pending tickets", cls="muted")), top,
                        cls="chart-card"),
                cls="dash-grid"),
            Input(type="hidden", id="days", name="days", value=days))


@ar("/dashboard")
def get(req, auth, days: int = 30):
    state = state_of(req)
    state.page = "dashboard"
    days = days if days in RANGES else 30
    return Shell(auth, state,
                 Form(Hidden(name="page", value="dashboard"), id="filters", cls="hidden-form"),
                 Div(*DashContent(days), id="dash", cls="dashboard", hx_get="/dashboard/content?live=1",
                     hx_include="#days", hx_trigger="sse:changed delay:300ms", hx_disinherit="*"),
                 active="dashboard", panel=panel_for(state.ticket, auth) if state.ticket else None)


@ar("/dashboard/content")
def get(days: int = 30, live: bool = False):
    days = days if days in RANGES else 30
    content = DashContent(days)
    return content if live else (*content, HtmxResponseHeaders(push_url=f"/dashboard?days={days}"))
