"""The board (SPEC 8): four status columns, drag and drop (SortableJS) or a Move to menu."""

from __future__ import annotations

from fasthtml.common import *

from . import db
from .live import hub
from .panel import panel_for
from .tickets import state_of
from .ui import Avatar, Icon, PriorityPill, Shell, STATUS_LABEL

ar = APIRouter()


def Card(r, state: db.ListState):
    tid, status = r["id"], r["status"]
    href = state.url(ticket=tid)
    return Article(
        Div(Span(f"#{tid}", cls="tid"), PriorityPill(r["priority"]), cls="card-top"),
        A(r["subject"], href=href, hx_get=f"/tickets/{tid}/panel", hx_target="#panel", hx_swap="outerHTML",
          hx_push_url=href, cls="card-subject", draggable="false"),
        Div(Span(r["customer"], cls="muted customer"),
            Select(Option("Move to…", value="", selected=True, disabled=True),
                   *[Option(STATUS_LABEL[s], value=s) for s in db.STATUSES if s != status],
                   name="status", aria_label=f"Move #{tid} to", cls="move", hx_post="/board/move",
                   hx_vals={"id": tid}, hx_trigger="change", hx_target="#board", hx_include="#filters"),
            Avatar(r["assignee"], "sm"),
            cls="card-foot"),
        id=f"card-{tid}", data_id=tid, cls="card", title=r["assignee"] or "Unassigned")


def Columns(state: db.ListState):
    cols = []
    for s, (total, cards) in db.board(state.q).items():
        more = total - len(cards)
        cols.append(Section(
            Header(H2(Span(cls=f"dot s-{s}"), STATUS_LABEL[s], id=f"col-{s}"), Span(f"{total:,}", cls="count")),
            Div(*[Card(r, state) for r in cards], cls="cards", data_status=s),
            Footer(A(f"+{more:,} more", href=db.ListState(q=state.q, status=[s]).url())) if more > 0 else
            (None if cards else P("No tickets here. Drag a card in to move it.", cls="muted empty-column")),
            aria_labelledby=f"col-{s}", cls=f"column s-{s}"))
    return tuple(cols)


@ar("/board")
def get(req, auth):
    state = state_of(req)
    state.page = "board"
    return Shell(auth, state,
                 Form(Hidden(name="page", value="board"), id="filters", cls="hidden-form"),
                 Div(Hgroup(H1("Board"), P("Drag a card to change its status, or use its Move to menu.")),
                     cls="page-head"),
                 Div(*Columns(state), id="board", cls="board", hx_get="/board/columns?live=1",
                     hx_include="#filters", hx_target="this", hx_disinherit="*",
                     hx_trigger="sse:changed[!document.querySelector('.sortable-chosen')] delay:200ms"),
                 active="board", panel=panel_for(state.ticket, auth) if state.ticket else None)


@ar("/board/columns")
def get(req, live: bool = False):
    state = state_of(req)
    state.page = "board"
    if live:
        return Columns(state)
    from .tickets import current_state
    state.ticket = current_state(req).ticket
    return *Columns(state), HtmxResponseHeaders(push_url=state.url())


@ar("/board/move")
def post(req, auth, data: dict, id: int, status: str):
    if status in db.STATUSES:
        if db.update_ticket(id, auth["id"], status=status):
            hub.publish(id)
    state = state_of(req, data)
    state.page = "board"
    return Columns(state)
