"""Tickets: list with filters, detail, inline edits, bulk status, replies, create, delete/undo,
attachments and the (deliberately slow) CSV export."""

from __future__ import annotations

import asyncio
import csv
import io
import secrets
import sqlite3
import time
from collections.abc import AsyncIterator
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .auth import AdminUser, CurrentUser
from .db import Db, connect, now_iso, write_tx
from .schemas import (EMAIL_ERROR, SUBJECT_ERROR, Attachment, BulkStatusIn, BulkStatusOut, CommentIn,
                      Created, Deleted, Facets, Priority, Sort, Status, TicketDetail, TicketPage,
                      TicketPatch, TicketRow, TimelineItem, View, check_email, check_subject)

router = APIRouter(prefix="/api", tags=["tickets"])

MAX_FILE = 5 * 1024 * 1024
PAGE_MAX = 200

FROM = ("FROM tickets t JOIN customers c ON c.id = t.customer_id "
        "LEFT JOIN users u ON u.id = t.assignee_id")
ROW_COLUMNS = ("t.id, t.subject, t.status, t.priority, t.customer_id, c.name AS customer_name, "
               "t.assignee_id, u.display_name AS assignee_name, t.created_at, t.updated_at")
ORDER = {
    "newest": "t.created_at DESC, t.id DESC",
    "oldest": "t.created_at ASC, t.id ASC",
    "priority": ("CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END, "
                 "t.created_at DESC, t.id DESC"),
}


# ── filters ───────────────────────────────────────────────────────────────

class TicketFilters(BaseModel):
    """A view preset narrowed by search and filters; shared by list, facets and export."""

    view: View = "all"
    q: str = ""
    status: list[Status] = []
    priority: list[Priority] = []
    assignee: list[str] = Field(default=[], description="'unassigned' or user ids")
    sort: Sort = "newest"


Filters = Annotated[TicketFilters, Query()]


def where(f: TicketFilters, uid: int, *, with_status: bool = True) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    active = "t.status IN ('open', 'pending')"
    if f.view == "mine":
        clauses.append(f"t.assignee_id = ? AND {active}")
        params.append(uid)
    elif f.view == "unassigned":
        clauses.append(f"t.assignee_id IS NULL AND {active}")
    elif f.view == "urgent":
        clauses.append(f"t.priority = 'urgent' AND {active}")
    if q := f.q.strip():
        clauses.append("(instr(lower(t.subject), lower(?)) > 0 OR instr(lower(c.name), lower(?)) > 0)")
        params += [q, q]
    if with_status and f.status:
        clauses.append(f"t.status IN ({','.join('?' * len(f.status))})")
        params += f.status
    if f.priority:
        clauses.append(f"t.priority IN ({','.join('?' * len(f.priority))})")
        params += f.priority
    if f.assignee:
        ids = [int(a) for a in f.assignee if a.isdigit()]
        parts = ["t.assignee_id IS NULL"] if "unassigned" in f.assignee else []
        if ids:
            parts.append(f"t.assignee_id IN ({','.join('?' * len(ids))})")
            params += ids
        clauses.append("(" + " OR ".join(parts or ["0"]) + ")")
    return (" AND ".join(clauses) or "1=1"), params


def row(r: sqlite3.Row) -> TicketRow:
    return TicketRow(**dict(r))


# ── reading ───────────────────────────────────────────────────────────────

@router.get("/tickets")
def list_tickets(f: Filters, db: Db, user: CurrentUser,
                 offset: Annotated[int, Query(ge=0)] = 0,
                 limit: Annotated[int, Query(ge=1, le=PAGE_MAX)] = 50) -> TicketPage:
    clause, params = where(f, user.id)
    total = db.execute(f"SELECT count(*) {FROM} WHERE {clause}", params).fetchone()[0]
    rows = db.execute(f"SELECT {ROW_COLUMNS} {FROM} WHERE {clause} ORDER BY {ORDER[f.sort]} LIMIT ? OFFSET ?",
                      [*params, limit, offset]).fetchall()
    return TicketPage(total=total, items=[row(r) for r in rows])


@router.get("/tickets/facets")
def facets(f: Filters, db: Db, user: CurrentUser) -> Facets:
    """Status counts among tickets matching everything but the status filter."""
    clause, params = where(f, user.id, with_status=False)
    counts = dict(db.execute(f"SELECT t.status, count(*) {FROM} WHERE {clause} GROUP BY t.status", params).fetchall())
    return Facets(status={s: counts.get(s, 0) for s in ("open", "pending", "resolved", "closed")})


DISPLAY_FIELD = {"assignee_id": "assignee", "contact_email": "contact email"}


def display_value(field: str, value: str, users: dict[str, str]) -> str:
    if value == "":
        return "—"
    if field == "assignee_id":
        return users.get(value, f"user {value}")
    if field in ("status", "priority"):
        return value.capitalize()
    return value


def load_detail(db: sqlite3.Connection, tid: int) -> TicketDetail:
    t = db.execute(f"SELECT {ROW_COLUMNS}, t.description, t.contact_email, c.email AS customer_email, "
                   f"c.company AS customer_company {FROM} WHERE t.id = ?", (tid,)).fetchone()
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    users = {str(r[0]): r[1] for r in db.execute("SELECT id, display_name FROM users")}
    timeline = [TimelineItem(kind="description", id="d", at=t["created_at"], author=t["customer_name"],
                             author_role="customer", body=t["description"])]
    for c in db.execute("SELECT id, user_id, body, created_at FROM comments WHERE ticket_id = ?", (tid,)):
        timeline.append(TimelineItem(kind="comment", id=f"c{c['id']}", at=c["created_at"],
                                     author=users.get(str(c["user_id"]), "Someone"), author_role="user",
                                     body=c["body"]))
    for e in db.execute("SELECT id, at, user_id, field, old_value, new_value FROM ticket_events "
                        "WHERE ticket_id = ?", (tid,)):
        timeline.append(TimelineItem(kind="event", id=f"e{e['id']}", at=e["at"],
                                     author=users.get(str(e["user_id"]), "Someone"), author_role="user",
                                     field=DISPLAY_FIELD.get(e["field"], e["field"]),
                                     old_value=display_value(e["field"], e["old_value"], users),
                                     new_value=display_value(e["field"], e["new_value"], users)))
    order = {"description": 0, "event": 1, "comment": 2}
    timeline.sort(key=lambda i: (i.at, order[i.kind], int(i.id[1:] or 0)))
    attachments = [Attachment(**dict(a)) for a in db.execute(
        "SELECT id, filename, content_type, size, uploaded_at FROM attachments WHERE ticket_id = ? ORDER BY id",
        (tid,))]
    return TicketDetail(**dict(t), attachments=attachments, timeline=timeline)


@router.get("/tickets/{tid}")
def get_ticket(tid: int, db: Db, user: CurrentUser) -> TicketDetail:
    return load_detail(db, tid)


@router.get("/attachments/{aid}")
def download_attachment(aid: int, db: Db, user: CurrentUser) -> Response:
    a = db.execute("SELECT filename, content_type, data FROM attachments WHERE id = ?", (aid,)).fetchone()
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attachment not found")
    fallback = a["filename"].encode("ascii", "replace").decode().replace('"', "")
    disposition = f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(a['filename'])}"
    return Response(a["data"], media_type=a["content_type"],
                    headers={"Content-Disposition": disposition, "X-Content-Type-Options": "nosniff"})


# ── writing ───────────────────────────────────────────────────────────────

def apply_changes(db: sqlite3.Connection, tid: int, uid: int, changes: dict[str, Any], at: str) -> bool:
    """Write the fields that really change, with one ticket_events row each. Inside a write_tx."""
    current = db.execute("SELECT subject, status, priority, assignee_id, contact_email FROM tickets WHERE id = ?",
                         (tid,)).fetchone()
    if current is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    diff = {k: v for k, v in changes.items() if current[k] != v}
    if not diff:
        return False
    sets = ", ".join(f"{k} = ?" for k in diff)
    db.execute(f"UPDATE tickets SET {sets}, updated_at = ? WHERE id = ?", [*diff.values(), at, tid])
    raw = lambda v: "" if v is None else str(v)  # noqa: E731
    db.executemany("INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value) "
                   "VALUES (?, ?, ?, ?, ?, ?)",
                   [(tid, at, uid, k, raw(current[k]), raw(v)) for k, v in diff.items()])
    return True


@router.patch("/tickets/{tid}")
def update_ticket(tid: int, patch: TicketPatch, db: Db, user: CurrentUser) -> TicketDetail:
    changes = patch.model_dump(include=patch.model_fields_set)
    if "assignee_id" in changes and changes["assignee_id"] is not None:
        if db.execute("SELECT 1 FROM users WHERE id = ?", (changes["assignee_id"],)).fetchone() is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown assignee")
    for key in ("subject", "status", "priority", "contact_email"):
        if key in changes and changes[key] is None:
            del changes[key]
    with write_tx(db):
        apply_changes(db, tid, user.id, changes, now_iso())
    return load_detail(db, tid)


@router.post("/tickets/bulk-status")
def bulk_status(body: BulkStatusIn, db: Db, user: CurrentUser) -> BulkStatusOut:
    at = now_iso()
    updated = 0
    with write_tx(db):
        for tid in dict.fromkeys(body.ids):
            if db.execute("SELECT 1 FROM tickets WHERE id = ?", (tid,)).fetchone():
                apply_changes(db, tid, user.id, {"status": body.status}, at)
                updated += 1
    return BulkStatusOut(updated=updated)


@router.post("/tickets/{tid}/comments", status_code=status.HTTP_201_CREATED)
def add_comment(tid: int, body: CommentIn, db: Db, user: CurrentUser) -> TimelineItem:
    at = now_iso()
    with write_tx(db):
        if db.execute("UPDATE tickets SET updated_at = ? WHERE id = ?", (at, tid)).rowcount == 0:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
        cid = db.execute("INSERT INTO comments (ticket_id, user_id, body, created_at) VALUES (?, ?, ?, ?)",
                         (tid, user.id, body.body, at)).lastrowid
    return TimelineItem(kind="comment", id=f"c{cid}", at=at, author=user.display_name, author_role="user",
                        body=body.body)


@router.post("/tickets", status_code=status.HTTP_201_CREATED)
def create_ticket(db: Db, user: CurrentUser,
                  subject: Annotated[str, Form()],
                  customer_id: Annotated[int, Form()],
                  contact_email: Annotated[str, Form()],
                  priority: Annotated[Priority, Form()] = "normal",
                  description: Annotated[str, Form()] = "",
                  files: Annotated[list[UploadFile], File()] = []) -> Created:  # noqa: B006
    errors: dict[str, str] = {}
    try:
        subject = check_subject(subject)
    except ValueError:
        errors["subject"] = SUBJECT_ERROR
    try:
        contact_email = check_email(contact_email)
    except ValueError:
        errors["contact_email"] = EMAIL_ERROR
    if db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone() is None:
        errors["customer_id"] = "Choose a customer"
    blobs: list[tuple[str, str, bytes]] = []
    for f in files:
        data = f.file.read(MAX_FILE + 1)
        if len(data) > MAX_FILE:
            errors["files"] = "File is too large (max 5 MB)"
        blobs.append((f.filename or "file", f.content_type or "application/octet-stream", data))
    if errors:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, errors)
    at = now_iso()
    with write_tx(db):
        tid = db.execute("INSERT INTO tickets (subject, description, status, priority, customer_id, assignee_id, "
                         "contact_email, created_at, updated_at) VALUES (?, ?, 'open', ?, ?, NULL, ?, ?, ?)",
                         (subject, description.strip(), priority, customer_id, contact_email, at, at)).lastrowid
        db.executemany("INSERT INTO attachments (ticket_id, filename, content_type, size, data, uploaded_at) "
                       "VALUES (?, ?, ?, ?, ?, ?)", [(tid, n, ct, len(d), d, at) for n, ct, d in blobs])
    assert tid is not None
    return Created(id=tid)


# ── delete and undo ───────────────────────────────────────────────────────
# The deleted rows leave the database at once; their snapshot waits here for an Undo.
# In memory, so this assumes one server process (see README).

TRASH: dict[str, tuple[float, dict[str, list[dict[str, Any]]]]] = {}
TRASH_TTL = 60 * 60


def snapshot(db: sqlite3.Connection, tid: int) -> dict[str, list[dict[str, Any]]]:
    tables = {"tickets": "id", "ticket_events": "ticket_id", "comments": "ticket_id", "attachments": "ticket_id"}
    return {table: [dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE {col} = ?", (tid,))]
            for table, col in tables.items()}


@router.delete("/tickets/{tid}")
def delete_ticket(tid: int, db: Db, user: AdminUser) -> Deleted:
    with write_tx(db):
        snap = snapshot(db, tid)
        if not snap["tickets"]:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
        for table in ("attachments", "comments", "ticket_events"):
            db.execute(f"DELETE FROM {table} WHERE ticket_id = ?", (tid,))
        db.execute("DELETE FROM tickets WHERE id = ?", (tid,))
    now = time.monotonic()
    for token in [k for k, (t, _) in TRASH.items() if now - t > TRASH_TTL]:
        del TRASH[token]
    token = secrets.token_urlsafe(16)
    TRASH[token] = (now, snap)
    return Deleted(undo_token=token)


@router.post("/trash/{token}/restore")
def restore_ticket(token: str, db: Db, user: AdminUser) -> Created:
    entry = TRASH.pop(token, None)
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nothing to undo")
    snap = entry[1]
    tid = snap["tickets"][0]["id"]
    try:
        with write_tx(db):
            for table in ("tickets", "ticket_events", "comments", "attachments"):
                for r in snap[table]:
                    cols = ", ".join(r)
                    db.execute(f"INSERT INTO {table} ({cols}) VALUES ({','.join('?' * len(r))})", list(r.values()))
    except sqlite3.IntegrityError:
        TRASH[token] = entry
        raise HTTPException(status.HTTP_409_CONFLICT, f"Ticket #{tid} cannot be restored: its id was reused")
    return Created(id=tid)


# ── export ────────────────────────────────────────────────────────────────

EXPORT_HEADER = ["id", "subject", "customer", "status", "priority", "assignee", "created_at", "updated_at"]
CHUNK = 500


@router.get("/export.csv", response_class=StreamingResponse)
async def export_csv(f: Filters, user: CurrentUser) -> StreamingResponse:
    """Every matching ticket, in the list's order; 500-row chunks with a 100 ms pause after each."""

    def fetch() -> list[tuple[Any, ...]]:
        conn = connect()
        try:
            clause, params = where(f, user.id)
            return conn.execute(
                f"SELECT t.id, t.subject, c.name, t.status, t.priority, coalesce(u.username, ''), t.created_at, "
                f"t.updated_at {FROM} WHERE {clause} ORDER BY {ORDER[f.sort]}", params).fetchall()
        finally:
            conn.close()

    rows = await asyncio.to_thread(fetch)

    async def stream() -> AsyncIterator[str]:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(EXPORT_HEADER)
        yield buf.getvalue()
        for start in range(0, len(rows), CHUNK):
            buf.seek(0)
            buf.truncate()
            writer.writerows(rows[start:start + CHUNK])
            yield buf.getvalue()
            await asyncio.sleep(0.1)

    return StreamingResponse(stream(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="tickets.csv"',
        "X-Total-Count": str(len(rows)),
        "Cache-Control": "no-store",
    })
