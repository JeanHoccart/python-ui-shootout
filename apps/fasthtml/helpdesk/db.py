"""SQLite access: one connection per worker thread, plain SQL.

The schema belongs to `data/seed.py`; this module never creates or migrates it.
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

DB_PATH = os.environ.get("HELPDESK_DB", os.path.join(os.path.dirname(__file__), "..", ".data", "helpdesk.db"))

STATUSES = ["open", "pending", "resolved", "closed"]
PRIORITIES = ["urgent", "high", "normal", "low"]
ACTIVE = "t.status IN ('open', 'pending')"
SORTS = {"newest": "Newest", "oldest": "Oldest", "priority": "Priority"}
ORDER = {
    "newest": "t.created_at DESC, t.id DESC",
    "oldest": "t.created_at ASC, t.id ASC",
    "priority": "CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END,"
                " t.created_at DESC, t.id DESC",
}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s.]+$")
PAGE = 50

_local = threading.local()


def conn() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None:
        c = sqlite3.connect(DB_PATH, timeout=15, isolation_level=None, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA busy_timeout = 15000")
        _local.conn = c
    return c


def q(sql: str, params=()) -> list[sqlite3.Row]:
    return conn().execute(sql, params).fetchall()


def q1(sql: str, params=()):
    return conn().execute(sql, params).fetchone()


@contextmanager
def write():
    """A write transaction; BEGIN IMMEDIATE serialises concurrent writers."""
    c = conn()
    c.execute("BEGIN IMMEDIATE")
    try:
        yield c
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ── users ─────────────────────────────────────────────────────────────────

def users() -> list[sqlite3.Row]:
    return q("SELECT id, username, display_name, role FROM users ORDER BY id")


def user(uid) -> sqlite3.Row | None:
    return q1("SELECT id, username, display_name, role FROM users WHERE id = ?", (uid,))


def check_login(username: str, password: str) -> sqlite3.Row | None:
    digest = hashlib.sha256(password.encode()).hexdigest()
    return q1("SELECT id, username, display_name, role FROM users WHERE username = ? AND password_sha256 = ?",
              (username, digest))


def user_names() -> dict[int, str]:
    return {u["id"]: u["display_name"] for u in users()}


# ── list state (the view lives in the URL) ────────────────────────────────

VIEWS = {
    "all": ("All tickets", "1=1"),
    "mine": ("My tickets", f"t.assignee_id = :me AND {ACTIVE}"),
    "unassigned": ("Unassigned", f"t.assignee_id IS NULL AND {ACTIVE}"),
    "urgent": ("Urgent", f"t.priority = 'urgent' AND {ACTIVE}"),
}


@dataclass
class ListState:
    """Everything that defines a screen: view, search, filters, sort, open ticket."""
    view: str = "all"
    q: str = ""
    status: list[str] = field(default_factory=list)
    priority: list[str] = field(default_factory=list)
    assignee: list[str] = field(default_factory=list)  # user ids as strings, "none" = unassigned
    sort: str = "newest"
    ticket: int | None = None
    page: str = "tickets"  # tickets | board | dashboard

    @classmethod
    def parse(cls, params) -> "ListState":
        """Build from a Starlette multi-dict (query string or form)."""
        def many(name, allowed=None):
            vals = [v for v in params.getlist(name) if v]
            return list(dict.fromkeys(v for v in vals if allowed is None or v in allowed))
        view = params.get("view") or "all"
        sort = params.get("sort") or "newest"
        ticket = params.get("ticket") or ""
        page = params.get("page") or "tickets"
        return cls(
            view=view if view in VIEWS else "all",
            q=(params.get("q") or "").strip(),
            status=[s for s in STATUSES if s in many("status")],
            priority=[p for p in PRIORITIES if p in many("priority")],
            assignee=many("assignee"),
            sort=sort if sort in SORTS else "newest",
            ticket=int(ticket) if ticket.isdigit() else None,
            page=page if page in ("tickets", "board", "dashboard") else "tickets",
        )

    def url(self, **changes) -> str:
        """The canonical, shareable URL of this state (defaults omitted)."""
        s = replace(self, **changes)
        params = []
        if s.page == "tickets":
            if s.view != "all": params.append(("view", s.view))
            if s.q: params.append(("q", s.q))
            params += [("status", v) for v in s.status]
            params += [("priority", v) for v in s.priority]
            params += [("assignee", v) for v in s.assignee]
            if s.sort != "newest": params.append(("sort", s.sort))
        elif s.page == "board" and s.q:
            params.append(("q", s.q))
        if s.ticket: params.append(("ticket", s.ticket))
        return f"/{s.page}" + (f"?{urlencode(params)}" if params else "")

    def filtered(self) -> bool:
        return bool(self.q or self.status or self.priority or self.assignee)


def _search_sql(text: str) -> tuple[str, dict]:
    if not text:
        return "1=1", {}
    like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return ("(lower(t.subject) LIKE lower(:like) ESCAPE '\\' OR lower(c.name) LIKE lower(:like) ESCAPE '\\')",
            {"like": like})


def where(state: ListState, me: int, skip: str | None = None) -> tuple[str, dict]:
    """WHERE clause for a state; `skip` leaves one filter out (for the status counts)."""
    parts, params = [VIEWS[state.view][1]], {"me": me}
    sql, p = _search_sql(state.q)
    parts.append(sql)
    params |= p
    if state.status and skip != "status":
        parts.append("t.status IN (%s)" % ",".join(f":s{i}" for i in range(len(state.status))))
        params |= {f"s{i}": v for i, v in enumerate(state.status)}
    if state.priority:
        parts.append("t.priority IN (%s)" % ",".join(f":p{i}" for i in range(len(state.priority))))
        params |= {f"p{i}": v for i, v in enumerate(state.priority)}
    if state.assignee:
        ors = []
        ids = [int(a) for a in state.assignee if a.isdigit()]
        if "none" in state.assignee:
            ors.append("t.assignee_id IS NULL")
        if ids:
            ors.append("t.assignee_id IN (%s)" % ",".join(f":a{i}" for i in range(len(ids))))
            params |= {f"a{i}": v for i, v in enumerate(ids)}
        parts.append("(" + " OR ".join(ors or ["0"]) + ")")
    return " AND ".join(parts), params


FROM = "FROM tickets t JOIN customers c ON c.id = t.customer_id LEFT JOIN users u ON u.id = t.assignee_id"
ROW_COLS = ("t.id, t.subject, t.status, t.priority, t.created_at, t.updated_at, t.assignee_id,"
            " c.name AS customer, u.display_name AS assignee")


def count(state: ListState, me: int) -> int:
    sql, params = where(state, me)
    return q1(f"SELECT count(*) {FROM} WHERE {sql}", params)[0]


def status_counts(state: ListState, me: int) -> dict[str, int]:
    sql, params = where(state, me, skip="status")
    rows = q(f"SELECT t.status, count(*) {FROM} WHERE {sql} GROUP BY t.status", params)
    return {s: 0 for s in STATUSES} | {r[0]: r[1] for r in rows}


def rows(state: ListState, me: int, offset: int = 0, limit: int = PAGE) -> list[sqlite3.Row]:
    sql, params = where(state, me)
    return q(f"SELECT {ROW_COLS} {FROM} WHERE {sql} ORDER BY {ORDER[state.sort]} LIMIT :lim OFFSET :off",
             params | {"lim": limit, "off": offset})


def view_counts(me: int) -> dict[str, int]:
    r = q1(f"""SELECT count(*),
                 coalesce(sum(t.assignee_id = :me AND {ACTIVE}), 0),
                 coalesce(sum(t.assignee_id IS NULL AND {ACTIVE}), 0),
                 coalesce(sum(t.priority = 'urgent' AND {ACTIVE}), 0)
               FROM tickets t""", {"me": me})
    return dict(zip(VIEWS, r))


# ── one ticket ────────────────────────────────────────────────────────────

def ticket(tid: int) -> sqlite3.Row | None:
    return q1("SELECT t.*, c.name AS customer, c.company, c.email AS customer_email, u.display_name AS assignee "
              f"{FROM} WHERE t.id = ?", (tid,))


def timeline(tid: int) -> list[dict]:
    """Comments and field changes, oldest first (the description comes before them)."""
    items = [dict(r) | {"kind": "comment"} for r in q(
        "SELECT cm.id, cm.body, cm.created_at AS at, u.display_name AS author FROM comments cm "
        "JOIN users u ON u.id = cm.user_id WHERE cm.ticket_id = ?", (tid,))]
    items += [dict(r) | {"kind": "event"} for r in q(
        "SELECT e.id, e.at, e.field, e.old_value, e.new_value, u.display_name AS author FROM ticket_events e "
        "JOIN users u ON u.id = e.user_id WHERE e.ticket_id = ?", (tid,))]
    return sorted(items, key=lambda i: (i["at"], i["kind"] == "comment", i["id"]))


def attachments(tid: int) -> list[sqlite3.Row]:
    return q("SELECT id, filename, content_type, size FROM attachments WHERE ticket_id = ? ORDER BY id", (tid,))


def attachment(aid: int) -> sqlite3.Row | None:
    return q1("SELECT * FROM attachments WHERE id = ?", (aid,))


def customers(text: str = "") -> list[sqlite3.Row]:
    like = "%" + text.strip().lower() + "%"
    return q("SELECT id, name, email, company FROM customers WHERE lower(name) LIKE ? ORDER BY name", (like,))


def customer(cid) -> sqlite3.Row | None:
    return q1("SELECT id, name, email, company FROM customers WHERE id = ?", (cid,))


# ── writes (each one: updated_at + one event per changed field) ───────────

EDITABLE = ("subject", "status", "priority", "assignee_id", "contact_email")


def _raw(value) -> str:
    return "" if value is None else str(value)


def update_ticket(tid: int, uid: int, **changes) -> list[str] | None:
    """Apply changes; returns the changed fields, or None if the ticket is gone."""
    with write() as c:
        cur = c.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
        if cur is None:
            return None
        changed = [k for k, v in changes.items() if k in EDITABLE and _raw(cur[k]) != _raw(v)]
        if not changed:
            return []
        at = now_iso()
        sets = ", ".join(f"{k} = :{k}" for k in changed)
        c.execute(f"UPDATE tickets SET {sets}, updated_at = :at WHERE id = :id",
                  {k: changes[k] for k in changed} | {"at": at, "id": tid})
        c.executemany("INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value) "
                      "VALUES (?, ?, ?, ?, ?, ?)",
                      [(tid, at, uid, k, _raw(cur[k]), _raw(changes[k])) for k in changed])
        return changed


def bulk_status(ids: list[int], status: str, uid: int) -> list[int]:
    """Set one status on many tickets at once; returns the ids actually changed."""
    done = []
    with write() as c:
        at = now_iso()
        for tid in ids:
            cur = c.execute("SELECT status FROM tickets WHERE id = ?", (tid,)).fetchone()
            if cur is None or cur[0] == status:
                continue
            c.execute("UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?", (status, at, tid))
            c.execute("INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value) "
                      "VALUES (?, ?, ?, 'status', ?, ?)", (tid, at, uid, cur[0], status))
            done.append(tid)
    return done


def add_comment(tid: int, uid: int, body: str) -> bool:
    with write() as c:
        at = now_iso()
        if c.execute("UPDATE tickets SET updated_at = ? WHERE id = ?", (at, tid)).rowcount == 0:
            return False
        c.execute("INSERT INTO comments (ticket_id, user_id, body, created_at) VALUES (?, ?, ?, ?)",
                  (tid, uid, body, at))
    return True


def create_ticket(subject, description, customer_id, contact_email, priority, files) -> int:
    with write() as c:
        at = now_iso()
        tid = c.execute(
            "INSERT INTO tickets (subject, description, status, priority, customer_id, assignee_id, contact_email,"
            " created_at, updated_at) VALUES (?, ?, 'open', ?, ?, NULL, ?, ?, ?)",
            (subject, description, priority, customer_id, contact_email, at, at)).lastrowid
        c.executemany("INSERT INTO attachments (ticket_id, filename, content_type, size, data, uploaded_at)"
                      " VALUES (?, ?, ?, ?, ?, ?)",
                      [(tid, name, ctype, len(data), data, at) for name, ctype, data in files])
    return tid


CHILDREN = ("ticket_events", "comments", "attachments")


def delete_ticket(tid: int) -> dict | None:
    """Delete a ticket and everything attached to it; return a snapshot for undo."""
    with write() as c:
        row = c.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
        if row is None:
            return None
        snap = {"tickets": [dict(row)]}
        for table in CHILDREN:
            snap[table] = [dict(r) for r in c.execute(f"SELECT * FROM {table} WHERE ticket_id = ?", (tid,))]
            c.execute(f"DELETE FROM {table} WHERE ticket_id = ?", (tid,))
        c.execute("DELETE FROM tickets WHERE id = ?", (tid,))
    return snap


def restore_ticket(snap: dict) -> bool:
    """Put a deleted ticket back exactly as it was (same ids). False if its id was taken meanwhile."""
    def insert(c, table, r):
        c.execute(f"INSERT INTO {table} ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))

    with write() as c:
        try:
            insert(c, "tickets", snap["tickets"][0])
        except sqlite3.IntegrityError:
            return False
        for table in CHILDREN:
            for r in snap[table]:
                try:
                    insert(c, table, r)
                except sqlite3.IntegrityError:  # rowid reused since the delete: keep the row, new id
                    insert(c, table, {k: v for k, v in r.items() if k != "id"})
    return True


# ── board, export, dashboard ──────────────────────────────────────────────

def board(text: str, per_column: int = 20) -> dict[str, tuple[int, list]]:
    sql, params = _search_sql(text)
    out = {}
    for s in STATUSES:
        total = q1(f"SELECT count(*) {FROM} WHERE t.status = :st AND {sql}", params | {"st": s})[0]
        cards = q(f"SELECT {ROW_COLS} {FROM} WHERE t.status = :st AND {sql} "
                  "ORDER BY t.updated_at DESC, t.id DESC LIMIT :n", params | {"st": s, "n": per_column})
        out[s] = (total, cards)
    return out


def export_chunk(state: ListState, me: int, offset: int, size: int) -> list[sqlite3.Row]:
    sql, params = where(state, me)
    return q("SELECT t.id, t.subject, c.name AS customer, t.status, t.priority, coalesce(u.username, '') AS assignee,"
             f" t.created_at, t.updated_at {FROM} WHERE {sql} ORDER BY {ORDER[state.sort]} LIMIT :lim OFFSET :off",
             params | {"lim": size, "off": offset})


def dashboard(days: int) -> dict:
    now = datetime.now(UTC)
    today = now.strftime("%Y-%m-%d")
    iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")
    week, two_weeks = iso(now - timedelta(days=7)), iso(now - timedelta(days=14))
    yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
    r = q1("""SELECT
        coalesce(sum(status IN ('open','pending')), 0),
        coalesce(sum(priority = 'urgent' AND status IN ('open','pending')), 0),
        coalesce(sum(created_at >= :today), 0),
        coalesce(sum(created_at >= :yesterday AND created_at < :today), 0),
        coalesce(sum(status = 'resolved' AND updated_at >= :week), 0),
        coalesce(sum(status = 'resolved' AND updated_at >= :two AND updated_at < :week), 0)
        FROM tickets""", {"today": today + "T00:00:00Z", "yesterday": yesterday + "T00:00:00Z",
                          "week": week, "two": two_weeks})
    start = (now - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    per_day = {row[0]: row[1] for row in q(
        "SELECT substr(created_at, 1, 10) d, count(*) FROM tickets WHERE created_at >= ? GROUP BY d",
        (start + "T00:00:00Z",))}
    series = []
    for i in range(days - 1, -1, -1):
        d = (now - timedelta(days=i)).strftime("%Y-%m-%d")
        series.append((d, per_day.get(d, 0)))
    by_status = {s: 0 for s in STATUSES} | {row[0]: row[1] for row in q(
        "SELECT status, count(*) FROM tickets GROUP BY status")}
    top = q("SELECT c.name, c.company, count(*) n FROM tickets t JOIN customers c ON c.id = t.customer_id "
            "WHERE t.status IN ('open','pending') GROUP BY c.id ORDER BY n DESC, c.name LIMIT 5")
    return {"open": r[0], "urgent": r[1], "today": r[2], "yesterday": r[3], "week": r[4], "prev_week": r[5],
            "series": series, "by_status": by_status, "top": top}
