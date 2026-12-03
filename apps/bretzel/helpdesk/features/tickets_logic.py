"""The ticket list's handlers: they write the View, the zones follow."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

from bretzel import redirect, ui

from helpdesk.core import db
from helpdesk.core.domain import PAGE_SIZE, STATUSES, plural
from helpdesk.features.session import me
from helpdesk.features.state import Search, Selection, View, bump


def filters() -> db.Filters:
    """The current page's view, search and filters, as a database query."""
    v = View()
    return db.Filters(
        view=v.view, me=me()["id"], q=v.q,
        statuses=tuple(p for p in v.status.split(",") if p),
        priorities=tuple(p for p in v.priority.split(",") if p),
        assignees=tuple(p for p in v.assignee.split(",") if p),
        sort=v.sort,
    )


def _values(raw: Any) -> list[str]:
    """A multi-select's value: it travels as a JSON array string."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw.startswith("[") else raw.split(",")
        except ValueError:
            raw = []
    return [str(p) for p in raw or () if p]


def _narrowed() -> None:
    """A filter changed: start the list from the top, drop the selection."""
    View().limit = PAGE_SIZE
    Selection().ids = []


def set_search() -> None:
    q = Search().q
    view = View()
    if view.page == "dashboard":
        # The dashboard has nothing to search: the search leads to the list.
        redirect(f"/tickets?q={quote(q)}")
        return
    if view.q != q:
        view.q = q
        _narrowed()


def toggle_status(status: str) -> None:
    view = View()
    current = [s for s in view.status.split(",") if s]
    current = [s for s in current if s != status] if status in current else [*current, status]
    view.status = ",".join(s for s in STATUSES if s in current)
    _narrowed()


def set_priority(priority: Any = None) -> None:
    View().priority = ",".join(_values(priority))
    _narrowed()


def set_assignee(assignee: Any = None) -> None:
    View().assignee = ",".join(_values(assignee))
    _narrowed()


def set_sort(sort: str = "newest") -> None:
    View().sort = sort
    _narrowed()


def clear_filters() -> None:
    view = View()
    view.q = view.status = view.priority = view.assignee = ""
    _narrowed()


def load_more() -> None:
    View().limit += PAGE_SIZE


def toggle_selected(tid: int) -> None:
    # Ticking three boxes quickly sends three requests that each read the
    # list then write it back: without the lock, the last write wins and
    # two ticks are lost.
    with Selection.lock() as sel:
        sel.ids = [i for i in sel.ids if i != tid] if tid in sel.ids else [*sel.ids, tid]


def clear_selection() -> None:
    Selection().ids = []


def bulk_set_status(bulk_status: str = "") -> None:
    sel = Selection()
    if bulk_status not in STATUSES or not sel.ids:
        return
    n = db.bulk_status(list(sel.ids), me()["id"], bulk_status)
    sel.ids = []
    bump()
    ui.notification(f"{plural(n, 'ticket')} updated", color="success")

