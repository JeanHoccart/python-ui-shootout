"""SQLite access: every query and every write of the Helpdesk lives here.

The schema belongs to data/seed.py; this module never creates or migrates it.
Connections are short-lived (one per call) so gunicorn threads and workers,
and the export subprocess, never share one.
"""

from __future__ import annotations

import os
import pickle
import sqlite3
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

DB_PATH = os.environ.get("HELPDESK_DB", str(Path(__file__).resolve().parent.parent / ".data" / "helpdesk.db"))

STATUSES = ["open", "pending", "resolved", "closed"]
PRIORITIES = ["low", "normal", "high", "urgent"]
ACTIVE = "t.status IN ('open', 'pending')"
VIEWS = {
    "all": "All tickets",
    "mine": "My tickets",
    "unassigned": "Unassigned",
    "urgent": "Urgent",
}
SORTS = {
    "newest": "t.created_at DESC, t.id DESC",
    "oldest": "t.created_at ASC, t.id ASC",
    "priority": ("CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 "
                 "ELSE 3 END, t.created_at DESC, t.id DESC"),
}

BASE_FROM = ("FROM tickets t JOIN customers c ON c.id = t.customer_id "
             "LEFT JOIN users u ON u.id = t.assignee_id")


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def reading() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def writing() -> Iterator[sqlite3.Connection]:
    """A write transaction taken up front, so concurrent writers queue cleanly."""
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── users and customers (static reference data) ──────────────────────────

_users: list[dict] | None = None


def users() -> list[dict]:
    global _users
    if _users is None:
        with reading() as db:
            _users = [dict(r) for r in db.execute(
                "SELECT id, username, display_name, role, password_sha256 FROM users ORDER BY id")]
    return _users


def user_by_id(uid: int | None) -> dict | None:
    return next((u for u in users() if u["id"] == uid), None)


def user_by_username(username: str) -> dict | None:
    with reading() as db:
        row = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    return dict(row) if row else None


def customers() -> list[dict]:
    with reading() as db:
        return [dict(r) for r in db.execute("SELECT id, name, email, company FROM customers ORDER BY name")]


def customer(cid: int) -> dict | None:
    with reading() as db:
        row = db.execute("SELECT id, name, email, company FROM customers WHERE id = ?", (cid,)).fetchone()
    return dict(row) if row else None


# ── change detection for live updates ────────────────────────────────────

_watch_lock = threading.Lock()
_watch_conn: sqlite3.Connection | None = None
_watch_cache: tuple[int, str] | None = None


def fingerprint() -> str:
    """A value that changes whenever tickets, events or comments change.

    `PRAGMA data_version` on a long-lived, read-only connection tells cheaply
    whether anyone committed since the last call; only then the fingerprint is
    recomputed. The fingerprint itself is derived from the data, so every
    worker process computes the same value.
    """
    global _watch_conn, _watch_cache
    with _watch_lock:
        if _watch_conn is None:
            _watch_conn = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
        version = _watch_conn.execute("PRAGMA data_version").fetchone()[0]
        if _watch_cache and _watch_cache[0] == version:
            return _watch_cache[1]
        row = _watch_conn.execute(
            "SELECT (SELECT count(*) || ':' || coalesce(sum(id), 0) || ':' || coalesce(max(updated_at), '')"
            "        FROM tickets),"
            "       (SELECT count(*) || ':' || coalesce(max(id), 0) FROM ticket_events),"
            "       (SELECT count(*) || ':' || coalesce(max(id), 0) FROM comments)").fetchone()
        value = "|".join(row)
        _watch_cache = (version, value)
        return value


# ── the ticket list ──────────────────────────────────────────────────────

def where_clause(state: dict, me: int | None, with_status: bool = True) -> tuple[str, list]:
    """SQL condition for a list state: view, search and filters."""
    parts, params = ["1=1"], []
    view = state.get("view", "all")
    if view == "mine":
        parts.append(f"t.assignee_id = ? AND {ACTIVE}")
        params.append(me or -1)
    elif view == "unassigned":
        parts.append(f"t.assignee_id IS NULL AND {ACTIVE}")
    elif view == "urgent":
        parts.append(f"t.priority = 'urgent' AND {ACTIVE}")
    q = (state.get("q") or "").strip().lower()
    if q:
        parts.append("(instr(lower(t.subject), ?) > 0 OR instr(lower(c.name), ?) > 0)")
        params += [q, q]
    statuses = [s for s in state.get("status") or [] if s in STATUSES]
    if with_status and statuses:
        parts.append(f"t.status IN ({','.join('?' * len(statuses))})")
        params += statuses
    priorities = [p for p in state.get("priority") or [] if p in PRIORITIES]
    if priorities:
        parts.append(f"t.priority IN ({','.join('?' * len(priorities))})")
        params += priorities
    assignees = state.get("assignee") or []
    if assignees:
        ids = [int(a) for a in assignees if str(a).isdigit()]
        cond = []
        if "none" in assignees:
            cond.append("t.assignee_id IS NULL")
        if ids:
            cond.append(f"t.assignee_id IN ({','.join('?' * len(ids))})")
            params += ids
        parts.append("(" + " OR ".join(cond or ["0"]) + ")")
    return " AND ".join(parts), params


LIST_COLUMNS = ("t.id, t.subject, t.status, t.priority, t.assignee_id, t.created_at, t.updated_at, "
                "c.name AS customer, u.display_name AS assignee, u.username AS assignee_username")


def list_tickets(state: dict, me: int | None, offset: int, limit: int) -> list[dict]:
    where, params = where_clause(state, me)
    order = SORTS.get(state.get("sort"), SORTS["newest"])
    with reading() as db:
        rows = db.execute(f"SELECT {LIST_COLUMNS} {BASE_FROM} WHERE {where} ORDER BY {order} "
                          "LIMIT ? OFFSET ?", [*params, limit, offset])
        return [dict(r) for r in rows]


def count_tickets(state: dict, me: int | None) -> int:
    where, params = where_clause(state, me)
    with reading() as db:
        return db.execute(f"SELECT count(*) {BASE_FROM} WHERE {where}", params).fetchone()[0]


def status_counts(state: dict, me: int | None) -> dict[str, int]:
    """Per-status counts for the view, search and the other filters."""
    where, params = where_clause(state, me, with_status=False)
    with reading() as db:
        rows = db.execute(f"SELECT t.status, count(*) {BASE_FROM} WHERE {where} GROUP BY t.status", params)
        found = dict(rows.fetchall())
    return {s: found.get(s, 0) for s in STATUSES}


def view_counts(me: int | None) -> dict[str, int]:
    with reading() as db:
        row = db.execute(
            "SELECT count(*),"
            f" coalesce(sum(t.assignee_id = ? AND {ACTIVE}), 0),"
            f" coalesce(sum(t.assignee_id IS NULL AND {ACTIVE}), 0),"
            f" coalesce(sum(t.priority = 'urgent' AND {ACTIVE}), 0)"
            " FROM tickets t", (me or -1,)).fetchone()
    return dict(zip(VIEWS, row, strict=True))


def export_rows(state: dict, me: int | None, chunk: int = 500) -> Iterator[list[sqlite3.Row]]:
    """Every matching ticket for the CSV export, in chunks, in the list's order."""
    where, params = where_clause(state, me)
    order = SORTS.get(state.get("sort"), SORTS["newest"])
    with reading() as db:
        cur = db.execute(
            "SELECT t.id, t.subject, c.name AS customer, t.status, t.priority, "
            "coalesce(u.username, '') AS assignee, t.created_at, t.updated_at "
            f"{BASE_FROM} WHERE {where} ORDER BY {order}", params)
        while rows := cur.fetchmany(chunk):
            yield rows


# ── one ticket ───────────────────────────────────────────────────────────

def ticket(tid: int) -> dict | None:
    with reading() as db:
        row = db.execute(
            "SELECT t.*, c.name AS customer, c.email AS customer_email, c.company "
            "FROM tickets t JOIN customers c ON c.id = t.customer_id WHERE t.id = ?", (tid,)).fetchone()
        if not row:
            return None
        data = dict(row)
        data["events"] = [dict(r) for r in db.execute(
            "SELECT e.*, u.display_name AS author FROM ticket_events e JOIN users u ON u.id = e.user_id "
            "WHERE e.ticket_id = ? ORDER BY e.at, e.id", (tid,))]
        data["comments"] = [dict(r) for r in db.execute(
            "SELECT m.*, u.display_name AS author FROM comments m JOIN users u ON u.id = m.user_id "
            "WHERE m.ticket_id = ? ORDER BY m.created_at, m.id", (tid,))]
        data["attachments"] = [dict(r) for r in db.execute(
            "SELECT id, filename, content_type, size, uploaded_at FROM attachments "
            "WHERE ticket_id = ? ORDER BY id", (tid,))]
    return data


def attachment(aid: int) -> dict | None:
    with reading() as db:
        row = db.execute("SELECT * FROM attachments WHERE id = ?", (aid,)).fetchone()
    return dict(row) if row else None


EDITABLE = ("subject", "status", "priority", "assignee_id", "contact_email")


def _raw(value) -> str:
    return "" if value is None else str(value)


def _apply(db: sqlite3.Connection, tid: int, user_id: int, changes: dict, at: str) -> list[str]:
    row = db.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
    if not row:
        return []
    changed = [f for f, v in changes.items() if f in EDITABLE and row[f] != v]
    if not changed:
        return []
    sets = ", ".join(f"{f} = ?" for f in changed)
    db.execute(f"UPDATE tickets SET {sets}, updated_at = ? WHERE id = ?",
               [*(changes[f] for f in changed), at, tid])
    db.executemany(
        "INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value) VALUES (?, ?, ?, ?, ?, ?)",
        [(tid, at, user_id, f, _raw(row[f]), _raw(changes[f])) for f in changed])
    return changed


def update_ticket(tid: int, user_id: int, **changes) -> list[str]:
    """Apply field changes with one event per changed field; return the changed fields."""
    with writing() as db:
        return _apply(db, tid, user_id, changes, now_iso())


def bulk_status(ids: list[int], status: str, user_id: int) -> int:
    at = now_iso()
    with writing() as db:
        for tid in ids:
            _apply(db, tid, user_id, {"status": status}, at)
    return len(ids)


def add_comment(tid: int, user_id: int, body: str) -> None:
    at = now_iso()
    with writing() as db:
        db.execute("INSERT INTO comments (ticket_id, user_id, body, created_at) VALUES (?, ?, ?, ?)",
                   (tid, user_id, body, at))
        db.execute("UPDATE tickets SET updated_at = ? WHERE id = ?", (at, tid))


def create_ticket(subject: str, description: str, customer_id: int, contact_email: str,
                  priority: str, files: list[dict]) -> int:
    at = now_iso()
    with writing() as db:
        cur = db.execute(
            "INSERT INTO tickets (subject, description, status, priority, customer_id, assignee_id,"
            " contact_email, created_at, updated_at) VALUES (?, ?, 'open', ?, ?, NULL, ?, ?, ?)",
            (subject, description, priority, customer_id, contact_email, at, at))
        tid = cur.lastrowid
        db.executemany(
            "INSERT INTO attachments (ticket_id, filename, content_type, size, data, uploaded_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [(tid, f["name"], f["type"], len(f["data"]), f["data"], at) for f in files])
    return tid


# ── delete and undo ──────────────────────────────────────────────────────
# A deleted ticket is kept as a snapshot file next to the database (not in
# memory: the undo may reach another gunicorn worker), then restored with its
# original ids.

UNDO_DIR = Path(DB_PATH).resolve().parent / "undo"
UNDO_TTL = timedelta(minutes=30)


def delete_ticket(tid: int) -> str | None:
    with writing() as db:
        row = db.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
        if not row:
            return None
        snapshot = {
            "ticket": dict(row),
            **{table: [dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE ticket_id = ?", (tid,))]
               for table in ("ticket_events", "comments", "attachments")},
        }
        for table in ("ticket_events", "comments", "attachments"):
            db.execute(f"DELETE FROM {table} WHERE ticket_id = ?", (tid,))
        db.execute("DELETE FROM tickets WHERE id = ?", (tid,))
    UNDO_DIR.mkdir(exist_ok=True)
    token = uuid.uuid4().hex
    (UNDO_DIR / f"{token}.pickle").write_bytes(pickle.dumps(snapshot))
    _prune_undo()
    return token


def undo_delete(token: str) -> int | None:
    if not token.isalnum():
        return None
    path = UNDO_DIR / f"{token}.pickle"
    if not path.exists():
        return None
    snapshot = pickle.loads(path.read_bytes())
    with writing() as db:
        for table, rows in (("tickets", [snapshot["ticket"]]), ("ticket_events", snapshot["ticket_events"]),
                            ("comments", snapshot["comments"]), ("attachments", snapshot["attachments"])):
            for r in rows:
                cols = ", ".join(r)
                db.execute(f"INSERT INTO {table} ({cols}) VALUES ({', '.join('?' * len(r))})", list(r.values()))
    path.unlink(missing_ok=True)
    return snapshot["ticket"]["id"]


def _prune_undo() -> None:
    limit = time.time() - UNDO_TTL.total_seconds()
    for p in UNDO_DIR.glob("*.pickle"):
        if p.stat().st_mtime < limit:
            p.unlink(missing_ok=True)


# ── board ────────────────────────────────────────────────────────────────

def board(q: str, per_column: int = 20) -> dict[str, dict]:
    state = {"q": q}
    where, params = where_clause(state, None)
    out = {}
    with reading() as db:
        for status in STATUSES:
            total = db.execute(f"SELECT count(*) {BASE_FROM} WHERE {where} AND t.status = ?",
                               [*params, status]).fetchone()[0]
            cards = [dict(r) for r in db.execute(
                f"SELECT {LIST_COLUMNS} {BASE_FROM} WHERE {where} AND t.status = ? "
                "ORDER BY t.updated_at DESC, t.id DESC LIMIT ?", [*params, status, per_column])]
            out[status] = {"total": total, "cards": cards}
    return out


# ── dashboard ────────────────────────────────────────────────────────────

def dashboard(days: int) -> dict:
    now = datetime.now(UTC)
    today = now.strftime("%Y-%m-%dT00:00:00Z")
    yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
    week = (now - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    two_weeks = (now - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    since = (now - timedelta(days=days - 1)).strftime("%Y-%m-%dT00:00:00Z")
    with reading() as db:
        one = lambda sql, *p: db.execute(sql, p).fetchone()[0]  # noqa: E731
        tiles = {
            "open": one(f"SELECT count(*) FROM tickets t WHERE {ACTIVE}"),
            "urgent": one(f"SELECT count(*) FROM tickets t WHERE t.priority = 'urgent' AND {ACTIVE}"),
            "today": one("SELECT count(*) FROM tickets WHERE created_at >= ?", today),
            "yesterday": one("SELECT count(*) FROM tickets WHERE created_at >= ? AND created_at < ?",
                             yesterday, today),
            "resolved_week": one("SELECT count(*) FROM tickets WHERE status = 'resolved' AND updated_at >= ?",
                                 week),
            "resolved_prev": one("SELECT count(*) FROM tickets WHERE status = 'resolved' AND updated_at >= ?"
                                 " AND updated_at < ?", two_weeks, week),
        }
        by_status = dict(db.execute("SELECT status, count(*) FROM tickets GROUP BY status").fetchall())
        per_day = dict(db.execute(
            "SELECT substr(created_at, 1, 10) d, count(*) FROM tickets WHERE created_at >= ? GROUP BY d",
            (since,)).fetchall())
        top = [dict(r) for r in db.execute(
            f"SELECT c.name, c.company, count(*) AS n FROM tickets t JOIN customers c ON c.id = t.customer_id "
            f"WHERE {ACTIVE} GROUP BY c.id ORDER BY n DESC, c.name LIMIT 5")]
    dates = [(now - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d") for i in range(days)]
    return {
        "tiles": tiles,
        "by_status": {s: by_status.get(s, 0) for s in STATUSES},
        "per_day": [(d, per_day.get(d, 0)) for d in dates],
        "top": top,
    }
