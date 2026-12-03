"""SQLite access: every query and write of the Helpdesk.

The schema belongs to `data/seed.py`; this module never creates or migrates it.
Plain `sqlite3` keeps the SQL visible (aggregations, CASE sorts, cascades) and
avoids an ORM layer for a schema the app does not own.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent.parent
DB_PATH = os.environ.get("HELPDESK_DB") or str(APP_DIR / ".data" / "helpdesk.db")

STATUSES = ["open", "pending", "resolved", "closed"]
PRIORITIES = ["low", "normal", "high", "urgent"]
ACTIVE = ("open", "pending")
SORTS = ["newest", "oldest", "priority"]
VIEWS = ["all", "mine", "unassigned", "urgent"]

_local = threading.local()


def conn() -> sqlite3.Connection:
    """One connection per thread, reused (sqlite3 connections are cheap but not free)."""
    c = getattr(_local, "conn", None)
    if c is None:
        c = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        c.execute("PRAGMA busy_timeout = 10000")
        _local.conn = c
    return c


class tx:
    """`with tx() as c:` runs a write transaction (BEGIN IMMEDIATE … COMMIT)."""

    def __enter__(self) -> sqlite3.Connection:
        self.c = conn()
        self.c.execute("BEGIN IMMEDIATE")
        return self.c

    def __exit__(self, exc_type, exc, tb) -> None:
        self.c.execute("ROLLBACK" if exc_type else "COMMIT")


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ── users and customers ────────────────────────────────────────────────────


def users() -> list[sqlite3.Row]:
    return conn().execute("SELECT id, username, display_name, role FROM users ORDER BY id").fetchall()


def user_by_username(username: str) -> sqlite3.Row | None:
    return conn().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


def user_by_id(uid: int) -> sqlite3.Row | None:
    return conn().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()


def customers() -> list[sqlite3.Row]:
    return conn().execute("SELECT id, name, email, company FROM customers ORDER BY name").fetchall()


# ── list filters ───────────────────────────────────────────────────────────


@dataclass
class Filters:
    view: str = "all"
    q: str = ""
    statuses: list[str] = field(default_factory=list)
    priorities: list[str] = field(default_factory=list)
    assignees: list[str] = field(default_factory=list)  # "none" or a user id
    sort: str = "newest"


FROM = ("FROM tickets t JOIN customers c ON c.id = t.customer_id "
        "LEFT JOIN users u ON u.id = t.assignee_id")

ORDER = {
    "newest": "t.created_at DESC, t.id DESC",
    "oldest": "t.created_at ASC, t.id ASC",
    "priority": ("CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 "
                 "ELSE 3 END, t.created_at DESC, t.id DESC"),
}


def _in(column: str, values: list[Any]) -> tuple[str, list[Any]]:
    return f"{column} IN ({','.join('?' * len(values))})", list(values)


def where(f: Filters, uid: int, *, with_status: bool = True, with_search: bool = True,
          ) -> tuple[str, list[Any]]:
    parts: list[str] = []
    params: list[Any] = []
    active = "t.status IN ('open', 'pending')"
    if f.view == "mine":
        parts += ["t.assignee_id = ?", active]
        params.append(uid)
    elif f.view == "unassigned":
        parts += ["t.assignee_id IS NULL", active]
    elif f.view == "urgent":
        parts += ["t.priority = 'urgent'", active]
    if with_search and f.q.strip():
        needle = f.q.strip().lower()
        parts.append("(instr(lower(t.subject), ?) > 0 OR instr(lower(c.name), ?) > 0)")
        params += [needle, needle]
    if with_status and f.statuses:
        sql, p = _in("t.status", f.statuses)
        parts.append(sql)
        params += p
    if f.priorities:
        sql, p = _in("t.priority", f.priorities)
        parts.append(sql)
        params += p
    if f.assignees:
        ids = [int(a) for a in f.assignees if a != "none"]
        alts = []
        if "none" in f.assignees:
            alts.append("t.assignee_id IS NULL")
        if ids:
            sql, p = _in("t.assignee_id", ids)
            alts.append(sql)
            params += p
        parts.append("(" + " OR ".join(alts) + ")")
    return (" AND ".join(parts) or "1=1"), params


LIST_COLUMNS = ("t.id, t.subject, c.name AS customer, t.status, t.priority, t.assignee_id, "
                "u.display_name AS assignee, t.created_at, t.updated_at")


def list_tickets(f: Filters, uid: int, limit: int, offset: int = 0) -> list[sqlite3.Row]:
    w, p = where(f, uid)
    sql = f"SELECT {LIST_COLUMNS} {FROM} WHERE {w} ORDER BY {ORDER[f.sort]} LIMIT ? OFFSET ?"
    return conn().execute(sql, [*p, limit, offset]).fetchall()


def count_tickets(f: Filters, uid: int) -> int:
    w, p = where(f, uid)
    return conn().execute(f"SELECT count(*) {FROM} WHERE {w}", p).fetchone()[0]


def status_counts(f: Filters, uid: int) -> dict[str, int]:
    """Counts per status among tickets matching everything except the status filter."""
    w, p = where(f, uid, with_status=False)
    rows = conn().execute(f"SELECT t.status, count(*) {FROM} WHERE {w} GROUP BY t.status", p)
    counts = dict.fromkeys(STATUSES, 0)
    counts.update({r[0]: r[1] for r in rows})
    return counts


def view_counts(uid: int) -> dict[str, int]:
    r = conn().execute(
        "SELECT count(*),"
        " sum(assignee_id = ? AND status IN ('open', 'pending')),"
        " sum(assignee_id IS NULL AND status IN ('open', 'pending')),"
        " sum(priority = 'urgent' AND status IN ('open', 'pending'))"
        " FROM tickets", (uid,)).fetchone()
    return {"all": r[0], "mine": r[1] or 0, "unassigned": r[2] or 0, "urgent": r[3] or 0}


def export_rows(f: Filters, uid: int, limit: int, offset: int) -> list[sqlite3.Row]:
    w, p = where(f, uid)
    sql = (f"SELECT t.id, t.subject, c.name AS customer, t.status, t.priority, "
           f"coalesce(u.username, '') AS assignee, t.created_at, t.updated_at {FROM} "
           f"WHERE {w} ORDER BY {ORDER[f.sort]} LIMIT ? OFFSET ?")
    return conn().execute(sql, [*p, limit, offset]).fetchall()


# ── board ──────────────────────────────────────────────────────────────────


def board_column(status: str, q: str, limit: int = 20) -> tuple[int, list[sqlite3.Row]]:
    f = Filters(q=q, statuses=[status])
    w, p = where(f, 0)
    total = conn().execute(f"SELECT count(*) {FROM} WHERE {w}", p).fetchone()[0]
    rows = conn().execute(
        f"SELECT {LIST_COLUMNS} {FROM} WHERE {w} ORDER BY t.updated_at DESC, t.id DESC LIMIT ?",
        [*p, limit]).fetchall()
    return total, rows


# ── one ticket ─────────────────────────────────────────────────────────────


def ticket(tid: int) -> sqlite3.Row | None:
    return conn().execute(
        "SELECT t.*, c.name AS customer, c.company AS company, c.email AS customer_email "
        "FROM tickets t JOIN customers c ON c.id = t.customer_id WHERE t.id = ?", (tid,)).fetchone()


def comments(tid: int) -> list[sqlite3.Row]:
    return conn().execute(
        "SELECT m.id, m.body, m.created_at, m.user_id, u.display_name FROM comments m "
        "JOIN users u ON u.id = m.user_id WHERE m.ticket_id = ? ORDER BY m.created_at, m.id",
        (tid,)).fetchall()


def events(tid: int) -> list[sqlite3.Row]:
    return conn().execute(
        "SELECT e.id, e.at, e.field, e.old_value, e.new_value, u.display_name FROM ticket_events e "
        "JOIN users u ON u.id = e.user_id WHERE e.ticket_id = ? ORDER BY e.at, e.id",
        (tid,)).fetchall()


def attachments(tid: int) -> list[sqlite3.Row]:
    return conn().execute(
        "SELECT id, filename, content_type, size FROM attachments WHERE ticket_id = ? ORDER BY id",
        (tid,)).fetchall()


def attachment(aid: int) -> sqlite3.Row | None:
    return conn().execute("SELECT * FROM attachments WHERE id = ?", (aid,)).fetchone()


# ── writes ─────────────────────────────────────────────────────────────────

EDITABLE = {"subject", "status", "priority", "assignee_id", "contact_email"}


def _raw(value: Any) -> str:
    return "" if value is None else str(value)


def update_ticket(tid: int, uid: int, changes: dict[str, Any]) -> list[str]:
    """Apply field changes, one event per changed field; return the changed fields."""
    assert set(changes) <= EDITABLE
    at = now_iso()
    with tx() as c:
        row = c.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
        if row is None:
            return []
        changed = {k: v for k, v in changes.items() if _raw(row[k]) != _raw(v)}
        if not changed:
            return []
        sets = ", ".join(f"{k} = ?" for k in changed)
        c.execute(f"UPDATE tickets SET {sets}, updated_at = ? WHERE id = ?",
                  [*changed.values(), at, tid])
        c.executemany(
            "INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [(tid, at, uid, k, _raw(row[k]), _raw(v)) for k, v in changed.items()])
    return list(changed)


def bulk_status(ids: list[int], status: str, uid: int) -> int:
    at = now_iso()
    with tx() as c:
        sql, p = _in("id", ids)
        rows = c.execute(f"SELECT id, status FROM tickets WHERE {sql}", p).fetchall()
        todo = [r for r in rows if r["status"] != status]
        c.executemany("UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?",
                      [(status, at, r["id"]) for r in todo])
        c.executemany(
            "INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value)"
            " VALUES (?, ?, ?, 'status', ?, ?)",
            [(r["id"], at, uid, r["status"], status) for r in todo])
    return len(rows)


def add_comment(tid: int, uid: int, body: str) -> None:
    at = now_iso()
    with tx() as c:
        c.execute("INSERT INTO comments (ticket_id, user_id, body, created_at) VALUES (?, ?, ?, ?)",
                  (tid, uid, body, at))
        c.execute("UPDATE tickets SET updated_at = ? WHERE id = ?", (at, tid))


def create_ticket(subject: str, description: str, customer_id: int, contact_email: str,
                  priority: str, files: list[tuple[str, str, bytes]], reserved: set[int]) -> int:
    """Insert a ticket; `reserved` holds ids of deleted tickets that Undo may still restore."""
    at = now_iso()
    with tx() as c:
        tid = max([c.execute("SELECT coalesce(max(id), 0) FROM tickets").fetchone()[0],
                   *reserved]) + 1
        c.execute(
            "INSERT INTO tickets (id, subject, description, status, priority, customer_id,"
            " assignee_id, contact_email, created_at, updated_at)"
            " VALUES (?, ?, ?, 'open', ?, ?, NULL, ?, ?, ?)",
            (tid, subject, description, priority, customer_id, contact_email, at, at))
        c.executemany(
            "INSERT INTO attachments (ticket_id, filename, content_type, size, data, uploaded_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [(tid, name, ctype, len(data), data, at) for name, ctype, data in files])
    return tid


@dataclass
class Snapshot:
    """Everything a deleted ticket owned, enough to restore it exactly."""

    ticket: tuple
    events: list[tuple]
    comments: list[tuple]
    attachments: list[tuple]


def delete_ticket(tid: int) -> Snapshot | None:
    with tx() as c:
        t = c.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
        if t is None:
            return None
        snap = Snapshot(
            ticket=tuple(t),
            events=[tuple(r) for r in c.execute("SELECT * FROM ticket_events WHERE ticket_id = ?", (tid,))],
            comments=[tuple(r) for r in c.execute("SELECT * FROM comments WHERE ticket_id = ?", (tid,))],
            attachments=[tuple(r) for r in c.execute("SELECT * FROM attachments WHERE ticket_id = ?", (tid,))],
        )
        for table in ("ticket_events", "comments", "attachments"):
            c.execute(f"DELETE FROM {table} WHERE ticket_id = ?", (tid,))
        c.execute("DELETE FROM tickets WHERE id = ?", (tid,))
    return snap


def restore_ticket(snap: Snapshot) -> None:
    with tx() as c:
        c.execute(f"INSERT INTO tickets VALUES ({','.join('?' * len(snap.ticket))})", snap.ticket)
        for table, rows in (("ticket_events", snap.events), ("comments", snap.comments),
                            ("attachments", snap.attachments)):
            for row in rows:
                try:
                    c.execute(f"INSERT INTO {table} VALUES ({','.join('?' * len(row))})", row)
                except sqlite3.IntegrityError:  # the row id was reused meanwhile: take a new one
                    c.execute(f"INSERT INTO {table} VALUES (NULL, {','.join('?' * (len(row) - 1))})",
                              row[1:])


# ── dashboard ──────────────────────────────────────────────────────────────


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def dashboard(days: int) -> dict[str, Any]:
    c = conn()
    now = datetime.now(UTC)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago, two_weeks_ago = now - timedelta(days=7), now - timedelta(days=14)
    one = lambda sql, *p: c.execute(sql, p).fetchone()[0]  # noqa: E731
    tiles = {
        "open": one("SELECT count(*) FROM tickets WHERE status IN ('open', 'pending')"),
        "urgent": one("SELECT count(*) FROM tickets WHERE priority = 'urgent'"
                      " AND status IN ('open', 'pending')"),
        "today": one("SELECT count(*) FROM tickets WHERE created_at >= ?", _iso(today)),
        "yesterday": one("SELECT count(*) FROM tickets WHERE created_at >= ? AND created_at < ?",
                         _iso(today - timedelta(days=1)), _iso(today)),
        "resolved_week": one("SELECT count(*) FROM tickets WHERE status = 'resolved'"
                             " AND updated_at >= ?", _iso(week_ago)),
        "resolved_prev_week": one("SELECT count(*) FROM tickets WHERE status = 'resolved'"
                                  " AND updated_at >= ? AND updated_at < ?",
                                  _iso(two_weeks_ago), _iso(week_ago)),
    }
    by_status = dict.fromkeys(STATUSES, 0)
    by_status.update({r[0]: r[1] for r in c.execute(
        "SELECT status, count(*) FROM tickets GROUP BY status")})
    start = today - timedelta(days=days - 1)
    per_day = {r[0]: r[1] for r in c.execute(
        "SELECT substr(created_at, 1, 10) d, count(*) FROM tickets WHERE created_at >= ? GROUP BY d",
        (_iso(start),))}
    series = []
    for i in range(days):
        d = start + timedelta(days=i)
        series.append({"day": d.strftime("%b %-d"), "created": per_day.get(d.strftime("%Y-%m-%d"), 0)})
    top = c.execute(
        "SELECT c.name, c.company, count(*) n FROM tickets t JOIN customers c ON c.id = t.customer_id"
        " WHERE t.status IN ('open', 'pending') GROUP BY c.id ORDER BY n DESC, c.name LIMIT 5"
    ).fetchall()
    return {"tiles": tiles, "by_status": by_status, "series": series,
            "top": [dict(r) for r in top]}


def data_version(c: sqlite3.Connection) -> int:
    return c.execute("PRAGMA data_version").fetchone()[0]
