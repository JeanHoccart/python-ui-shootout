"""SQLite access: every read and write of the helpdesk.

The schema belongs to ``data/seed.py``; this module never creates or
migrates it. One short-lived connection per call (WAL mode is set by the
seed), so several processes can share the file.

Writes follow SPEC section 2: ``updated_at`` moves, and one
``ticket_events`` row is appended per changed field, with raw values.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from helpdesk.core.domain import BOARD_LIMIT, STATUSES, iso, now


def _path() -> str:
    return os.environ.get("HELPDESK_DB", "helpdesk.db")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(_path(), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


# ── users and customers ───────────────────────────────────────────────────

def users() -> list[dict]:
    with connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT id, username, display_name, role FROM users ORDER BY id")]


def user_by_username(username: str) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return dict(row) if row else None


def user(user_id: int) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT id, username, display_name, role FROM users WHERE id = ?",
                         (user_id,)).fetchone()
        return dict(row) if row else None


def customers() -> list[dict]:
    with connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT id, name, email, company FROM customers ORDER BY name")]


# ── the list ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Filters:
    """What narrows the ticket list: a view, then search and filters."""

    view: str = "all"
    me: int = 0
    q: str = ""
    statuses: tuple[str, ...] = ()
    priorities: tuple[str, ...] = ()
    #: user ids as strings, ``"none"`` for unassigned
    assignees: tuple[str, ...] = ()
    sort: str = "newest"

    def where(self, *, skip_status: bool = False) -> tuple[str, list[Any]]:
        parts: list[str] = []
        params: list[Any] = []
        active = "t.status IN ('open', 'pending')"
        if self.view == "mine":
            parts += ["t.assignee_id = ?", active]
            params.append(self.me)
        elif self.view == "unassigned":
            parts += ["t.assignee_id IS NULL", active]
        elif self.view == "urgent":
            parts += ["t.priority = 'urgent'", active]
        if self.q.strip():
            like = f"%{self.q.strip().lower()}%"
            parts.append("(lower(t.subject) LIKE ? OR lower(c.name) LIKE ?)")
            params += [like, like]
        if self.statuses and not skip_status:
            parts.append(f"t.status IN ({','.join('?' * len(self.statuses))})")
            params += list(self.statuses)
        if self.priorities:
            parts.append(f"t.priority IN ({','.join('?' * len(self.priorities))})")
            params += list(self.priorities)
        if self.assignees:
            ors = []
            ids = [int(a) for a in self.assignees if a.isdigit()]
            if "none" in self.assignees:
                ors.append("t.assignee_id IS NULL")
            if ids:
                ors.append(f"t.assignee_id IN ({','.join('?' * len(ids))})")
                params += ids
            parts.append("(" + " OR ".join(ors) + ")")
        return (" AND ".join(parts) or "1=1"), params

    def order(self) -> str:
        if self.sort == "oldest":
            return "t.created_at ASC, t.id ASC"
        if self.sort == "priority":
            return ("CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 "
                    "WHEN 'normal' THEN 2 ELSE 3 END, t.created_at DESC, t.id DESC")
        return "t.created_at DESC, t.id DESC"


_FROM = ("FROM tickets t JOIN customers c ON c.id = t.customer_id "
         "LEFT JOIN users u ON u.id = t.assignee_id")
_COLUMNS = ("t.id, t.subject, t.status, t.priority, t.assignee_id, t.created_at, t.updated_at, "
            "t.customer_id, c.name AS customer, u.display_name AS assignee, "
            "u.username AS assignee_username")


def list_tickets(f: Filters, limit: int, offset: int = 0) -> list[dict]:
    where, params = f.where()
    with connect() as db:
        return [dict(r) for r in db.execute(
            f"SELECT {_COLUMNS} {_FROM} WHERE {where} ORDER BY {f.order()} LIMIT ? OFFSET ?",
            [*params, limit, offset])]


def count_tickets(f: Filters) -> int:
    where, params = f.where()
    with connect() as db:
        return db.execute(f"SELECT count(*) {_FROM} WHERE {where}", params).fetchone()[0]


def status_counts(f: Filters) -> dict[str, int]:
    """Per status, among the tickets matching everything but the status filter."""
    where, params = f.where(skip_status=True)
    with connect() as db:
        rows = db.execute(f"SELECT t.status, count(*) {_FROM} WHERE {where} GROUP BY t.status",
                          params)
        counts = dict.fromkeys(STATUSES, 0)
        counts.update({r[0]: r[1] for r in rows})
        return counts


def view_counts(me: int) -> dict[str, int]:
    with connect() as db:
        row = db.execute(
            "SELECT count(*),"
            " sum(assignee_id = ? AND status IN ('open', 'pending')),"
            " sum(assignee_id IS NULL AND status IN ('open', 'pending')),"
            " sum(priority = 'urgent' AND status IN ('open', 'pending'))"
            " FROM tickets", (me,)).fetchone()
        return {"all": row[0], "mine": row[1] or 0, "unassigned": row[2] or 0,
                "urgent": row[3] or 0}


def export_chunks(f: Filters, size: int = 500) -> Iterator[list[dict]]:
    """Every matching ticket in the current order, ``size`` rows at a time."""
    offset = 0
    while True:
        rows = list_tickets(f, size, offset)
        if not rows:
            return
        yield rows
        offset += size


# ── one ticket ────────────────────────────────────────────────────────────

def ticket(tid: int) -> dict | None:
    with connect() as db:
        row = db.execute(
            f"SELECT {_COLUMNS}, t.description, t.contact_email, c.email AS customer_email,"
            f" c.company {_FROM} WHERE t.id = ?", (tid,)).fetchone()
        return dict(row) if row else None


def timeline(tid: int) -> list[dict]:
    """Comments and events, oldest first (the description comes before)."""
    with connect() as db:
        comments = [
            {"kind": "comment", "at": r["created_at"], "id": r["id"], "body": r["body"],
             "user_id": r["user_id"], "name": r["display_name"]}
            for r in db.execute(
                "SELECT c.id, c.body, c.created_at, c.user_id, u.display_name FROM comments c"
                " JOIN users u ON u.id = c.user_id WHERE c.ticket_id = ?", (tid,))]
        events = [
            {"kind": "event", "at": r["at"], "id": r["id"], "field": r["field"],
             "old": r["old_value"], "new": r["new_value"], "user_id": r["user_id"],
             "name": r["display_name"]}
            for r in db.execute(
                "SELECT e.id, e.at, e.field, e.old_value, e.new_value, e.user_id, u.display_name"
                " FROM ticket_events e JOIN users u ON u.id = e.user_id WHERE e.ticket_id = ?",
                (tid,))]
    return sorted(comments + events, key=lambda e: (e["at"], e["kind"] == "comment", e["id"]))


def attachments(tid: int) -> list[dict]:
    with connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT id, filename, content_type, size FROM attachments WHERE ticket_id = ?"
            " ORDER BY id", (tid,))]


def attachment(aid: int) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM attachments WHERE id = ?", (aid,)).fetchone()
        return dict(row) if row else None


# ── writes ────────────────────────────────────────────────────────────────

EDITABLE = ("subject", "status", "priority", "assignee_id", "contact_email")


def _raw(value: Any) -> str:
    return "" if value is None else str(value)


def update_ticket(tid: int, user_id: int, **changes: Any) -> list[str]:
    """Apply ``changes``; return the fields that really changed."""
    assert set(changes) <= set(EDITABLE), changes
    stamp = iso(now())
    with connect() as db:
        # Read and write in ONE write transaction: a blur and an Enter on
        # the same field must not both see the old value and log twice.
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
        if row is None:
            return []
        changed = [k for k, v in changes.items() if row[k] != v]
        if not changed:
            return []
        sets = ", ".join(f"{k} = ?" for k in changed)
        db.execute(f"UPDATE tickets SET {sets}, updated_at = ? WHERE id = ?",
                   [*(changes[k] for k in changed), stamp, tid])
        db.executemany(
            "INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [(tid, stamp, user_id, k, _raw(row[k]), _raw(changes[k])) for k in changed])
        return changed


def bulk_status(ids: list[int], user_id: int, status: str) -> int:
    """Set ``status`` on every ticket of ``ids``, in one transaction."""
    stamp = iso(now())
    with connect() as db:
        marks = ",".join("?" * len(ids))
        rows = db.execute(f"SELECT id, status FROM tickets WHERE id IN ({marks})", ids).fetchall()
        todo = [r for r in rows if r["status"] != status]
        db.executemany("UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?",
                       [(status, stamp, r["id"]) for r in todo])
        db.executemany(
            "INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value)"
            " VALUES (?, ?, ?, 'status', ?, ?)",
            [(r["id"], stamp, user_id, r["status"], status) for r in todo])
        return len(rows)


def add_comment(tid: int, user_id: int, body: str) -> None:
    stamp = iso(now())
    with connect() as db:
        db.execute("INSERT INTO comments (ticket_id, user_id, body, created_at)"
                   " VALUES (?, ?, ?, ?)", (tid, user_id, body, stamp))
        db.execute("UPDATE tickets SET updated_at = ? WHERE id = ?", (stamp, tid))


def create_ticket(*, subject: str, description: str, customer_id: int, contact_email: str,
                  priority: str, files: list[tuple[str, str, bytes]]) -> int:
    stamp = iso(now())
    with connect() as db:
        cur = db.execute(
            "INSERT INTO tickets (subject, description, status, priority, customer_id,"
            " assignee_id, contact_email, created_at, updated_at)"
            " VALUES (?, ?, 'open', ?, ?, NULL, ?, ?, ?)",
            (subject, description, priority, customer_id, contact_email, stamp, stamp))
        tid = cur.lastrowid
        db.executemany(
            "INSERT INTO attachments (ticket_id, filename, content_type, size, data, uploaded_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [(tid, name, ctype, len(data), data, stamp) for name, ctype, data in files])
        return int(tid)


@dataclass
class Snapshot:
    """A deleted ticket, kept whole in memory until Undo or expiry."""

    ticket: dict
    events: list[dict] = field(default_factory=list)
    comments: list[dict] = field(default_factory=list)
    attachments: list[dict] = field(default_factory=list)


def delete_ticket(tid: int) -> Snapshot | None:
    with connect() as db:
        row = db.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
        if row is None:
            return None
        snap = Snapshot(
            ticket=dict(row),
            events=[dict(r) for r in db.execute(
                "SELECT * FROM ticket_events WHERE ticket_id = ?", (tid,))],
            comments=[dict(r) for r in db.execute(
                "SELECT * FROM comments WHERE ticket_id = ?", (tid,))],
            attachments=[dict(r) for r in db.execute(
                "SELECT * FROM attachments WHERE ticket_id = ?", (tid,))],
        )
        db.execute("DELETE FROM tickets WHERE id = ?", (tid,))
        return snap


def _insert(db: sqlite3.Connection, table: str, rows: list[dict]) -> None:
    for row in rows:
        cols = list(row)
        db.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                   [row[c] for c in cols])


def restore(snap: Snapshot) -> None:
    with connect() as db:
        _insert(db, "tickets", [snap.ticket])
        _insert(db, "ticket_events", snap.events)
        _insert(db, "comments", snap.comments)
        _insert(db, "attachments", snap.attachments)


# ── board and dashboard ───────────────────────────────────────────────────

def board(q: str) -> dict[str, tuple[int, list[dict]]]:
    """Per status: the total count and the 20 most recently updated cards."""
    f = Filters(q=q)
    where, params = f.where()
    out: dict[str, tuple[int, list[dict]]] = {}
    with connect() as db:
        for status in STATUSES:
            total = db.execute(f"SELECT count(*) {_FROM} WHERE {where} AND t.status = ?",
                               [*params, status]).fetchone()[0]
            cards = [dict(r) for r in db.execute(
                f"SELECT {_COLUMNS} {_FROM} WHERE {where} AND t.status = ?"
                f" ORDER BY t.updated_at DESC, t.id DESC LIMIT ?",
                [*params, status, BOARD_LIMIT])]
            out[status] = (total, cards)
    return out


def dashboard(days: int) -> dict[str, Any]:
    at = now()
    today = f"{at:%Y-%m-%d}T00:00:00Z"
    week = iso(at - timedelta(days=7))
    prev_week = iso(at - timedelta(days=14))
    start = f"{at - timedelta(days=days - 1):%Y-%m-%d}T00:00:00Z"
    with connect() as db:
        one = lambda sql, *p: db.execute(sql, p).fetchone()[0]  # noqa: E731
        stats = {
            "open": one("SELECT count(*) FROM tickets WHERE status IN ('open', 'pending')"),
            "urgent": one("SELECT count(*) FROM tickets WHERE priority = 'urgent'"
                          " AND status IN ('open', 'pending')"),
            "today": one("SELECT count(*) FROM tickets WHERE created_at >= ?", today),
            "resolved_week": one("SELECT count(*) FROM tickets WHERE status = 'resolved'"
                                 " AND updated_at >= ?", week),
            "resolved_prev": one("SELECT count(*) FROM tickets WHERE status = 'resolved'"
                                 " AND updated_at >= ? AND updated_at < ?", prev_week, week),
        }
        by_status = dict.fromkeys(STATUSES, 0)
        by_status.update({r[0]: r[1] for r in db.execute(
            "SELECT status, count(*) FROM tickets GROUP BY status")})
        per_day = {r[0]: r[1] for r in db.execute(
            "SELECT substr(created_at, 1, 10) d, count(*) FROM tickets WHERE created_at >= ?"
            " GROUP BY d", (start,))}
        days_list = [f"{at - timedelta(days=days - 1 - i):%Y-%m-%d}" for i in range(days)]
        top = [dict(r) for r in db.execute(
            "SELECT c.name, c.company, count(*) n FROM tickets t JOIN customers c"
            " ON c.id = t.customer_id WHERE t.status IN ('open', 'pending')"
            " GROUP BY c.id ORDER BY n DESC, c.name LIMIT 5")]
        # One sparkline point per day over the last 14 days, for "Created today".
        created_14 = {r[0]: r[1] for r in db.execute(
            "SELECT substr(created_at, 1, 10) d, count(*) FROM tickets WHERE created_at >= ?"
            " GROUP BY d", (f"{at - timedelta(days=13):%Y-%m-%d}T00:00:00Z",))}
    return {
        **stats,
        "by_status": by_status,
        "per_day": [(d, per_day.get(d, 0)) for d in days_list],
        "spark": [created_14.get(f"{at - timedelta(days=13 - i):%Y-%m-%d}", 0) for i in range(14)],
        "top": top,
    }

