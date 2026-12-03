"""The ticket list: full page, filter updates, infinite scroll, bulk status."""

from __future__ import annotations

import json
import sqlite3

from fastapi import APIRouter, Depends, Request

from .. import tickets as T
from ..auth import User, current_user
from ..db import get_db
from ..templating import plural, with_ticket
from .common import current_ticket, form_data, is_htmx, render, shell_context

router = APIRouter()

LIVE_LIMIT = 2000  # rows re-rendered by a live refresh (what the user scrolled to)


def selected_ids(params) -> set[int]:
    return {int(v) for v in params.getlist("ids") if v.isdigit()}


def list_fragment(request: Request, db: sqlite3.Connection, user: User, lq: T.ListQuery, *,
                  limit: int = T.PAGE_SIZE, selected: set[int] = frozenset(),
                  headers: dict[str, str] | None = None, **extra):
    """Rows for #rows plus out-of-band updates of the list header."""
    result = T.list_tickets(db, lq, user.id, limit=limit)
    return render(request, "partials/list_update.html", headers=headers, lq=lq, result=result,
                  offset=0, selected=selected, users=T.users(db),
                  open_id=current_ticket(request), **extra)


@router.get("/tickets")
def tickets_page(request: Request, user: User = Depends(current_user),
                 db: sqlite3.Connection = Depends(get_db)):
    lq = T.ListQuery.parse(request.query_params)
    if is_htmx(request):
        if request.query_params.get("live"):
            limit = min(int(request.query_params.get("limit") or T.PAGE_SIZE), LIVE_LIMIT)
            return list_fragment(request, db, user, lq, limit=max(limit, T.PAGE_SIZE),
                                 selected=selected_ids(request.query_params))
        # A filter change: keep the open ticket in the new URL.
        push = with_ticket(lq.url(), int(t) if (t := current_ticket(request)) and t.isdigit() else None)
        return list_fragment(request, db, user, lq, headers={"HX-Push-Url": push})

    ctx = shell_context(request, db, user, active=lq.view, q=lq.q)
    result = T.list_tickets(db, lq, user.id)
    return render(request, "tickets.html", lq=lq, result=result, offset=0, selected=set(),
                  open_id=request.query_params.get("ticket"), **ctx)


@router.get("/tickets/rows")
def more_rows(request: Request, offset: int = 0, user: User = Depends(current_user),
              db: sqlite3.Connection = Depends(get_db)):
    """The next page for infinite scroll."""
    lq = T.ListQuery.parse(request.query_params)
    result = T.list_tickets(db, lq, user.id, offset=max(0, offset))
    return render(request, "partials/rows.html", lq=lq, result=result, offset=offset,
                  selected=set(), open_id=current_ticket(request))


@router.post("/tickets/bulk")
def bulk_status(request: Request, form=Depends(form_data), user: User = Depends(current_user),
                db: sqlite3.Connection = Depends(get_db)):
    lq = T.ListQuery.parse(form)
    ids = sorted(selected_ids(form))
    status = form.get("set_status", "")
    if status not in T.STATUSES or not ids:
        return list_fragment(request, db, user, lq, selected=set(ids))
    T.bulk_status(db, ids, status, user.id)
    limit = min(int(form.get("limit") or T.PAGE_SIZE), LIVE_LIMIT)
    message = f"{plural(len(ids), 'ticket')} updated"
    return list_fragment(request, db, user, lq, limit=max(limit, T.PAGE_SIZE),
                         headers={"HX-Trigger": json.dumps({"selection-cleared": True})},
                         toast={"message": message, "icon": "check2-circle"})
