"""The ticket list — ``/tickets`` and its views (SPEC section 5)."""

from __future__ import annotations

from functools import partial

from bretzel import Screen, page, refreshable, ui

from helpdesk.core import db
from helpdesk.core.domain import (
    PRIORITIES,
    SORTS,
    STATUS_COLOR,
    STATUS_ICON,
    STATUSES,
    VIEW_LABEL,
    label,
    plural,
)
from helpdesk.features.export import export_button
from helpdesk.features.panel import open_ticket, ticket_href, ticket_panel
from helpdesk.features.shell import shell
from helpdesk.features.state import Rev, Search, Selection, View
from helpdesk.features.tickets_logic import (
    bulk_set_status,
    clear_filters,
    clear_selection,
    filters,
    load_more,
    set_assignee,
    set_priority,
    set_sort,
    toggle_selected,
    toggle_status,
)
from helpdesk.features.widgets import assignee, highlighted, priority_pill, status_pill, when


@refreshable
def status_filter() -> None:
    """Four toggle buttons; the counts follow the view, search and filters."""
    Rev().n  # every write bumps it: this zone follows the database
    counts = db.status_counts(filters())
    pressed = set(View().status.split(","))
    with ui.hstack(gap="none", attrs={"role": "group", "aria-label": "Status"},
                   classes="max-w-full flex-wrap rounded-field border border-text/10 "
                           "bg-interface p-0.5"):
        for status in STATUSES:
            on = status in pressed
            ui.button(label(status), size="sm", variant="soft" if on else "ghost",
                      color=STATUS_COLOR[status] if on else "muted",
                      icon_left=STATUS_ICON[status],
                      icon_right=ui.text(f"{counts[status]:,}", size="xs",
                                         classes="tabular-nums opacity-70"),
                      on_click=partial(toggle_status, status),
                      attrs={"aria-pressed": "true" if on else "false",
                             "aria-label": f"{label(status)} {counts[status]:,}"})


#: An inline label beside its control: a compact toolbar, still labelled.
INLINE_FIELD = {"root": "flex-row! items-center gap-2 w-auto!",
                "label": "text-xs! text-muted! whitespace-nowrap"}


def filter_bar() -> None:
    view = View()
    users = db.users()
    with ui.hstack(gap="md", wrap=True, align="center"):
        status_filter()
        with ui.form_field(label="Priority", slots=INLINE_FIELD):
            ui.select(name="priority", multiple=True, placeholder="Any",
                      options=[(p, label(p)) for p in PRIORITIES],
                      value=[p for p in view.priority.split(",") if p],
                      on_change=set_priority, size="sm", classes="w-36")
        with ui.form_field(label="Assignee", slots=INLINE_FIELD):
            ui.select(name="assignee", multiple=True, placeholder="Anyone",
                      options=[("none", "Unassigned"),
                               *[(str(u["id"]), u["display_name"]) for u in users]],
                      value=[a for a in view.assignee.split(",") if a],
                      on_change=set_assignee, size="sm", classes="w-40")


def _check(_: object, row: dict):
    tid = row["id"]
    return ui.checkbox(checked=tid in Selection().ids, on_change=partial(toggle_selected, tid),
                       attrs={"aria-label": f"Select ticket #{tid}"})


SUBJECT_LINK = ("h-auto! min-h-0 px-0! py-0.5! justify-start text-left font-medium text-text "
                "whitespace-normal hover:bg-transparent! hover:underline")


def _subject(_: object, row: dict):
    # An <a href> (middle-click opens the ticket in a new tab) whose click
    # is a server action: the list stays, the panel opens beside it.
    return ui.button(highlighted(row["subject"], View().q), variant="ghost", tag="a",
                     on_click=partial(open_ticket, row["id"]),
                     attrs={"href": ticket_href(row["id"])}, classes=SUBJECT_LINK)


COLUMNS = [
    ui.column("select", label="", width="2.5rem", render=_check),
    ui.column("id", label="ID", width="5rem", render=lambda v, row: ui.text(f"#{v}", size="sm",
                                                                           color="muted")),
    ui.column("subject", label="Subject", render=_subject, width="40%"),
    ui.column("customer", label="Customer", width="11rem",
              render=lambda v, row: highlighted(v, View().q, nowrap=True)),
    ui.column("status", label="Status", width="7.5rem", render=lambda v, row: status_pill(v)),
    ui.column("priority", label="Priority", width="7rem", render=lambda v, row: priority_pill(v)),
    ui.column("assignee", label="Assignee",
              render=lambda v, row: assignee(v, row["assignee_id"])),
    ui.column("updated_at", label="Updated", width="7rem", render=lambda v, row: when(v)),
]


#: A phone shows what identifies a ticket and its state.
MOBILE_COLUMNS = [c for c in COLUMNS if c.key in ("select", "id", "subject", "status")]
#: With the panel open beside it, the list keeps its scanning columns;
#: customer and assignee are in the panel.
PANEL_COLUMNS = [c for c in COLUMNS if c.key not in ("customer", "assignee")]


@refreshable
def ticket_list() -> None:
    Rev().n  # every write bumps it: this zone follows the database
    view = View()
    f = filters()
    total = db.count_tickets(f)
    rows = db.list_tickets(f, view.limit)
    sel = Selection()
    with ui.hstack(align="center", wrap=True, gap="md", classes="min-h-10"):
        ui.text(plural(total, "ticket"), size="sm", color="muted", weight="medium")
        if sel.ids:
            with ui.hstack(gap="md", align="center", wrap=True,
                           classes="rounded-field bg-primary/10 px-3 py-1"):
                ui.icon("square-check", size="sm", color="primary")
                ui.text(f"{len(sel.ids)} selected", size="sm", weight="semibold")
                with ui.form_field(label="Set status", slots=INLINE_FIELD):
                    ui.select(name="bulk_status", placeholder="Choose…",
                              options=[(s, label(s)) for s in STATUSES],
                              on_change=bulk_set_status, size="sm", classes="w-36")
                ui.button("Clear", variant="ghost", size="xs", on_click=clear_selection)
        with ui.form_field(label="Sort", slots={**INLINE_FIELD,
                                                "root": INLINE_FIELD["root"] + " ml-auto"}):
            ui.select(name="sort", options=list(SORTS), value=view.sort,
                      on_change=set_sort, size="sm", classes="w-32")
    if not rows:
        with ui.card(padding="lg"):
            ui.empty_state(title="No tickets match these filters", icon="search-x",
                           description="Try another search, or clear the filters.")
            with ui.hstack(justify="center"):
                ui.button("Clear filters", icon_left="x",
                          on_click=[Search().q.set(""), clear_filters])
        return
    columns = (MOBILE_COLUMNS if Screen().is_mobile
               else PANEL_COLUMNS if view.ticket else COLUMNS)
    ui.table(columns=columns, rows=rows, row_key="id", size="sm", classes="overflow-x-auto!")
    if len(rows) < total:
        ui.button(f"Load {min(50, total - len(rows))} more", variant="ghost", size="sm",
                  on_click=load_more, attrs={"hx-trigger": "intersect, click"},
                  classes="self-center")


def list_page(view_key: str) -> None:
    View().view = view_key
    View().page = "tickets"
    Search().q = View().q
    with ui.hstack(gap="none", align="stretch", classes="flex-1 min-h-0 w-full"):
        with ui.vstack(gap="md", classes="flex-1 min-w-0 p-4 md:p-6"):
            with ui.hstack(justify="between", align="center"):
                ui.heading(VIEW_LABEL[view_key], level=1, size="xl")
                export_button()
            filter_bar()
            ticket_list()
        ticket_panel()


@page("/tickets", layout=shell, title="Tickets · Helpdesk")
def tickets_page() -> None:
    list_page("all")


@page("/tickets/{view}", layout=shell, title="Tickets · Helpdesk")
def view_page(view: str) -> None:
    list_page(view if view in VIEW_LABEL else "all")


@page("/", layout=shell, title="Helpdesk")
def home_page() -> None:
    list_page("all")

