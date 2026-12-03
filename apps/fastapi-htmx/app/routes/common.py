"""Helpers shared by the route modules."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

from fastapi import Request
from fastapi.responses import HTMLResponse

from .. import tickets as T
from ..auth import User
from ..templating import current_url, templates


async def form_data(request: Request):
    """The parsed form as a multi-dict, for sync endpoints that need repeated keys."""
    return await request.form()


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def render(request: Request, template: str, status_code: int = 200,
           headers: dict[str, str] | None = None, **context: Any) -> HTMLResponse:
    context.setdefault("now", datetime.now(UTC))
    return templates.TemplateResponse(request, template, context, status_code=status_code,
                                      headers=headers)


def shell_context(request: Request, db: sqlite3.Connection, user: User, active: str,
                  q: str = "") -> dict[str, Any]:
    """What every signed-in page needs: the user, the sidebar counts, the open ticket."""
    ctx: dict[str, Any] = {"user": user, "active": active, "q": q,
                           "view_counts": T.view_counts(db, user.id), "users": T.users(db)}
    ticket_param = request.query_params.get("ticket", "")
    if ticket_param:
        ctx.update(panel_context(db, user, ticket_param))
    return ctx


def panel_context(db: sqlite3.Connection, user: User, tid: Any) -> dict[str, Any]:
    tid = int(tid) if str(tid).isdigit() else 0
    ticket = T.get_ticket(db, tid)
    ctx: dict[str, Any] = {"panel_open": True, "ticket_id": tid, "ticket": ticket,
                           "users": T.users(db), "user": user}
    if ticket is not None:
        ctx["timeline"] = T.timeline(db, ticket)
        ctx["attachments"] = T.attachments(db, tid)
        ctx["values"] = {k: ticket[k] for k in T.EDITABLE}
        ctx["errors"] = {}
    return ctx


def open_ticket_in(url: str) -> str | None:
    values = parse_qs(urlsplit(url).query).get("ticket")
    return values[0] if values else None


def current_ticket(request: Request) -> str | None:
    return open_ticket_in(current_url(request))
