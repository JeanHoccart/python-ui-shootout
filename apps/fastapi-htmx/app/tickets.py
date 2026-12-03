"""Ticket queries and writes. Plain SQL, no ORM: the schema is small and fixed."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from .db import now_iso, write

STATUSES = ("open", "pending", "resolved", "closed")
PRIORITIES = ("low", "normal", "high", "urgent")
ACTIVE = "t.status IN ('open', 'pending')"

VIEWS = {  # key: (label, icon)
    "all": ("All tickets", "inbox"),
    "mine": ("My tickets", "person"),
    "unassigned": ("Unassigned", "person-dash"),
    "urgent": ("Urgent", "exclamation-octagon"),
}
SORTS = {
    "newest": ("Newest", "t.created_at DESC, t.id DESC"),
    "oldest": ("Oldest", "t.created_at ASC, t.id ASC"),
    "priority": ("Priority", "CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 "
                             "WHEN 'normal' THEN 2 ELSE 3 END, t.created_at DESC, t.id DESC"),
}
PAGE_SIZE = 50
SUBJECT_MAX = 120
REPLY_MAX = 2000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s.]+$")

ROW_SELECT = """
SELECT t.id, t.subject, t.status, t.priority, t.created_at, t.updated_at, t.assignee_id,
       c.name AS customer, u.display_name AS assignee
FROM tickets t
JOIN customers c ON c.id = t.customer_id
LEFT JOIN users u ON u.id = t.assignee_id
"""
FROM = "FROM tickets t JOIN customers c ON c.id = t.customer_id"


def like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


SEARCH_SQL = "(t.subject LIKE ? ESCAPE '\\' OR c.name LIKE ? ESCAPE '\\')"


# ── the list query (everything that lives in the URL) ────────────────────

@dataclass(frozen=True)
class ListQuery:
    view: str = "all"
    q: str = ""
    status: tuple[str, ...] = ()
    priority: tuple[str, ...] = ()
    assignee: tuple[str, ...] = ()  # "none" or a user id
    sort: str = "newest"

    @classmethod
    def parse(cls, params: Any) -> ListQuery:
        """From request query params or form data (both are multi-dicts)."""
        def many(name: str, allowed: tuple[str, ...] | None = None) -> tuple[str, ...]:
            values = [v for v in params.getlist(name) if v]
            if allowed is not None:
                values = [v for v in allowed if v in values]  # canonical order, no duplicates
            return tuple(dict.fromkeys(values))

        view = params.get("view") or "all"
        sort = params.get("sort") or "newest"
        assignee = tuple(v for v in many("assignee") if v == "none" or v.isdigit())
        return cls(
            view=view if view in VIEWS else "all",
            q=(params.get("q") or "").strip()[:200],
            status=many("status", STATUSES),
            priority=many("priority", PRIORITIES),
            assignee=assignee,
            sort=sort if sort in SORTS else "newest",
        )

    def params(self) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        if self.view != "all":
            out.append(("view", self.view))
        if self.q:
            out.append(("q", self.q))
        out += [("status", s) for s in self.status]
        out += [("priority", p) for p in self.priority]
        out += [("assignee", a) for a in self.assignee]
        if self.sort != "newest":
            out.append(("sort", self.sort))
        return out

    def qs(self, **extra: Any) -> str:
        return urlencode(self.params() + [(k, str(v)) for k, v in extra.items() if v not in (None, "")])

    def url(self, path: str = "/tickets", **extra: Any) -> str:
        pairs = self.params() + [(k, str(v)) for k, v in extra.items() if v not in (None, "")]
        return path + ("?" + urlencode(pairs) if pairs else "")

    def with_(self, **changes: Any) -> ListQuery:
        return replace(self, **changes)

    @property
    def filtered(self) -> bool:
        return bool(self.q or self.status or self.priority or self.assignee)

    def where(self, user_id: int, *, with_status: bool = True) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        args: list[Any] = []
        if self.view == "mine":
            clauses.append(f"t.assignee_id = ? AND {ACTIVE}")
            args.append(user_id)
        elif self.view == "unassigned":
            clauses.append(f"t.assignee_id IS NULL AND {ACTIVE}")
        elif self.view == "urgent":
            clauses.append(f"t.priority = 'urgent' AND {ACTIVE}")
        if self.q:
            clauses.append(SEARCH_SQL)
            args += [like(self.q), like(self.q)]
        if with_status and self.status:
            clauses.append(f"t.status IN ({','.join('?' * len(self.status))})")
            args += list(self.status)
        if self.priority:
            clauses.append(f"t.priority IN ({','.join('?' * len(self.priority))})")
            args += list(self.priority)
        if self.assignee:
            ids = [int(a) for a in self.assignee if a != "none"]
            parts = []
            if "none" in self.assignee:
                parts.append("t.assignee_id IS NULL")
            if ids:
                parts.append(f"t.assignee_id IN ({','.join('?' * len(ids))})")
                args += ids
            clauses.append("(" + " OR ".join(parts) + ")")
        return (" AND ".join(clauses) or "1=1"), args


@dataclass
class ListResult:
    rows: list[sqlite3.Row]
    total: int
    status_counts: dict[str, int] = field(default_factory=dict)


def status_counts(conn: sqlite3.Connection, lq: ListQuery, user_id: int) -> dict[str, int]:
    where, args = lq.where(user_id, with_status=False)
    counts = dict.fromkeys(STATUSES, 0)
    for status, n in conn.execute(f"SELECT t.status, count(*) {FROM} WHERE {where} GROUP BY t.status", args):
        counts[status] = n
    return counts


def list_tickets(conn: sqlite3.Connection, lq: ListQuery, user_id: int, *,
                 offset: int = 0, limit: int = PAGE_SIZE) -> ListResult:
    counts = status_counts(conn, lq, user_id)
    total = sum(n for s, n in counts.items() if not lq.status or s in lq.status)
    where, args = lq.where(user_id)
    rows = conn.execute(f"{ROW_SELECT} WHERE {where} ORDER BY {SORTS[lq.sort][1]} LIMIT ? OFFSET ?",
                        [*args, limit, offset]).fetchall()
    return ListResult(rows=rows, total=total, status_counts=counts)


def export_query(lq: ListQuery, user_id: int) -> tuple[str, list[Any]]:
    where, args = lq.where(user_id)
    sql = (f"SELECT t.id, t.subject, c.name, t.status, t.priority, coalesce(u.username, ''), "
           f"t.created_at, t.updated_at {FROM} LEFT JOIN users u ON u.id = t.assignee_id "
           f"WHERE {where} ORDER BY {SORTS[lq.sort][1]}")
    return sql, args


def filter_choices(user_rows: list[sqlite3.Row]) -> list[tuple[str, str, str, list[tuple[str, str]]]]:
    """The multi-select filters: (param, label, icon, [(option label, value)])."""
    return [
        ("priority", "Priority", "flag", [(p.capitalize(), p) for p in reversed(PRIORITIES)]),
        ("assignee", "Assignee", "person",
         [("Unassigned", "none")] + [(u["display_name"], str(u["id"])) for u in user_rows]),
    ]


def view_counts(conn: sqlite3.Connection, user_id: int) -> dict[str, int]:
    row = conn.execute(f"""
        SELECT count(*),
               coalesce(sum(t.assignee_id = ? AND {ACTIVE}), 0),
               coalesce(sum(t.assignee_id IS NULL AND {ACTIVE}), 0),
               coalesce(sum(t.priority = 'urgent' AND {ACTIVE}), 0)
        FROM tickets t""", (user_id,)).fetchone()
    return dict(zip(VIEWS, row))


# ── one ticket ────────────────────────────────────────────────────────────

def users(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT id, username, display_name, role FROM users ORDER BY display_name").fetchall()


def get_ticket(conn: sqlite3.Connection, tid: int) -> sqlite3.Row | None:
    return conn.execute("""
        SELECT t.*, c.name AS customer, c.email AS customer_email, c.company,
               u.display_name AS assignee
        FROM tickets t JOIN customers c ON c.id = t.customer_id
        LEFT JOIN users u ON u.id = t.assignee_id WHERE t.id = ?""", (tid,)).fetchone()


FIELD_LABELS = {"subject": "subject", "status": "status", "priority": "priority",
                "assignee_id": "assignee", "contact_email": "contact email"}


def display_value(conn_users: dict[str, str], fld: str, raw: str) -> str:
    if raw == "":
        return "—"
    if fld in ("status", "priority"):
        return raw.capitalize()
    if fld == "assignee_id":
        return conn_users.get(raw, f"user {raw}")
    return raw


def timeline(conn: sqlite3.Connection, ticket: sqlite3.Row) -> list[dict[str, Any]]:
    """Description, comments and events, oldest first."""
    names = {str(r["id"]): r["display_name"] for r in users(conn)}
    items: list[dict[str, Any]] = [{
        "kind": "description", "at": ticket["created_at"], "author": ticket["customer"],
        "body": ticket["description"], "order": (ticket["created_at"], 0, 0)}]
    for c in conn.execute("""SELECT c.id, c.body, c.created_at, c.user_id, u.display_name
                             FROM comments c JOIN users u ON u.id = c.user_id
                             WHERE c.ticket_id = ?""", (ticket["id"],)):
        items.append({"kind": "comment", "at": c["created_at"], "author": c["display_name"],
                      "user_id": c["user_id"], "body": c["body"], "order": (c["created_at"], 1, c["id"])})
    for e in conn.execute("""SELECT e.id, e.at, e.field, e.old_value, e.new_value, u.display_name
                             FROM ticket_events e JOIN users u ON u.id = e.user_id
                             WHERE e.ticket_id = ?""", (ticket["id"],)):
        items.append({"kind": "event", "at": e["at"], "author": e["display_name"],
                      "field": FIELD_LABELS.get(e["field"], e["field"]),
                      "old": display_value(names, e["field"], e["old_value"]),
                      "new": display_value(names, e["field"], e["new_value"]),
                      "order": (e["at"], 1, e["id"])})
    items.sort(key=lambda i: i["order"])
    return items


def attachments(conn: sqlite3.Connection, tid: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT id, filename, content_type, size FROM attachments WHERE ticket_id = ?"
                        " ORDER BY id", (tid,)).fetchall()


# ── validation ────────────────────────────────────────────────────────────

SUBJECT_ERROR = "Subject must be between 3 and 120 characters"
EMAIL_ERROR = "Enter a valid email address"


def validate_subject(value: str) -> str | None:
    return None if 3 <= len(value.strip()) <= SUBJECT_MAX else SUBJECT_ERROR


def validate_email(value: str) -> str | None:
    return None if EMAIL_RE.match(value.strip()) else EMAIL_ERROR


# ── writes ────────────────────────────────────────────────────────────────

EDITABLE = ("subject", "status", "priority", "assignee_id", "contact_email")


def raw(value: Any) -> str:
    return "" if value is None else str(value)


def update_ticket(conn: sqlite3.Connection, tid: int, user_id: int, changes: dict[str, Any]) -> list[str]:
    """Apply changes with one event per changed field. Returns the changed fields."""
    with write(conn):
        row = conn.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
        if row is None:
            return []
        changed = {k: v for k, v in changes.items() if k in EDITABLE and raw(row[k]) != raw(v)}
        if not changed:
            return []
        at = now_iso()
        sets = ", ".join(f"{k} = ?" for k in changed)
        conn.execute(f"UPDATE tickets SET {sets}, updated_at = ? WHERE id = ?", [*changed.values(), at, tid])
        conn.executemany(
            "INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value) VALUES (?, ?, ?, ?, ?, ?)",
            [(tid, at, user_id, k, raw(row[k]), raw(v)) for k, v in changed.items()])
        return list(changed)


def bulk_status(conn: sqlite3.Connection, ids: list[int], status: str, user_id: int) -> int:
    with write(conn):
        marks = ",".join("?" * len(ids))
        rows = conn.execute(f"SELECT id, status FROM tickets WHERE id IN ({marks}) AND status != ?",
                            [*ids, status]).fetchall()
        at = now_iso()
        conn.executemany("UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?",
                         [(status, at, r["id"]) for r in rows])
        conn.executemany(
            "INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value)"
            " VALUES (?, ?, ?, 'status', ?, ?)", [(r["id"], at, user_id, r["status"], status) for r in rows])
    return len(rows)


def add_comment(conn: sqlite3.Connection, tid: int, user_id: int, body: str) -> bool:
    with write(conn):
        if conn.execute("SELECT 1 FROM tickets WHERE id = ?", (tid,)).fetchone() is None:
            return False
        at = now_iso()
        conn.execute("INSERT INTO comments (ticket_id, user_id, body, created_at) VALUES (?, ?, ?, ?)",
                     (tid, user_id, body, at))
        conn.execute("UPDATE tickets SET updated_at = ? WHERE id = ?", (at, tid))
    return True


def create_ticket(conn: sqlite3.Connection, *, subject: str, description: str, priority: str,
                  customer_id: int, contact_email: str, files: list[tuple[str, str, bytes]]) -> int:
    at = now_iso()
    with write(conn):
        cur = conn.execute(
            "INSERT INTO tickets (subject, description, status, priority, customer_id, assignee_id,"
            " contact_email, created_at, updated_at) VALUES (?, ?, 'open', ?, ?, NULL, ?, ?, ?)",
            (subject, description, priority, customer_id, contact_email, at, at))
        tid = cur.lastrowid
        conn.executemany(
            "INSERT INTO attachments (ticket_id, filename, content_type, size, data, uploaded_at)"
            " VALUES (?, ?, ?, ?, ?, ?)", [(tid, n, ct, len(d), d, at) for n, ct, d in files])
    return tid


CHILD_TABLES = ("ticket_events", "comments", "attachments")


def delete_ticket(conn: sqlite3.Connection, tid: int) -> dict[str, list[tuple]] | None:
    """Delete a ticket and everything under it; return a snapshot for undo."""
    with write(conn):
        ticket = conn.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
        if ticket is None:
            return None
        snapshot: dict[str, list[tuple]] = {"tickets": [tuple(ticket)]}
        for table in CHILD_TABLES:
            snapshot[table] = [tuple(r) for r in conn.execute(
                f"SELECT * FROM {table} WHERE ticket_id = ? ORDER BY id", (tid,))]
            conn.execute(f"DELETE FROM {table} WHERE ticket_id = ?", (tid,))
        conn.execute("DELETE FROM tickets WHERE id = ?", (tid,))
    return snapshot


def restore_ticket(conn: sqlite3.Connection, snapshot: dict[str, list[tuple]]) -> None:
    """Put a deleted ticket back exactly: same ids for the ticket and its rows."""
    with write(conn):
        for table in ("tickets", *CHILD_TABLES):
            for values in snapshot[table]:
                conn.execute(f"INSERT INTO {table} VALUES ({','.join('?' * len(values))})", values)


# ── board ─────────────────────────────────────────────────────────────────

BOARD_CARDS = 20


def board(conn: sqlite3.Connection, q: str) -> list[dict[str, Any]]:
    where, args = ("1=1", []) if not q else (SEARCH_SQL, [like(q), like(q)])
    columns = []
    for status in STATUSES:
        total = conn.execute(f"SELECT count(*) {FROM} WHERE t.status = ? AND {where}",
                             [status, *args]).fetchone()[0]
        cards = conn.execute(f"{ROW_SELECT} WHERE t.status = ? AND {where} "
                             "ORDER BY t.updated_at DESC, t.id DESC LIMIT ?",
                             [status, *args, BOARD_CARDS]).fetchall()
        columns.append({"status": status, "total": total, "cards": cards,
                        "more": max(0, total - len(cards))})
    return columns


# ── dashboard ─────────────────────────────────────────────────────────────

def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def trend(current: int, previous: int) -> int | None:
    if previous == 0:
        return None
    return round((current - previous) * 100 / previous)


def dashboard(conn: sqlite3.Connection, days: int) -> dict[str, Any]:
    now = datetime.now(UTC)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]  # noqa: E731
    week_ago, two_weeks_ago = iso(now - timedelta(days=7)), iso(now - timedelta(days=14))
    created_today = one("SELECT count(*) FROM tickets WHERE created_at >= ?", iso(today))
    created_yesterday = one("SELECT count(*) FROM tickets WHERE created_at >= ? AND created_at < ?",
                            iso(today - timedelta(days=1)), iso(today))
    resolved_week = one("SELECT count(*) FROM tickets WHERE status = 'resolved' AND updated_at >= ?", week_ago)
    resolved_prev = one("SELECT count(*) FROM tickets WHERE status = 'resolved' AND updated_at >= ?"
                        " AND updated_at < ?", two_weeks_ago, week_ago)
    by_status = dict.fromkeys(STATUSES, 0)
    for status, n in conn.execute("SELECT status, count(*) FROM tickets GROUP BY status"):
        by_status[status] = n

    first_day = today - timedelta(days=days - 1)
    per_day = dict(conn.execute(
        "SELECT substr(created_at, 1, 10) d, count(*) FROM tickets WHERE created_at >= ? GROUP BY d",
        (iso(first_day),)).fetchall())
    series = [(first_day + timedelta(days=i)) for i in range(days)]
    series = [(d, per_day.get(d.strftime("%Y-%m-%d"), 0)) for d in series]

    top = conn.execute(f"""
        SELECT c.name, c.company, count(*) n FROM tickets t JOIN customers c ON c.id = t.customer_id
        WHERE {ACTIVE} GROUP BY c.id ORDER BY n DESC, c.name LIMIT 5""").fetchall()
    return {
        "tiles": [
            {"title": "Open tickets", "value": by_status["open"] + by_status["pending"], "icon": "inbox",
             "tone": "open", "note": "Open and pending"},
            {"title": "Urgent open", "value": one(f"SELECT count(*) FROM tickets t WHERE t.priority = 'urgent'"
                                                  f" AND {ACTIVE}"),
             "icon": "exclamation-octagon", "tone": "urgent", "note": "Needs attention first"},
            {"title": "Created today", "value": created_today, "icon": "plus-circle", "tone": "neutral",
             "trend": trend(created_today, created_yesterday), "note": "vs yesterday"},
            {"title": "Resolved this week", "value": resolved_week, "icon": "check2-circle",
             "tone": "resolved", "trend": trend(resolved_week, resolved_prev), "note": "vs previous week"},
        ],
        "by_status": by_status,
        "series": series,
        "top": top,
    }
