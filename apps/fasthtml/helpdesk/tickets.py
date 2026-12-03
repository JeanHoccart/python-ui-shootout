"""The ticket list (SPEC 5): views, search, filters, infinite scroll, bulk status."""

from __future__ import annotations

from urllib.parse import urlsplit

from fasthtml.common import *
from starlette.datastructures import QueryParams

from . import db
from .live import hub
from .ui import SearchInput, Icon, OobToast, Person, PriorityPill, RelTime, Highlight, Shell, StatusPill, STATUS_LABEL, PRIORITY_LABEL

ar = APIRouter()


# ── state helpers ─────────────────────────────────────────────────────────

class Params:
    """Query string and form values together, as one multi-dict."""
    def __init__(self, req, data: dict | None = None):
        self.qp, self.data = req.query_params, data or {}

    def getlist(self, k):
        vals = self.data.get(k)
        vals = [] if vals is None else vals if isinstance(vals, list) else [vals]
        return [str(v) for v in vals] + self.qp.getlist(k)

    def get(self, k, default=None):
        vals = self.getlist(k)
        return vals[0] if vals else default


def state_of(req, data: dict | None = None) -> db.ListState:
    return db.ListState.parse(Params(req, data))


def current_state(req) -> db.ListState:
    """The state of the page the request came from (htmx sends its URL)."""
    url = urlsplit(req.headers.get("hx-current-url", ""))
    state = db.ListState.parse(QueryParams(url.query))
    state.page = url.path.strip("/") if url.path.strip("/") in ("tickets", "board", "dashboard") else "tickets"
    return state


def selected_ids(params) -> list[int]:
    return [int(v) for v in params.getlist("sel") if v.isdigit()]


# ── components ────────────────────────────────────────────────────────────

def StatusToggles(state: db.ListState, counts: dict, oob=False):
    buttons = [Button(Span(cls=f"dot s-{s}"), STATUS_LABEL[s], " ", Span(f"{counts[s]:,}", cls="count"),
                      type="button", id=f"toggle-{s}", aria_pressed="true" if s in state.status else "false",
                      hx_get="/tickets/results", hx_vals={"toggle": s}, hx_include="#filters",
                      hx_target="#results", hx_indicator="#loading")
               for s in db.STATUSES]
    return Div(*buttons, *[Hidden(name="status", value=s) for s in state.status],
               role="group", aria_label="Status", id="status-toggles", cls="status-toggles",
               hx_swap_oob="true" if oob else None)


def MultiSelect(label: str, name: str, choices: list[tuple[str, str]], selected: list[str], icon: str):
    chosen = [text for value, text in choices if value in selected]
    return Details(
        Summary(Icon(icon), Span(label, cls="ms-label"), MultiSummary(name, chosen),
                aria_label=label, aria_haspopup="true"),
        Ul(*[Li(Label(Input(type="checkbox", name=name, value=value, checked=value in selected), text))
             for value, text in choices]),
        cls="dropdown multi", id=f"{name}-filter")


def MultiSummary(name: str, chosen: list[str], oob=False):
    text = "Any" if not chosen else chosen[0] if len(chosen) == 1 else f"{len(chosen)} selected"
    return Span(text, id=f"{name}-summary", cls="ms-value" + (" set" if chosen else ""),
                hx_swap_oob="true" if oob else None)


def assignee_choices():
    return [("none", "Unassigned")] + [(str(u["id"]), u["display_name"]) for u in db.users()]


PRIORITY_CHOICES = [(p, PRIORITY_LABEL[p]) for p in db.PRIORITIES]


def Toolbar(state: db.ListState, counts: dict, oob=False):
    return Form(
        Hidden(name="view", value=state.view), Hidden(name="page", value="tickets"),
        StatusToggles(state, counts),
        MultiSelect("Priority", "priority", PRIORITY_CHOICES, state.priority, "flame"),
        MultiSelect("Assignee", "assignee", assignee_choices(), state.assignee, "user-round"),
        Div(Label("Sort", fr="sort"),
            Select(*[Option(text, value=v, selected=v == state.sort) for v, text in db.SORTS.items()],
                   id="sort", name="sort"),
            cls="sort"),
        Div(cls="spacer"),
        Button(Icon("download"), Span("Export CSV", cls="label"), type="button", aria_label="Export CSV", hx_post="/export", hx_target="#export-status",
               hx_swap="outerHTML", cls="secondary outline export"),
        id="filters", cls="toolbar", hx_get="/tickets/results", hx_trigger="change", hx_target="#results",
        hx_indicator="#loading", hx_disinherit="*", hx_swap_oob="true" if oob else None)


def ResultCount(n: int, oob=False):
    return Span(f"{n:,} ticket" + ("" if n == 1 else "s"), id="result-count", cls="result-count",
                hx_swap_oob="true" if oob else None)


def BulkBar(sel: list[int], oob=False):
    if not sel:
        return Div(id="bulkbar", cls="bulkbar", hx_swap_oob="true" if oob else None)
    return Div(Strong(f"{len(sel)} selected"),
               Label("Set status", fr="bulk-status", cls="sr-only"),
               Select(Option("Set status…", value="", selected=True, disabled=True),
                      *[Option(STATUS_LABEL[s], value=s) for s in db.STATUSES],
                      id="bulk-status", name="bulk_status", aria_label="Set status", hx_post="/tickets/bulk",
                      hx_trigger="change", hx_include="#filters, .row-check:checked", hx_target="#results",
                      hx_vals="js:{limit: loadedRows()}"),
               Button("Clear selection", type="button", cls="secondary outline small", hx_get="/tickets/selection",
                      hx_target="#bulkbar", hx_swap="outerHTML", onclick=(
                          "document.querySelectorAll('.row-check:checked').forEach(c => c.checked = false)")),
               id="bulkbar", cls="bulkbar active", hx_swap_oob="true" if oob else None)


def Row(r, state: db.ListState, sel: set[int]):
    tid = r["id"]
    href = state.url(ticket=tid)
    return Tr(
        Td(Input(type="checkbox", name="sel", value=tid, cls="row-check", checked=tid in sel,
                 aria_label=f"Select ticket #{tid}", hx_get="/tickets/selection",
                 hx_include=".row-check:checked", hx_target="#bulkbar", hx_swap="outerHTML"), cls="check"),
        Td(f"#{tid}", cls="tid"),
        Td(A(Highlight(r["subject"], state.q), href=href, hx_get=f"/tickets/{tid}/panel", hx_target="#panel",
             hx_swap="outerHTML", hx_push_url=href, cls="subject", title=r["subject"]), cls="subject-cell"),
        Td(Highlight(r["customer"], state.q), cls="customer"),
        Td(StatusPill(r["status"])),
        Td(PriorityPill(r["priority"])),
        Td(Person(r["assignee"]), cls="assignee"),
        Td(RelTime(r["updated_at"]), cls="updated"),
        id=f"row-{tid}", data_id=tid, cls="selected" if tid in sel else None)


def Sentinel(state: db.ListState, offset: int):
    """Scrolling it into view loads the next page (htmx infinite scroll)."""
    qs = state.url().partition("?")[2]
    return Tr(Td(Span(aria_busy="true"), " Loading more tickets…", colspan=8),
              hx_get=f"/tickets/page?offset={offset}" + (f"&{qs}" if qs else ""),
              hx_trigger="intersect once", hx_swap="outerHTML", cls="sentinel")


def RowsAndMore(state, rows, offset, total, sel):
    out = [Row(r, state, sel) for r in rows]
    if offset + len(rows) < total:
        out.append(Sentinel(state, offset + len(rows)))
    return out


def Results(state: db.ListState, me: int, limit: int = db.PAGE, sel=()):
    total = db.count(state, me)
    if total == 0:
        return total, Div(Icon("search", cls="big"), H3("No tickets match these filters"),
                          P("Try a different search or fewer filters, or start over with every ticket."),
                          Button(Icon("funnel-x"), "Clear filters", hx_get="/tickets/results?clear=1",
                                 hx_include="#filters", hx_target="#results"),
                          cls="empty-state")
    rows = db.rows(state, me, 0, max(limit, db.PAGE))
    cols = {"ID": "tid", "Subject": "subject-cell", "Customer": "customer", "Status": "status",
            "Priority": "priority", "Assignee": "assignee", "Updated": "updated"}
    return total, Table(
        Thead(Tr(Th(aria_label="Selection", cls="check"), *[Th(c, cls=k) for c, k in cols.items()])),
        Tbody(*RowsAndMore(state, rows, 0, total, set(sel)), id="rows"),
        cls="tickets striped")


def ListPage(state: db.ListState, user):
    me = user["id"]
    total, results = Results(state, me)
    return Div(
        Toolbar(state, db.status_counts(state, me)),
        Div(ResultCount(total), BulkBar([]), Div(id="export-status"), cls="resultbar"),
        Div(Div(results, id="results", hx_get="/tickets/results", hx_trigger="sse:changed delay:150ms",
                hx_include="#filters, .row-check:checked", hx_vals="js:{live: 1, limit: loadedRows()}", hx_disinherit="*"),
            id="scroller", cls="scroller"),
        cls="list-page")


def results_response(req, state: db.ListState, user, *, limit=db.PAGE, sel=(), push=True, extra=()):
    me = user["id"]
    total, results = Results(state, me, limit, sel)
    parts = [results, ResultCount(total, oob=True), StatusToggles(state, db.status_counts(state, me), oob=True),
             MultiSummary("priority", [PRIORITY_LABEL[p] for p in state.priority], oob=True),
             MultiSummary("assignee", [t for v, t in assignee_choices() if v in state.assignee], oob=True),
             BulkBar(list(sel), oob=True), *extra]
    if push:
        state.ticket = current_state(req).ticket
        parts.append(HtmxResponseHeaders(push_url=state.url()))
    return tuple(parts)


# ── routes ────────────────────────────────────────────────────────────────

@ar("/")
def get():
    return Redirect("/tickets")


@ar("/tickets")
def get(req, auth):
    from .panel import panel_for
    state = state_of(req)
    return Shell(auth, state, ListPage(state, auth), active=state.view,
                 panel=panel_for(state.ticket, auth) if state.ticket else None)


@ar("/tickets/results")
def get(req, auth, toggle: str = "", clear: bool = False, live: bool = False, limit: int = db.PAGE):
    params = Params(req)
    state = state_of(req)
    if toggle in db.STATUSES:
        state.status = [s for s in db.STATUSES if (s in state.status) != (s == toggle)]
    extra = ()
    if clear:
        state = db.ListState(view=state.view, sort=state.sort)
        extra = (Toolbar(state, db.status_counts(state, auth["id"]), oob=True),
                 SearchInput(state, oob=True))
    sel = selected_ids(params) if live else []
    return results_response(req, state, auth, limit=min(limit, 2000) if live else db.PAGE, sel=sel,
                            push=not live, extra=extra)


@ar("/tickets/page")
def get(req, auth, offset: int = 0):
    state = state_of(req)
    total = db.count(state, auth["id"])
    return tuple(RowsAndMore(state, db.rows(state, auth["id"], offset), offset, total, set()))


@ar("/tickets/selection")
def get(req):
    return BulkBar(selected_ids(Params(req)))


@ar("/tickets/bulk")
def post(req, auth, data: dict, bulk_status: str = "", limit: int = db.PAGE):
    params = Params(req, data)
    ids = selected_ids(params)
    state = state_of(req, data)
    if bulk_status not in db.STATUSES or not ids:
        return results_response(req, state, auth, limit=limit, sel=ids, push=False)
    db.bulk_status(ids, bulk_status, auth["id"])
    hub.publish(*ids)
    n = len(ids)
    return results_response(req, state, auth, limit=limit, push=False,
                            extra=(OobToast(f"{n} ticket{'s' if n != 1 else ''} updated"),))


@ar("/nav")
def get(auth, active: str = "all"):
    from .ui import Sidebar
    return Sidebar(auth["id"], active)
