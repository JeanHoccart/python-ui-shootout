"""SQLite access for the Helpdesk: reads, writes (with ticket_events) and undo snapshots.

Plain `sqlite3`, one short-lived connection per call, so every Streamlit session
thread (and other processes sharing the file) sees committed data immediately.
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

DB_PATH = os.environ.get("HELPDESK_DB", os.path.join(os.path.dirname(__file__), "..", ".data", "helpdesk.db"))

STATUSES = ["open", "pending", "resolved", "closed"]
PRIORITIES = ["low", "normal", "high", "urgent"]
ACTIVE = ("open", "pending")
SORTS = ["Newest", "Oldest", "Priority"]
VIEWS = {
    "all": "All tickets",
    "mine": "My tickets",
    "unassigned": "Unassigned",
    "urgent": "Urgent",
}
UNASSIGNED = 0  # assignee filter value standing for "no assignee"


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def connect(write: bool = False) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        if write:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        else:
            yield conn
    finally:
        conn.close()


# ── change detection for live updates ────────────────────────────────────

_watch_lock = threading.Lock()
_watch_conn: sqlite3.Connection | None = None


def data_version() -> int:
    """SQLite's PRAGMA data_version on one long-lived connection.

    It changes whenever any *other* connection (any session, any process)
    commits, which is exactly "something changed, redraw".
    """
    global _watch_conn
    with _watch_lock:
        if _watch_conn is None:
            _watch_conn = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
        return _watch_conn.execute("PRAGMA data_version").fetchone()[0]


# ── users and customers ──────────────────────────────────────────────────

@dataclass(frozen=True)
class User:
    id: int
    username: str
    name: str
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def check_password(username: str, password: str) -> User | None:
    digest = hashlib.sha256(password.encode()).hexdigest()
    with connect() as db:
        row = db.execute("SELECT * FROM users WHERE username = ? AND password_sha256 = ?",
                         (username.strip(), digest)).fetchone()
    return _user(row) if row else None


def _user(row: sqlite3.Row) -> User:
    return User(row["id"], row["username"], row["display_name"], row["role"])


def users() -> list[User]:
    with connect() as db:
        return [_user(r) for r in db.execute("SELECT * FROM users ORDER BY id")]


def user(user_id: int) -> User | None:
    with connect() as db:
        row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _user(row) if row else None


def customers() -> list[sqlite3.Row]:
    with connect() as db:
        return db.execute("SELECT id, name, email, company FROM customers ORDER BY name").fetchall()


# ── list queries ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Filters:
    view: str = "all"
    search: str = ""
    statuses: tuple[str, ...] = ()
    priorities: tuple[str, ...] = ()
    assignees: tuple[int, ...] = ()  # user ids, UNASSIGNED for none
    sort: str = "Newest"


def _where(f: Filters, me: int, *, skip_status: bool = False) -> tuple[str, list]:
    clauses, params = ["1=1"], []
    if f.view == "mine":
        clauses.append("t.assignee_id = ? AND t.status IN ('open', 'pending')")
        params.append(me)
    elif f.view == "unassigned":
        clauses.append("t.assignee_id IS NULL AND t.status IN ('open', 'pending')")
    elif f.view == "urgent":
        clauses.append("t.priority = 'urgent' AND t.status IN ('open', 'pending')")
    if f.search.strip():
        clauses.append("(instr(lower(t.subject), ?) > 0 OR instr(lower(c.name), ?) > 0)")
        needle = f.search.strip().lower()
        params += [needle, needle]
    if f.statuses and not skip_status:
        clauses.append(f"t.status IN ({','.join('?' * len(f.statuses))})")
        params += list(f.statuses)
    if f.priorities:
        clauses.append(f"t.priority IN ({','.join('?' * len(f.priorities))})")
        params += list(f.priorities)
    if f.assignees:
        ids = [a for a in f.assignees if a != UNASSIGNED]
        parts = []
        if UNASSIGNED in f.assignees:
            parts.append("t.assignee_id IS NULL")
        if ids:
            parts.append(f"t.assignee_id IN ({','.join('?' * len(ids))})")
            params += ids
        clauses.append("(" + " OR ".join(parts) + ")")
    return " AND ".join(clauses), params


ORDER_BY = {
    "Newest": "t.created_at DESC, t.id DESC",
    "Oldest": "t.created_at ASC, t.id ASC",
    "Priority": ("CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 "
                 "ELSE 3 END, t.created_at DESC, t.id DESC"),
}

LIST_SQL = """
SELECT t.id, t.subject, t.status, t.priority, t.created_at, t.updated_at,
       c.name AS customer, t.assignee_id, u.display_name AS assignee, u.username AS assignee_username
FROM tickets t JOIN customers c ON c.id = t.customer_id LEFT JOIN users u ON u.id = t.assignee_id
"""


def list_tickets(f: Filters, me: int, limit: int | None = None) -> list[sqlite3.Row]:
    where, params = _where(f, me)
    sql = f"{LIST_SQL} WHERE {where} ORDER BY {ORDER_BY.get(f.sort, ORDER_BY['Newest'])}"
    if limit is not None:
        sql += " LIMIT ?"
        params = [*params, limit]
    with connect() as db:
        return db.execute(sql, params).fetchall()


def count_tickets(f: Filters, me: int) -> int:
    where, params = _where(f, me)
    with connect() as db:
        return db.execute(f"SELECT count(*) FROM tickets t JOIN customers c ON c.id = t.customer_id "
                          f"WHERE {where}", params).fetchone()[0]


def status_counts(f: Filters, me: int) -> dict[str, int]:
    """Count per status among tickets matching everything but the status filter."""
    where, params = _where(f, me, skip_status=True)
    with connect() as db:
        rows = db.execute("SELECT t.status, count(*) FROM tickets t JOIN customers c ON c.id = t.customer_id "
                          f"WHERE {where} GROUP BY t.status", params).fetchall()
    counts = dict.fromkeys(STATUSES, 0)
    counts.update({r[0]: r[1] for r in rows})
    return counts


def view_counts(me: int) -> dict[str, int]:
    with connect() as db:
        row = db.execute("""
            SELECT count(*),
                   sum(assignee_id = ? AND status IN ('open', 'pending')),
                   sum(assignee_id IS NULL AND status IN ('open', 'pending')),
                   sum(priority = 'urgent' AND status IN ('open', 'pending'))
            FROM tickets""", (me,)).fetchone()
    return {"all": row[0], "mine": row[1] or 0, "unassigned": row[2] or 0, "urgent": row[3] or 0}


def export_csv(f: Filters, me: int, progress: Callable[[float], None] | None = None,
               chunk: int = 500, pause: float = 0.1) -> bytes:
    """Every matching ticket as CSV, in chunks of 500 rows with a 100 ms pause after each."""
    where, params = _where(f, me)
    sql = (f"SELECT t.id, t.subject, c.name, t.status, t.priority, coalesce(u.username, ''), "
           f"t.created_at, t.updated_at FROM tickets t JOIN customers c ON c.id = t.customer_id "
           f"LEFT JOIN users u ON u.id = t.assignee_id WHERE {where} "
           f"ORDER BY {ORDER_BY.get(f.sort, ORDER_BY['Newest'])}")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["id", "subject", "customer", "status", "priority", "assignee", "created_at", "updated_at"])
    with connect() as db:
        total = db.execute(f"SELECT count(*) FROM tickets t JOIN customers c ON c.id = t.customer_id "
                           f"WHERE {where}", params).fetchone()[0]
        cursor = db.execute(sql, params)
        done = 0
        while rows := cursor.fetchmany(chunk):
            writer.writerows(rows)
            done += len(rows)
            if progress:
                progress(done / total if total else 1.0)
            time.sleep(pause)
    if progress:
        progress(1.0)
    return out.getvalue().encode("utf-8")


# ── one ticket ───────────────────────────────────────────────────────────

def ticket(tid: int) -> sqlite3.Row | None:
    with connect() as db:
        return db.execute("""
            SELECT t.*, c.name AS customer, c.company, u.display_name AS assignee
            FROM tickets t JOIN customers c ON c.id = t.customer_id
            LEFT JOIN users u ON u.id = t.assignee_id WHERE t.id = ?""", (tid,)).fetchone()


@dataclass
class Timeline:
    comments: list[sqlite3.Row] = field(default_factory=list)
    events: list[sqlite3.Row] = field(default_factory=list)
    attachments: list[sqlite3.Row] = field(default_factory=list)


def timeline(tid: int) -> Timeline:
    with connect() as db:
        return Timeline(
            comments=db.execute("SELECT c.*, u.display_name AS author FROM comments c JOIN users u "
                                "ON u.id = c.user_id WHERE ticket_id = ? ORDER BY created_at, c.id",
                                (tid,)).fetchall(),
            events=db.execute("SELECT e.*, u.display_name AS author FROM ticket_events e JOIN users u "
                              "ON u.id = e.user_id WHERE ticket_id = ? ORDER BY at, e.id", (tid,)).fetchall(),
            attachments=db.execute("SELECT id, filename, content_type, size, uploaded_at FROM attachments "
                                   "WHERE ticket_id = ? ORDER BY id", (tid,)).fetchall(),
        )


def attachment(att_id: int) -> sqlite3.Row | None:
    with connect() as db:
        return db.execute("SELECT * FROM attachments WHERE id = ?", (att_id,)).fetchone()


# ── writes ───────────────────────────────────────────────────────────────

EDITABLE = {"subject", "status", "priority", "assignee_id", "contact_email"}


def _raw(value) -> str:
    return "" if value is None else str(value)


def update_ticket(tid: int, user_id: int, **changes) -> list[str]:
    """Apply field changes; one ticket_events row per field that really changed."""
    assert set(changes) <= EDITABLE, changes
    with connect(write=True) as db:
        row = db.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
        if row is None:
            return []
        changed = {k: v for k, v in changes.items() if _raw(row[k]) != _raw(v)}
        if not changed:
            return []
        at = now_iso()
        db.execute(f"UPDATE tickets SET {', '.join(f'{k} = ?' for k in changed)}, updated_at = ? WHERE id = ?",
                   [*changed.values(), at, tid])
        db.executemany("INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value) "
                       "VALUES (?, ?, ?, ?, ?, ?)",
                       [(tid, at, user_id, k, _raw(row[k]), _raw(v)) for k, v in changed.items()])
    return list(changed)


def bulk_status(ids: list[int], status: str, user_id: int) -> int:
    assert status in STATUSES
    at = now_iso()
    with connect(write=True) as db:
        marks = ",".join("?" * len(ids))
        rows = db.execute(f"SELECT id, status FROM tickets WHERE id IN ({marks}) AND status != ?",
                          [*ids, status]).fetchall()
        db.executemany("UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?",
                       [(status, at, r["id"]) for r in rows])
        db.executemany("INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value) "
                       "VALUES (?, ?, ?, 'status', ?, ?)", [(r["id"], at, user_id, r["status"], status) for r in rows])
    return len(ids)


def add_comment(tid: int, user_id: int, body: str) -> None:
    at = now_iso()
    with connect(write=True) as db:
        db.execute("INSERT INTO comments (ticket_id, user_id, body, created_at) VALUES (?, ?, ?, ?)",
                   (tid, user_id, body, at))
        db.execute("UPDATE tickets SET updated_at = ? WHERE id = ?", (at, tid))


def create_ticket(subject: str, description: str, customer_id: int, contact_email: str, priority: str,
                  files: list[tuple[str, str, bytes]]) -> int:
    at = now_iso()
    with connect(write=True) as db:
        cur = db.execute("INSERT INTO tickets (subject, description, status, priority, customer_id, assignee_id,"
                         " contact_email, created_at, updated_at) VALUES (?, ?, 'open', ?, ?, NULL, ?, ?, ?)",
                         (subject, description, priority, customer_id, contact_email, at, at))
        tid = cur.lastrowid
        db.executemany("INSERT INTO attachments (ticket_id, filename, content_type, size, data, uploaded_at)"
                       " VALUES (?, ?, ?, ?, ?, ?)",
                       [(tid, name, ctype, len(data), data, at) for name, ctype, data in files])
    return tid


@dataclass
class Snapshot:
    ticket: dict
    events: list[dict]
    comments: list[dict]
    attachments: list[dict]


def delete_ticket(tid: int, by: User) -> Snapshot | None:
    """Admins only. Returns everything needed to restore the ticket exactly."""
    if not by.is_admin:
        raise PermissionError("Only admins can delete tickets")
    with connect(write=True) as db:
        row = db.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
        if row is None:
            return None
        snap = Snapshot(
            dict(row),
            [dict(r) for r in db.execute("SELECT * FROM ticket_events WHERE ticket_id = ?", (tid,))],
            [dict(r) for r in db.execute("SELECT * FROM comments WHERE ticket_id = ?", (tid,))],
            [dict(r) for r in db.execute("SELECT * FROM attachments WHERE ticket_id = ?", (tid,))],
        )
        for table in ("ticket_events", "comments", "attachments"):
            db.execute(f"DELETE FROM {table} WHERE ticket_id = ?", (tid,))
        db.execute("DELETE FROM tickets WHERE id = ?", (tid,))
    return snap


def restore_ticket(snap: Snapshot) -> None:
    def insert(db, table: str, rows: list[dict]) -> None:
        for r in rows:
            db.execute(f"INSERT INTO {table} ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})",
                       list(r.values()))
    with connect(write=True) as db:
        insert(db, "tickets", [snap.ticket])
        insert(db, "ticket_events", snap.events)
        insert(db, "comments", snap.comments)
        insert(db, "attachments", snap.attachments)


# ── dashboard ────────────────────────────────────────────────────────────

def dashboard_numbers() -> dict:
    now = datetime.now(UTC)
    today = now.strftime("%Y-%m-%dT00:00:00Z")
    yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
    week = (now - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    two_weeks = (now - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with connect() as db:
        one = lambda sql, *p: db.execute(sql, p).fetchone()[0]  # noqa: E731
        return {
            "open": one("SELECT count(*) FROM tickets WHERE status IN ('open', 'pending')"),
            "urgent": one("SELECT count(*) FROM tickets WHERE priority = 'urgent' AND status IN ('open', 'pending')"),
            "created_today": one("SELECT count(*) FROM tickets WHERE created_at >= ?", today),
            "created_yesterday": one("SELECT count(*) FROM tickets WHERE created_at >= ? AND created_at < ?",
                                     yesterday, today),
            "resolved_week": one("SELECT count(*) FROM tickets WHERE status = 'resolved' AND updated_at >= ?", week),
            "resolved_prev_week": one("SELECT count(*) FROM tickets WHERE status = 'resolved' AND updated_at >= ? "
                                      "AND updated_at < ?", two_weeks, week),
            "by_status": dict(db.execute("SELECT status, count(*) FROM tickets GROUP BY status").fetchall()),
        }


def created_per_day(days: int) -> list[tuple[str, int]]:
    start = (datetime.now(UTC) - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    with connect() as db:
        found = dict(db.execute("SELECT substr(created_at, 1, 10) d, count(*) FROM tickets "
                                "WHERE created_at >= ? GROUP BY d", (start + "T00:00:00Z",)).fetchall())
    first = datetime.strptime(start, "%Y-%m-%d")
    return [((first + timedelta(days=i)).strftime("%Y-%m-%d"),
             found.get((first + timedelta(days=i)).strftime("%Y-%m-%d"), 0)) for i in range(days)]


def daily_counts(column: str, days: int, where: str = "1=1") -> list[int]:
    """Tickets per UTC day over the last `days` days, by created_at or updated_at."""
    assert column in ("created_at", "updated_at")
    start = (datetime.now(UTC) - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    with connect() as db:
        found = dict(db.execute(f"SELECT substr({column}, 1, 10) d, count(*) FROM tickets "
                                f"WHERE {column} >= ? AND {where} GROUP BY d", (start + "T00:00:00Z",)).fetchall())
    first = datetime.strptime(start, "%Y-%m-%d")
    return [found.get((first + timedelta(days=i)).strftime("%Y-%m-%d"), 0) for i in range(days)]


def top_customers(limit: int = 5) -> list[sqlite3.Row]:
    with connect() as db:
        return db.execute("""
            SELECT c.name, c.company, count(*) AS n FROM tickets t JOIN customers c ON c.id = t.customer_id
            WHERE t.status IN ('open', 'pending') GROUP BY c.id ORDER BY n DESC, c.name LIMIT ?""",
                          (limit,)).fetchall()


def board_column(status: str, search: str, limit: int = 20) -> tuple[int, list[sqlite3.Row]]:
    f = Filters(search=search, statuses=(status,))
    where, params = _where(f, 0)
    with connect() as db:
        total = db.execute(f"SELECT count(*) FROM tickets t JOIN customers c ON c.id = t.customer_id "
                           f"WHERE {where}", params).fetchone()[0]
        rows = db.execute(f"{LIST_SQL} WHERE {where} ORDER BY t.updated_at DESC, t.id DESC LIMIT ?",
                          [*params, limit]).fetchall()
    return total, rows
