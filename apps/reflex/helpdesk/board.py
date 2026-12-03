"""The board: one column per status, drag a card to change it (SPEC section 8)."""

from __future__ import annotations

import reflex as rx

from . import fmt, ui
from .panel import ticket_panel
from .shell import shell
from .state import BoardState as S, Card, Column


def move_menu(card: Card, current: str) -> rx.Component:
    """The keyboard alternative to dragging."""
    return rx.menu.root(
        rx.menu.trigger(
            rx.icon_button(rx.icon("ellipsis", size=14), variant="ghost", color_scheme="gray",
                           size="1", aria_label=f"Move ticket #{card.id}"),
        ),
        rx.menu.content(
            rx.text("Move to", size="1", color_scheme="gray", padding="4px 12px"),
            *[rx.cond(current != value,
                      rx.menu.item(ui.status_pill(value), on_select=S.move(card.id, value)))
              for value, _ in ui.STATUS_LABELS],
            align="end",
        ),
    )


def card(c: Card, status) -> rx.Component:
    return ui.DragItem.create(
        rx.hstack(
            rx.text(f"#{c.id}", size="1", color_scheme="gray", class_name="tabular"),
            rx.spacer(),
            move_menu(c, status),
            align="center", width="100%",
        ),
        rx.link(c.subject, href=S.ticket_href + c.id.to_string(), size="2", weight="medium",
                color_scheme="gray", high_contrast=True, underline="hover", draggable=False),
        rx.text(c.customer, size="1", color_scheme="gray", truncate=True),
        rx.hstack(
            ui.priority_pill(c.priority),
            rx.spacer(),
            rx.cond(c.assignee.id != "",
                    rx.tooltip(ui.avatar(c.assignee), content=c.assignee.name),
                    rx.icon("circle-dashed", size=18, color=rx.color("gray", 8))),
            align="center", width="100%",
        ),
        draggable=True,
        on_drag_start=S.start_drag(c.id),
        on_drag_end=S.drag_end,
        display="flex", flex_direction="column", gap="6px",
        padding="10px 12px", border_radius="var(--radius-3)",
        background=rx.color("gray", 1), border=f"1px solid {rx.color('gray', 5)}",
        box_shadow="var(--shadow-1)", cursor="grab",
        opacity=rx.cond(S.dragging == c.id, "0.5", "1"),
        _hover={"border_color": rx.color("gray", 7)},
    )


def column(col: Column) -> rx.Component:
    color = rx.match(col.status, *fmt.STATUS_COLOR.items(), "gray")
    label = rx.match(col.status, *ui.STATUS_LABELS, "")
    target = S.drop_target == col.status
    return ui.DropZone.create(
        rx.hstack(
            rx.box(width="8px", height="8px", border_radius="50%",
                   background=f"var(--{color}-9)"),
            rx.heading(label, size="2", as_="h2"),
            rx.badge(col.total, variant="soft", color_scheme=color, radius="full",
                     class_name="tabular"),
            align="center", spacing="2", padding="2px 4px 6px",
        ),
        rx.foreach(col.cards, lambda c: card(c, col.status)),
        rx.cond(col.more != "", rx.text(col.more, size="1", color_scheme="gray",
                                        text_align="center", padding="6px")),
        rx.cond(col.total == "0", rx.text("No tickets here", size="1", color_scheme="gray",
                                          text_align="center", padding="16px")),
        aria_label=label,
        on_drag_over=rx.prevent_default,
        on_drag_enter=S.drag_enter(col.status),
        on_drop=[rx.prevent_default, S.drop(col.status)],
        display="flex", flex_direction="column", gap="8px", padding="10px",
        min_width="0", border_radius="var(--radius-4)",
        background=rx.cond(target, rx.color("accent", 3), rx.color("gray", 2)),
        border=rx.cond(target, f"1px dashed {rx.color('accent', 8)}", "1px solid transparent"),
        overflow_y=["visible", "visible", "auto"], max_height=["none", "none", "100%"],
    )


def board_content() -> rx.Component:
    return rx.flex(
        rx.flex(
            rx.vstack(
                rx.heading("Board", size="5", as_="h1"),
                rx.text("Drag a card to another column to change its status, or use its menu.",
                        size="2", color_scheme="gray"),
                spacing="0", padding="16px 20px 12px",
            ),
            rx.cond(
                S.loaded,
                rx.grid(
                    rx.foreach(S.columns, column),
                    columns=rx.breakpoints(initial="1", sm="2", lg="4"),
                    spacing="3", padding="0 20px 20px", flex="1", min_height="0",
                    overflow_y="auto",
                ),
                rx.center(rx.spinner(size="3"), padding="64px"),
            ),
            direction="column", flex="1", min_width="0", height="100%",
        ),
        ticket_panel(),
        height="100%",
    )


def board_page() -> rx.Component:
    return shell(board_content)
