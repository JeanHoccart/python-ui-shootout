"""The ticket panel (inline edits, replies, delete/undo, attachments) and New ticket."""

from __future__ import annotations

import secrets
import sqlite3
import time
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from starlette.concurrency import run_in_threadpool

from .. import tickets as T
from ..auth import User, current_user
from ..db import connect, get_db
from ..templating import current_url, with_ticket
from .common import form_data, panel_context, render

router = APIRouter()

MAX_FILE = 5 * 1024 * 1024
UNDO_SECONDS = 600
# Deleted tickets waiting for a possible Undo: token -> (expires, user id, snapshot).
# The spec forbids keeping the ticket in the database while it is deleted.
UNDO: dict[str, tuple[float, int, dict]] = {}


def push_ticket(request: Request, tid: int | None) -> dict[str, str]:
    return {"HX-Push-Url": with_ticket(current_url(request), tid)}


# ── open / close ──────────────────────────────────────────────────────────

@router.get("/tickets/{tid}/panel")
def ticket_panel(request: Request, tid: int, part: str = "", user: User = Depends(current_user),
                 db: sqlite3.Connection = Depends(get_db)):
    ctx = panel_context(db, user, tid)
    if part == "live":  # live refresh of the fields and the conversation
        if ctx["ticket"] is None:
            return render(request, "partials/panel.html", **ctx,
                          headers={"HX-Retarget": "#panel-slot", "HX-Reswap": "innerHTML"})
        return render(request, "partials/panel_live.html", **ctx)
    return render(request, "partials/panel.html", headers=push_ticket(request, tid), **ctx)


@router.get("/panel/close")
def close_panel(request: Request, _: User = Depends(current_user)):
    return HTMLResponse("", headers=push_ticket(request, None))


# ── inline edits ──────────────────────────────────────────────────────────

@router.post("/tickets/{tid}/fields")
def save_field(request: Request, tid: int, form=Depends(form_data),
               user: User = Depends(current_user), db: sqlite3.Connection = Depends(get_db)):
    """Save the field that triggered the request; validate every text field shown."""
    field = request.headers.get("HX-Trigger-Name", "")
    posted = {k: str(form.get(k, "")) for k in T.EDITABLE if k in form}
    errors = {}
    if "subject" in posted and (e := T.validate_subject(posted["subject"])):
        errors["subject"] = e
    if "contact_email" in posted and (e := T.validate_email(posted["contact_email"])):
        errors["contact_email"] = e

    changed: list[str] = []
    if field in posted and field not in errors:
        value: object = posted[field].strip()
        if field == "assignee_id":
            value = int(value) if str(value).isdigit() else None
        elif field == "status" and value not in T.STATUSES or field == "priority" and value not in T.PRIORITIES:
            raise HTTPException(422, "Unknown value")
        changed = T.update_ticket(db, tid, user.id, {field: value})

    ctx = panel_context(db, user, tid)
    if ctx["ticket"] is None:
        return render(request, "partials/panel.html", **ctx,
                      headers={"HX-Retarget": "#panel-slot", "HX-Reswap": "innerHTML"})
    ctx["errors"] = errors
    for name in errors:  # keep what the user typed next to its error
        ctx["values"][name] = posted[name]
    return render(request, "partials/panel_live.html", status_code=422 if field in errors else 200,
                  saved=bool(changed) or (field in posted and field not in errors), **ctx)


@router.post("/tickets/{tid}/comments")
def reply(request: Request, tid: int, form=Depends(form_data), user: User = Depends(current_user),
          db: sqlite3.Connection = Depends(get_db)):
    body = str(form.get("body", "")).strip()
    if not body:
        return Response(status_code=204)
    T.add_comment(db, tid, user.id, body[:T.REPLY_MAX])
    return render(request, "partials/panel_live.html", **panel_context(db, user, tid))


# ── delete and undo ───────────────────────────────────────────────────────

@router.post("/tickets/{tid}/delete")
def delete(request: Request, tid: int, user: User = Depends(current_user),
           db: sqlite3.Connection = Depends(get_db)):
    if not user.is_admin:
        raise HTTPException(403, "Only admins can delete tickets")
    snapshot = T.delete_ticket(db, tid)
    if snapshot is None:
        return render(request, "partials/panel.html", **panel_context(db, user, tid))
    now = time.monotonic()
    for token in [t for t, (exp, _, _) in UNDO.items() if exp < now]:
        del UNDO[token]
    token = secrets.token_urlsafe(16)
    UNDO[token] = (now + UNDO_SECONDS, user.id, snapshot)
    return render(request, "partials/toast_oob.html", headers=push_ticket(request, None),
                  toast={"message": f"Ticket #{tid} deleted", "icon": "trash", "undo": token})


@router.post("/undo/{token}")
def undo(request: Request, token: str, user: User = Depends(current_user),
         db: sqlite3.Connection = Depends(get_db)):
    entry = UNDO.get(token)
    if entry is None or entry[1] != user.id:
        return render(request, "partials/toast.html",
                      toast={"message": "This ticket can no longer be restored", "icon": "x-circle"})
    snapshot = entry[2]
    tid = snapshot["tickets"][0][0]
    try:
        T.restore_ticket(db, snapshot)
    except sqlite3.IntegrityError:
        return render(request, "partials/toast.html",
                      toast={"message": f"Could not restore ticket #{tid}", "icon": "x-circle"})
    del UNDO[token]
    return render(request, "partials/toast.html",
                  toast={"message": f"Ticket #{tid} restored", "icon": "arrow-counterclockwise",
                         "link": tid})


# ── attachments ───────────────────────────────────────────────────────────

@router.get("/tickets/{tid}/attachments/{aid}")
def download(tid: int, aid: int, _: User = Depends(current_user),
             db: sqlite3.Connection = Depends(get_db)):
    row = db.execute("SELECT filename, content_type, data FROM attachments WHERE id = ? AND ticket_id = ?",
                     (aid, tid)).fetchone()
    if row is None:
        raise HTTPException(404)
    disposition = f"attachment; filename*=UTF-8''{quote(row['filename'])}"
    return Response(row["data"], media_type=row["content_type"],
                    headers={"Content-Disposition": disposition})


# ── new ticket ────────────────────────────────────────────────────────────

@router.get("/customers")
def customers(request: Request, customer_q: str = "", _: User = Depends(current_user),
              db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("SELECT id, name, email, company FROM customers WHERE name LIKE ? ESCAPE '\\'"
                      " ORDER BY name", (T.like(customer_q.strip()),)).fetchall()
    return render(request, "partials/customer_options.html", customers=rows, customer_q=customer_q)


@router.post("/tickets")
async def create(request: Request, user: User = Depends(current_user)):
    form = await request.form()
    values = {k: str(form.get(k, "")).strip() for k in
              ("subject", "description", "priority", "customer_id", "customer_q", "contact_email")}
    errors: dict[str, str] = {}
    if e := T.validate_subject(values["subject"]):
        errors["subject"] = e
    if e := T.validate_email(values["contact_email"]):
        errors["contact_email"] = e
    if values["priority"] not in T.PRIORITIES:
        values["priority"] = "normal"
    files = []
    for upload in form.getlist("files"):
        if not getattr(upload, "filename", None):
            continue
        data = await upload.read(MAX_FILE + 1)
        if len(data) > MAX_FILE:
            errors["files"] = "File is too large (max 5 MB)"
            break
        files.append((upload.filename, upload.content_type or "application/octet-stream", data))

    def save():
        conn = connect()
        try:
            exists = values["customer_id"].isdigit() and conn.execute(
                "SELECT 1 FROM customers WHERE id = ?", (int(values["customer_id"]),)).fetchone()
            if not exists:
                errors["customer"] = "Choose a customer from the list"
            if errors:
                return None, panel_context(conn, user, 0)
            tid = T.create_ticket(conn, subject=values["subject"], description=values["description"],
                                  priority=values["priority"], customer_id=int(values["customer_id"]),
                                  contact_email=values["contact_email"], files=files)
            return tid, panel_context(conn, user, tid)
        finally:
            conn.close()

    tid, ctx = await run_in_threadpool(save)
    if tid is None:
        return render(request, "partials/new_ticket_errors.html", status_code=422, errors=errors)
    headers = push_ticket(request, tid)
    headers["HX-Trigger"] = "ticket-created"
    return render(request, "partials/new_ticket_created.html", headers=headers,
                  toast={"message": "Ticket created", "icon": "check2-circle"}, **ctx)
