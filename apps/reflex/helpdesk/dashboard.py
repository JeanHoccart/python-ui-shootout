"""The dashboard: tiles, two charts, top customers (SPEC section 10)."""

from __future__ import annotations

import reflex as rx

from .shell import shell
from .state import DashboardState as S, TopCustomer


def trend(value, good_when_up: bool, caption: str) -> rx.Component:
    """A `+12%` badge against the previous period (never a second plain number)."""
    up = value.startswith("+")
    good = up if good_when_up else ~up
    return rx.hstack(
        rx.cond(value != "",
                rx.badge(rx.icon(rx.cond(up, "trending-up", "trending-down"), size=12), value,
                         color_scheme=rx.cond(good, "green", "red"), variant="soft",
                         radius="full")),
        rx.text(caption, size="1", color_scheme="gray"),
        align="center", spacing="2",
    )


def tile(title: str, icon: str, color: str, number, footer: rx.Component) -> rx.Component:
    return rx.card(
        rx.vstack(
            rx.hstack(
                rx.text(title, size="2", weight="medium", color_scheme="gray"),
                rx.spacer(),
                rx.center(rx.icon(icon, size=16), width="28px", height="28px",
                          border_radius="var(--radius-3)", background=rx.color(color, 3),
                          color=rx.color(color, 11)),
                align="center", width="100%",
            ),
            rx.text(number, size="7", weight="bold", class_name="tabular"),
            footer,
            spacing="2",
        ),
        size="2",
    )


def tiles() -> rx.Component:
    return rx.grid(
        tile("Open tickets", "inbox", "blue", S.open_count,
             rx.text("Open and pending", size="1", color_scheme="gray")),
        tile("Urgent open", "flame", "red", S.urgent_count,
             rx.text("Needs attention first", size="1", color_scheme="gray")),
        tile("Created today", "circle-plus", "indigo", S.today_count,
             trend(S.today_trend, True, "vs yesterday")),
        tile("Resolved this week", "circle-check", "green", S.resolved_count,
             trend(S.resolved_trend, True, "vs previous week")),
        columns=rx.breakpoints(initial="1", xs="2", lg="4"), spacing="3", width="100%",
    )


def chart_card(title, *children, extra: rx.Component | None = None) -> rx.Component:
    return rx.card(
        rx.vstack(
            rx.hstack(rx.heading(title, size="3", as_="h2"), rx.spacer(),
                      extra or rx.fragment(), align="center", width="100%", wrap="wrap",
                      spacing="2"),
            *children,
            spacing="3", width="100%",
        ),
        size="2", width="100%", font_size="12px",
    )


def by_status_chart() -> rx.Component:
    return chart_card(
        "Tickets by status",
        rx.recharts.bar_chart(
            rx.recharts.cartesian_grid(vertical=False, stroke_dasharray="3 3",
                                       stroke=rx.color("gray", 5)),
            rx.recharts.x_axis(data_key="status", tick_line=False, axis_line=False,
                               stroke=rx.color("gray", 10)),
            rx.recharts.y_axis(tick_line=False, axis_line=False, width=48,
                               stroke=rx.color("gray", 10)),
            rx.recharts.graphing_tooltip(cursor={"fill": rx.color("gray", 3)}),
            rx.recharts.bar(
                rx.foreach(S.by_status, lambda d: rx.recharts.cell(fill=d["fill"])),
                data_key="tickets", name="Tickets", radius=[6, 6, 0, 0], is_animation_active=False,
            ),
            data=S.by_status, height=260, width="100%",
        ),
    )


def range_toggle() -> rx.Component:
    return rx.hstack(
        *[rx.button(f"{d} days", size="1", radius="full",
                    variant=rx.cond(S.days == d, "solid", "soft"),
                    color_scheme=rx.cond(S.days == d, "indigo", "gray"),
                    aria_pressed=rx.cond(S.days == d, "true", "false"),
                    on_click=S.set_days(d))
          for d in (7, 30, 90)],
        role="group", aria_label="Range", spacing="1",
    )


def per_day_chart() -> rx.Component:
    return chart_card(
        S.per_day_title,
        rx.recharts.area_chart(
            rx.el.defs(
                rx.el.linear_gradient(
                    rx.el.stop(offset="5%", stop_color=rx.color("accent", 9), stop_opacity=0.35),
                    rx.el.stop(offset="95%", stop_color=rx.color("accent", 9), stop_opacity=0),
                    id="createdFill", x1="0", y1="0", x2="0", y2="1",
                ),
            ),
            rx.recharts.cartesian_grid(vertical=False, stroke_dasharray="3 3",
                                       stroke=rx.color("gray", 5)),
            rx.recharts.x_axis(data_key="day", tick_line=False, axis_line=False,
                               min_tick_gap=24, stroke=rx.color("gray", 10)),
            rx.recharts.y_axis(tick_line=False, axis_line=False, width=40, allow_decimals=False,
                               stroke=rx.color("gray", 10)),
            rx.recharts.graphing_tooltip(),
            rx.recharts.area(data_key="created", name="Created", type_="monotone",
                             stroke=rx.color("accent", 9), stroke_width=2,
                             fill="url(#createdFill)", is_animation_active=False),
            data=S.per_day, height=260, width="100%",
        ),
        extra=range_toggle(),
    )


def top_row(c: TopCustomer) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(c.name, weight="medium")),
        rx.table.cell(rx.text(c.company, color_scheme="gray")),
        rx.table.cell(rx.text(c.count, class_name="tabular"), text_align="right"),
        align="center",
    )


def top_customers() -> rx.Component:
    return chart_card(
        "Top customers",
        rx.text("Most open or pending tickets", size="1", color_scheme="gray"),
        rx.table.root(
            rx.table.header(rx.table.row(
                rx.table.column_header_cell("Customer"),
                rx.table.column_header_cell("Company"),
                rx.table.column_header_cell("Open", text_align="right"),
            )),
            rx.table.body(rx.foreach(S.top, top_row)),
            size="1", variant="ghost", width="100%",
        ),
    )


def dashboard_content() -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.vstack(
                rx.heading("Dashboard", size="5", as_="h1"),
                rx.text("The state of the queue, live.", size="2", color_scheme="gray"),
                spacing="0",
            ),
            rx.cond(S.loaded, rx.fragment(
                tiles(),
                rx.grid(by_status_chart(), per_day_chart(),
                        columns=rx.breakpoints(initial="1", lg="2"), spacing="3", width="100%"),
                top_customers(),
            ), rx.center(rx.spinner(size="3"), padding="64px", width="100%")),
            spacing="4", padding="16px 20px 24px", max_width="1280px",
        ),
        height="100%", overflow_y="auto",
    )


def dashboard_page() -> rx.Component:
    return shell(dashboard_content)
