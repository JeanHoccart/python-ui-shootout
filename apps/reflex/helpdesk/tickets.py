"""The ticket list: views, filters, infinite scroll, selection, export (SPEC section 5)."""

from __future__ import annotations

import reflex as rx

from . import ui
from .panel import ticket_panel
from .shell import shell
from .state import AppState, ListState as S, PanelState, Row

# Column visibility (assets/app.css): `col-wide` hides below 768 px, `col-desktop`
# below 1200 px, `col-side` while the ticket panel takes half of the screen.
WIDE = "col-wide"
SIDE = "col-wide col-side"
DESKTOP = "col-desktop col-side"


def status_toggle(value: str, label: str) -> rx.Component:
    pressed = S.statuses.contains(value)
    count = S.status_counts[value]
    return rx.button(
        label,
        rx.cond(S.loaded, rx.text(count, size="1", class_name="tabular", opacity="0.8")),
        aria_pressed=rx.cond(pressed, "true", "false"),
        aria_label=rx.cond(S.loaded, f"{label} " + count, label),
        on_click=S.toggle_status(value),
        size="1", radius="full",
        variant=rx.cond(pressed, "solid", "outline"),
        color_scheme=ui.fmt.STATUS_COLOR[value],
    )


def check_item(label: str, checked, on_click) -> rx.Component:
    return rx.el.label(
        rx.checkbox(checked=checked, on_change=on_click, aria_label=label, size="2"),
        rx.text(label, size="2", aria_hidden="true"),
        display="flex", align_items="center", gap="8px", padding="5px 8px",
        border_radius="var(--radius-2)", cursor="pointer",
        _hover={"background": rx.color("gray", 3)},
    )


def multi_select(label: str, summary, items) -> rx.Component:
    """A labelled multi-select: a button opening a popover of checkboxes."""
    return rx.popover.root(
        rx.popover.trigger(
            rx.button(
                rx.text(label, weight="medium"),
                rx.cond(summary != "", rx.text(": ", summary, color=rx.color("accent", 11),
                                               max_width="140px", truncate=True)),
                rx.icon("chevron-down", size=14),
                aria_label=label, variant="surface", color_scheme="gray", size="1",
                radius="full",
            ),
        ),
        rx.popover.content(
            rx.vstack(items, spacing="0", min_width="180px"),
            align="start", padding="6px",
        ),
    )


def filters() -> rx.Component:
    return rx.hstack(
        rx.hstack(
            *[status_toggle(v, label) for v, label in ui.STATUS_LABELS],
            role="group", aria_label="Status", spacing="1", wrap="wrap",
        ),
        rx.separator(orientation="vertical", size="1", display=["none", "none", "block"]),
        multi_select("Priority", S.priority_summary, rx.fragment(
            *[check_item(label, S.priorities.contains(v), S.toggle_priority(v))
              for v, label in ui.PRIORITY_LABELS])),
        multi_select("Assignee", S.assignee_summary, rx.fragment(
            check_item("Unassigned", S.assignees.contains("none"), S.toggle_assignee("none")),
            rx.foreach(AppState.users, lambda u: check_item(
                u.name, S.assignees.contains(u.id), S.toggle_assignee(u.id))),
        )),
        rx.hstack(
            rx.text("Sort", size="1", color_scheme="gray", weight="medium", aria_hidden="true"),
            rx.select.root(
                rx.select.trigger(aria_label="Sort", variant="ghost"),
                rx.select.content(
                    rx.select.item("Newest", value="newest"),
                    rx.select.item("Oldest", value="oldest"),
                    rx.select.item("Priority", value="priority"),
                ),
                value=S.sort, on_change=S.set_sort, size="1",
            ),
            align="center", spacing="1",
        ),
        rx.cond(S.has_filters,
                rx.button(rx.icon("x", size=13), "Clear filters", variant="ghost", size="1",
                          color_scheme="gray", on_click=S.clear_filters)),
        spacing="3", align="center", wrap="wrap", padding="0 20px 12px",
    )


def header() -> rx.Component:
    return rx.hstack(
        rx.vstack(
            rx.heading(S.view_title, size="5", as_="h1"),
            rx.cond(S.loaded,
                    rx.text(S.total_label, size="2", color_scheme="gray", class_name="tabular"),
                    rx.skeleton(width="90px", height="16px", margin_top="4px")),
            spacing="0",
        ),
        rx.spacer(),
        rx.cond(
            S.exporting,
            rx.hstack(
                rx.progress(value=S.export_progress, width="120px", aria_label="Export progress"),
                rx.text(f"Exporting… {S.export_progress}%", size="1", color_scheme="gray",
                        class_name="tabular"),
                align="center", spacing="2", display=["none", "flex"],
            ),
        ),
        rx.button(rx.icon("download", size=15), "Export CSV", variant="soft", color_scheme="gray",
                  loading=S.exporting, on_click=S.export_csv, aria_label="Export CSV"),
        align="center", padding="16px 20px 12px", spacing="3",
    )


def bulk_bar() -> rx.Component:
    return rx.cond(
        S.selected.length() > 0,
        rx.hstack(
            rx.text(S.selected_label, size="2", weight="medium"),
            rx.select.root(
                rx.select.trigger(placeholder="Set status…", aria_label="Set status",
                                  variant="surface"),
                rx.select.content(*[rx.select.item(label, value=v)
                                    for v, label in ui.STATUS_LABELS]),
                value="", on_change=S.bulk_set_status, size="1",
            ),
            rx.button("Clear selection", variant="ghost", size="1", color_scheme="gray",
                      on_click=S.clear_selection),
            align="center", spacing="3", padding="8px 12px", margin="0 20px 10px",
            border_radius="var(--radius-3)", background=rx.color("accent", 3),
            border=f"1px solid {rx.color('accent', 6)}",
        ),
    )


def highlighted(parts) -> rx.Component:
    return rx.foreach(parts, lambda p: rx.cond(p.hit, rx.el.mark(p.text), rx.text.span(p.text)))


def row(r: Row) -> rx.Component:
    checked = S.selected.contains(r.id)
    return rx.table.row(
        rx.table.cell(
            rx.checkbox(default_checked=checked, on_change=lambda v: S.toggle_selected(r.id, v),
                        aria_label=f"Select ticket #{r.id}",
                        key=f"{S.selection_epoch}-{r.id}"),
        ),
        rx.table.cell(rx.text(f"#{r.id}", size="2", color_scheme="gray", class_name="tabular"),
                      white_space="nowrap"),
        rx.table.cell(
            rx.link(highlighted(r.subject), href=S.ticket_href + r.id.to_string(),
                    weight="medium", size="2", color_scheme="gray", high_contrast=True,
                    underline="hover"),
            class_name="truncate",
        ),
        rx.table.cell(rx.text(highlighted(r.customer), size="2", truncate=True),
                      class_name=SIDE),
        rx.table.cell(ui.status_pill(r.status)),
        rx.table.cell(ui.priority_pill(r.priority), class_name=WIDE),
        rx.table.cell(ui.assignee(r.assignee), class_name=DESKTOP),
        rx.table.cell(ui.when(r.updated, r.updated_exact), class_name=WIDE),
        align="center",
        background=rx.cond(checked, rx.color("accent", 2), "transparent"),
    )


def head(label: str, **props) -> rx.Component:
    return rx.table.column_header_cell(label, position="sticky", top="0", z_index="1",
                                       background=rx.color("gray", 2), white_space="nowrap",
                                       **props)


def skeleton_rows() -> rx.Component:
    return rx.foreach(rx.Var.range(12), lambda _: rx.table.row(
        rx.table.cell(rx.skeleton(height="16px", width="16px")),
        rx.table.cell(rx.skeleton(height="14px", width="48px")),
        rx.table.cell(rx.skeleton(height="14px", width="80%")),
        rx.table.cell(rx.skeleton(height="14px", width="70%"), class_name=SIDE),
        rx.table.cell(rx.skeleton(height="14px", width="70%")),
        rx.table.cell(rx.skeleton(height="14px", width="70%"), class_name=WIDE),
        rx.table.cell(rx.skeleton(height="14px", width="70%"), class_name=DESKTOP),
        rx.table.cell(rx.skeleton(height="14px", width="70%"), class_name=WIDE),
    ))


def table() -> rx.Component:
    return rx.table.root(
        rx.table.header(rx.table.row(
            head("", aria_label="Selection", width="40px"),
            head("ID", width="76px"),
            head("Subject"),
            head("Customer", class_name=SIDE, width="17%"),
            head("Status", width="112px"),
            head("Priority", class_name=WIDE, width="96px"),
            head("Assignee", class_name=DESKTOP, width="16%"),
            head("Updated", class_name=WIDE, width="100px"),
        )),
        rx.table.body(rx.cond(S.loaded, rx.foreach(S.rows, row), skeleton_rows())),
        size="1", variant="ghost", width="100%",
        class_name=rx.cond(PanelState.ticket_id != 0, "tickets with-panel", "tickets"),
    )


def empty_state() -> rx.Component:
    return rx.center(
        rx.vstack(
            rx.icon("search-x", size=36, color=rx.color("gray", 8)),
            rx.heading("No tickets match these filters", size="3", as_="p"),
            rx.text("Try another search or remove a filter.", size="2", color_scheme="gray"),
            rx.button("Clear filters", variant="soft", on_click=S.clear_filters),
            align="center", spacing="2",
        ),
        padding_y="64px",
    )


def list_body() -> rx.Component:
    return ui.ScrollBox.create(
        rx.cond(
            S.loaded & (S.total == 0),
            empty_state(),
            rx.fragment(
                table(),
                rx.cond(S.has_more,
                        rx.center(rx.hstack(rx.spinner(size="2"),
                                            rx.text("Loading more tickets…", size="2",
                                                    color_scheme="gray"),
                                            spacing="2", align="center"),
                                  padding="16px")),
            ),
        ),
        on_scroll=S.scrolled,
        on_scroll_end=S.scrolled,
        flex="1", min_height="0", overflow_y="auto", overflow_x="hidden", padding="0 12px",
    )


def tickets_content() -> rx.Component:
    return rx.flex(
        rx.flex(header(), filters(), bulk_bar(), list_body(),
                direction="column", flex="1", min_width="0", height="100%"),
        ticket_panel(),
        height="100%",
    )


def tickets_page() -> rx.Component:
    return shell(tickets_content)
