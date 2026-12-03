"""The board: four status columns, drag a card (or use its Move to menu)."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Form, HTTPException, Request

from .. import tickets as T
from ..auth import User, current_user
from ..db import get_db
from ..templating import with_ticket
from .common import current_ticket, is_htmx, render, shell_context

router = APIRouter()


def board_url(q: str) -> str:
    return T.ListQuery(q=q).url("/board")


@router.get("/board")
def board_page(request: Request, q: str = "", user: User = Depends(current_user),
               db: sqlite3.Connection = Depends(get_db)):
    q = q.strip()[:200]
    columns = T.board(db, q)
    if is_htmx(request):
        headers = {}
        if not request.query_params.get("live"):
            t = current_ticket(request)
            headers["HX-Push-Url"] = with_ticket(board_url(q), int(t) if t and t.isdigit() else None)
        return render(request, "partials/board.html", headers=headers, columns=columns, q=q)
    return render(request, "board.html", columns=columns, **shell_context(request, db, user, "board", q))


@router.post("/tickets/{tid}/move")
def move(request: Request, tid: int, status: str = Form(...), q: str = Form(""),
         user: User = Depends(current_user), db: sqlite3.Connection = Depends(get_db)):
    if status not in T.STATUSES:
        raise HTTPException(422, "Unknown status")
    T.update_ticket(db, tid, user.id, {"status": status})
    return render(request, "partials/board.html", columns=T.board(db, q.strip()), q=q.strip())
