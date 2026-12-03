"""The dashboard — ``/dashboard`` (SPEC section 10).

One zone, broadcast on ``Rev``: any write anywhere refreshes the tiles
and charts of every open dashboard. The range toggle is ``View().days``,
in the URL like the rest of the view.
"""

from __future__ import annotations

from datetime import date
from functools import partial

from bretzel import page, refreshable, ui
from bretzel.components import Series

from helpdesk.core import db
from helpdesk.core.domain import STATUS_COLOR, STATUSES, label
from helpdesk.features.shell import shell
from helpdesk.features.state import Rev, Search, View


def set_days(days: int) -> None:
    View().days = days


def _trend(now: int, before: int) -> None:
    """A ``+12%`` badge against the previous period (never a bare number)."""
    if before == 0:
        return
    pct = round((now - before) * 100 / before)
    up = pct >= 0
    ui.badge(f"{'+' if up else '−'}{abs(pct)}%", size="xs", variant="soft",
             color="green" if up else "red", icon_left="trending-up" if up else "trending-down",
             tooltip="Against the previous period")


def tile(title: str, value: int, icon: str, color: str, *, trend: tuple[int, int] | None = None,
         spark: list[int] | None = None) -> None:
    with ui.card(padding="md"), ui.vstack(gap="sm"):
        with ui.hstack(gap="sm", align="center"):
            ui.icon(icon, size="sm", color=color)
            ui.text(title, size="sm", color="muted", weight="medium")
        with ui.hstack(justify="between", align="end", gap="sm"):
            ui.text(f"{value:,}", size="3xl", weight="bold", classes="tabular-nums leading-none")
            if trend:
                _trend(*trend)
            if spark:
                ui.sparkline(spark, color=color, smooth=True, area_fill=True, size="sm")


@refreshable
def dashboard_body() -> None:
    Rev().n  # every write bumps it: this zone follows the database
    days = View().days
    d = db.dashboard(days)
    with ui.grid(cols={"base": 1, "sm": 2, "xl": 4}, gap="md"):
        tile("Open tickets", d["open"], "inbox", "blue")
        tile("Urgent open", d["urgent"], "flame", "red")
        tile("Created today", d["today"], "plus", "violet", spark=d["spark"])
        tile("Resolved this week", d["resolved_week"], "circle-check", "green",
             trend=(d["resolved_week"], d["resolved_prev"]))
    with ui.grid(cols={"base": 1, "lg": 5}, gap="md"):
        with ui.card(padding="md", classes="lg:col-span-2"), ui.vstack(gap="sm"):
            ui.heading("Tickets by status", level=2, size="sm")
            # One series per status, stacked: each bar keeps its status colour.
            ui.bar_chart([Series(name=label(s), color=STATUS_COLOR[s],
                                 data=[(label(o), d["by_status"][o] if o == s else 0)
                                       for o in STATUSES]) for s in STATUSES],
                         variant="stacked", size="md", show_legend=False)
        with ui.card(padding="md", classes="lg:col-span-3"), ui.vstack(gap="sm"):
            with ui.hstack(justify="between", align="center", wrap=True, gap="sm"):
                ui.heading(f"Tickets created per day (last {days} days)", level=2, size="sm")
                with ui.hstack(gap="xs", attrs={"role": "group", "aria-label": "Range"}):
                    for n in (7, 30, 90):
                        ui.button(f"{n} days", size="xs",
                                  variant="soft" if n == days else "ghost",
                                  color="primary" if n == days else "muted",
                                  on_click=partial(set_days, n),
                                  attrs={"aria-pressed": "true" if n == days else "false"})
            ui.line_chart([(date.fromisoformat(day), n) for day, n in d["per_day"]],
                          color="primary", smooth=True, area_fill=True, size="md")
    with ui.card(padding="md"), ui.vstack(gap="sm"):
        ui.heading("Top customers", level=2, size="sm")
        ui.text("Most open or pending tickets", size="xs", color="muted")
        ui.table(columns=[
            ui.column("name", label="Customer"),
            ui.column("company", label="Company"),
            ui.column("n", label="Open tickets", align="right"),
        ], rows=d["top"], row_key="name", size="sm")


@page("/dashboard", layout=shell, title="Dashboard · Helpdesk")
def dashboard_page() -> None:
    view = View()
    view.page = "dashboard"
    Search().q = view.q
    with ui.vstack(gap="lg", classes="p-4 md:p-6"):
        ui.heading("Dashboard", level=1, size="xl")
        dashboard_body()
