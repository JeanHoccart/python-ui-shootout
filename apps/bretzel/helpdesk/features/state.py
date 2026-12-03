"""The helpdesk's states — who changes each one decides its scope.

- :class:`Rev` is the DATABASE's revision, an ``AppState`` bumped by every
  write. It is the only thing broadcast: a zone that lists it in
  ``broadcast=`` is refetched by every other open tab when anyone writes.
- :class:`View` is what THIS page shows: the view, the search, the
  filters, the sort and the open ticket. It is addressable, so the URL
  carries it and Back walks through it. Multi-value filters are stored as
  comma-joined strings, because a URL field is a scalar.
- The ``ClientState`` classes are drafts and purely visual state: they
  live in the browser and survive a re-render pushed by another user.
"""

from __future__ import annotations

from bretzel.state import AppState, ClientState, PageState, field, validator

from helpdesk.core.domain import PAGE_SIZE, PRIORITIES, SORTS, STATUSES, VIEWS

_VIEW_KEYS = {key for key, _, _ in VIEWS}
_SORT_KEYS = {key for key, _ in SORTS}


def _csv(value: str, allowed: tuple[str, ...] | None = None) -> str:
    parts = [p for p in value.split(",") if p and (allowed is None or p in allowed)]
    return ",".join(dict.fromkeys(parts))


class Rev(AppState):
    """Bumped after every write; the signal every live zone listens to."""

    n: int = field(default=0, merge="add")


def bump() -> None:
    Rev().n += 1


class View(PageState):
    """The screen, in the address: ``/tickets/mine?q=vpn&status=open&ticket=42``.

    The view itself is the path (each view is a route, so the sidebar
    highlights it); everything else is a query parameter.
    """

    view: str = field(default="all")
    q: str = field(default="")
    status: str = field(default="")
    priority: str = field(default="")
    assignee: str = field(default="")
    sort: str = field(default="newest")
    ticket: int = field(default=0)
    #: How many rows the infinite list has revealed — not in the URL.
    limit: int = field(default=PAGE_SIZE)
    #: Which screen this is ("tickets", "board", "dashboard") — not in the URL.
    page: str = field(default="")
    #: Dashboard range, in days.
    days: int = field(default=30)

    URL = {"q": "q", "status": "status", "priority": "priority",
           "assignee": "assignee", "sort": "sort", "ticket": "ticket", "days": "days"}

    @validator("view")
    def _view(self, value: str) -> str:
        return value if value in _VIEW_KEYS else "all"

    @validator("sort")
    def _sort(self, value: str) -> str:
        return value if value in _SORT_KEYS else "newest"

    @validator("status")
    def _status(self, value: str) -> str:
        return _csv(value, STATUSES)

    @validator("priority")
    def _priority(self, value: str) -> str:
        return _csv(value, PRIORITIES)

    @validator("assignee")
    def _assignee(self, value: str) -> str:
        return _csv(value)

    @validator("days")
    def _days(self, value: int) -> int:
        return value if value in (7, 30, 90) else 30


class Selection(PageState):
    """The ticked rows of the list (ids), for the bulk action."""

    ids: list[int] = field(default_factory=list)


class Search(ClientState):
    """What is typed in the top bar's search box."""

    q: str = field(default="")


class PanelState(PageState):
    """The open panel's feedback: validation errors, the Saved mark, and
    which server values the field drafts were last seeded from."""

    subject_error: str = field(default="")
    email_error: str = field(default="")
    saved: bool = field(default=False)
    seeded: str = field(default="")


class FieldDraft(ClientState):
    """The open ticket's subject and contact email, as typed.

    A ``ClientState``: another user's change re-renders the panel, and a
    value living in the browser survives that morph.
    """

    subject: str = field(default="")
    email: str = field(default="")


class ReplyDraft(ClientState):
    """The reply being written — its own class, because the server seeds
    :class:`FieldDraft` and a seed sends the whole object back."""

    text: str = field(default="")


class Toast(PageState):
    """The Undo notification after a delete (``ui.notification`` has no
    action button)."""

    message: str = field(default="")
    token: str = field(default="")


class NewDraft(ClientState):
    """The New ticket dialog's fields."""

    subject: str = field(default="")
    description: str = field(default="")
    email: str = field(default="")
