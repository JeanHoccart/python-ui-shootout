"""The board — ``/board`` (SPEC section 8).

Four drop zones, one per status. The browser moves the card; the server
receives a :class:`Move`, writes the status (with its event) and bumps
``Rev``, so every other open board follows. Each card also carries a
**Move to** menu, the keyboard alternative to dragging.
"""

from __future__ import annotations

from functools import partial

from bretzel import page, refreshable, ui
from bretzel.components import Move

from helpdesk.core import db
from helpdesk.core.domain import STATUS_COLOR, STATUS_ICON, STATUSES, label
from helpdesk.features.panel import open_ticket, ticket_href, ticket_panel
from helpdesk.features.session import me
from helpdesk.features.shell import shell
from helpdesk.features.state import Rev, Search, View, bump
from helpdesk.features.widgets import avatar, highlighted, priority_pill

GROUP = "ticket"
SUBJECT_LINK = ("h-auto! min-h-0 px-0! py-0! justify-start text-left font-medium text-text "
                "text-sm whitespace-normal leading-snug hover:bg-transparent! hover:underline")


def _set_status(tid: int, status: str) -> None:
    if status in STATUSES and db.update_ticket(tid, me()["id"], status=status):
        bump()


def drop(move: Move) -> None:
    """A card dropped on a column: that column's status, or nothing."""
    try:
        tid = int(move.item_key)
    except ValueError:
        return
    if move.to_zone != move.from_zone:
        _set_status(tid, move.to_zone)


def move_to(tid: int, status: str) -> None:
    _set_status(tid, status)


def card(t: dict, q: str) -> None:
    with ui.card(padding="sm", classes="shadow-xs hover:border-text/25 transition-colors"):
        with ui.vstack(gap="xs"):
            with ui.hstack(justify="between", align="center"):
                ui.text(f"#{t['id']}", size="xs", color="muted", classes="tabular-nums")
                with ui.dropdown(trigger=ui.icon_button(
                        "arrow-right-left", variant="ghost", size="xs",
                        attrs={"aria-label": f"Move #{t['id']} to…"}, tooltip="Move to…"),
                        align="end"):
                    for status in STATUSES:
                        if status != t["status"]:
                            ui.dropdown_item(label=f"Move to {label(status)}",
                                             icon_left=STATUS_ICON[status],
                                             on_click=partial(move_to, t["id"], status))
            ui.button(highlighted(t["subject"], q), variant="ghost", tag="a",
                      on_click=partial(open_ticket, t["id"]),
                      attrs={"href": ticket_href(t["id"])}, classes=SUBJECT_LINK)
            ui.text(t["customer"], size="xs", color="muted", truncate=True)
            with ui.hstack(justify="between", align="center"):
                priority_pill(t["priority"], size="xs")
                avatar(t["assignee"], t["assignee_id"], size="xs")


@refreshable
def columns() -> None:
    Rev().n  # every write bumps it: this zone follows the database
    q = View().q
    data = db.board(q)
    # The columns fill the screen and each one scrolls on its own: the
    # drop target stays in view while a card is dragged.
    with ui.hstack(gap="md", align="stretch",
                   classes="flex-1 min-h-0 w-full overflow-x-auto pb-1"):
        for status in STATUSES:
            total, cards = data[status]
            with ui.vstack(gap="none", tag="section",
                           attrs={"aria-label": f"{label(status)} {total:,}"},
                           classes="flex-1 min-w-[15rem] min-h-0 rounded-box bg-text/4 "
                                   "border border-text/5"):
                with ui.hstack(gap="sm", align="center", classes="px-3 pt-3 pb-2"):
                    ui.icon(STATUS_ICON[status], size="sm", color=STATUS_COLOR[status])
                    ui.heading(label(status), level=2, size="sm")
                    ui.badge(f"{total:,}", size="sm", variant="soft",
                             color=STATUS_COLOR[status])
                with ui.dropzone(name=status, accepts=[GROUP], on_move=drop, color="primary",
                                 classes="flex-1 min-h-0 overflow-y-auto px-2 pb-2"), \
                        ui.vstack(gap="sm"):
                    for t in ui.drag_each(cards, group=GROUP, key="id"):
                        card(t, q)
                    if not cards:
                        ui.text("No tickets here. Drop one.", size="xs", color="muted",
                                classes="py-6 text-center")
                if total > len(cards):
                    ui.text(f"+{total - len(cards):,} more", size="xs", color="muted",
                            classes="px-3 pb-3")


@page("/board", layout=shell, title="Board · Helpdesk")
def board_page() -> None:
    view = View()
    view.page = "board"
    Search().q = view.q
    # The board fills the screen below the 3.5rem top bar.
    with ui.hstack(gap="none", align="stretch", classes="h-[calc(100dvh-3.5rem)] w-full"):
        with ui.vstack(gap="md", classes="flex-1 min-w-0 min-h-0 p-4 md:p-6"):
            with ui.hstack(justify="between", align="center", wrap=True):
                ui.heading("Board", level=1, size="xl")
                ui.text("Drag a card to change its status, or use its Move menu.",
                        size="sm", color="muted")
            columns()
        ticket_panel()
