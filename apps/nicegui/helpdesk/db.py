"""SQLite access: one shared connection for the whole process.

Every query here takes a few milliseconds on the 10,000-ticket dataset, so the
calls are made directly from the event loop. The only long-running read (the CSV
export) uses its own connection and yields between chunks.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode

DB_PATH = os.environ.get('HELPDESK_DB', str(Path(__file__).resolve().parent.parent / '.data' / 'helpdesk.db'))

STATUSES = ['open', 'pending', 'resolved', 'closed']
PRIORITIES = ['urgent', 'high', 'normal', 'low']
ACTIVE = "t.status IN ('open', 'pending')"
SORTS = {'newest': 'Newest', 'oldest': 'Oldest', 'priority': 'Priority'}
VIEWS = {'all': 'All tickets', 'mine': 'My tickets', 'unassigned': 'Unassigned', 'urgent': 'Urgent'}

ORDER_BY = {
    'newest': 't.created_at DESC, t.id DESC',
    'oldest': 't.created_at ASC, t.id ASC',
    'priority': "CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END, "
                't.created_at DESC, t.id DESC',
}

FROM = 'FROM tickets t JOIN customers c ON c.id = t.customer_id LEFT JOIN users u ON u.id = t.assignee_id'
COLUMNS = ('t.id, t.subject, t.status, t.priority, t.assignee_id, t.created_at, t.updated_at, '
           'c.name AS customer, c.company, u.display_name AS assignee')


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA busy_timeout = 10000')
    return conn


conn = connect()


def now_iso() -> str:
    return datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


class Transaction:
    def __enter__(self) -> sqlite3.Connection:
        conn.execute('BEGIN IMMEDIATE')
        return conn

    def __exit__(self, exc_type, *_) -> None:
        conn.execute('ROLLBACK' if exc_type else 'COMMIT')


def data_version() -> int:
    """Changes whenever *another* connection (another process) commits."""
    return conn.execute('PRAGMA data_version').fetchone()[0]


# ── users and customers (static reference data) ──────────────────────────

@dataclass(frozen=True)
class User:
    id: int
    username: str
    name: str
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == 'admin'


def users() -> list[User]:
    return [User(r['id'], r['username'], r['display_name'], r['role'])
            for r in conn.execute('SELECT * FROM users ORDER BY id')]


def user(user_id: int | None) -> User | None:
    return next((u for u in users() if u.id == user_id), None)


def check_password(username: str, password: str) -> User | None:
    row = conn.execute('SELECT * FROM users WHERE username = ?', (username.strip(),)).fetchone()
    if row and hashlib.sha256(password.encode()).hexdigest() == row['password_sha256']:
        return User(row['id'], row['username'], row['display_name'], row['role'])
    return None


def customers() -> list[sqlite3.Row]:
    return conn.execute('SELECT * FROM customers ORDER BY name').fetchall()


# ── list filters ──────────────────────────────────────────────────────────

@dataclass
class Filters:
    view: str = 'all'
    q: str = ''
    statuses: list[str] = field(default_factory=list)
    priorities: list[str] = field(default_factory=list)
    assignees: list[str] = field(default_factory=list)  # 'unassigned' or usernames
    sort: str = 'newest'

    @classmethod
    def from_query(cls, query: str) -> Filters:
        params = parse_qs(query)

        def one(name: str, allowed, default: str) -> str:
            value = params.get(name, [default])[0]
            return value if value in allowed else default

        def many(name: str, allowed) -> list[str]:
            values = [v for raw in params.get(name, []) for v in raw.split(',')]
            return [v for v in allowed if v in values]

        return cls(
            view=one('view', VIEWS, 'all'),
            q=params.get('q', [''])[0],
            statuses=many('status', STATUSES),
            priorities=many('priority', PRIORITIES),
            assignees=many('assignee', ['unassigned'] + [u.username for u in users()]),
            sort=one('sort', SORTS, 'newest'),
        )

    def to_query(self) -> str:
        params = {
            'view': self.view if self.view != 'all' else None,
            'q': self.q or None,
            'status': ','.join(self.statuses) or None,
            'priority': ','.join(self.priorities) or None,
            'assignee': ','.join(self.assignees) or None,
            'sort': self.sort if self.sort != 'newest' else None,
        }
        query = urlencode({k: v for k, v in params.items() if v})
        return f'?{query}' if query else ''

    @property
    def narrowed(self) -> bool:
        return bool(self.q or self.statuses or self.priorities or self.assignees)


def _where(f: Filters, me: int, *, with_status: bool = True) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if f.view == 'mine':
        clauses.append(f't.assignee_id = ? AND {ACTIVE}')
        params.append(me)
    elif f.view == 'unassigned':
        clauses.append(f't.assignee_id IS NULL AND {ACTIVE}')
    elif f.view == 'urgent':
        clauses.append(f"t.priority = 'urgent' AND {ACTIVE}")
    if f.q.strip():
        clauses.append('(instr(lower(t.subject), ?) > 0 OR instr(lower(c.name), ?) > 0)')
        params += [f.q.strip().lower()] * 2
    if with_status and f.statuses:
        clauses.append(f't.status IN ({",".join("?" * len(f.statuses))})')
        params += f.statuses
    if f.priorities:
        clauses.append(f't.priority IN ({",".join("?" * len(f.priorities))})')
        params += f.priorities
    if f.assignees:
        ids = [u.id for u in users() if u.username in f.assignees]
        parts = ['t.assignee_id IS NULL'] if 'unassigned' in f.assignees else []
        if ids:
            parts.append(f't.assignee_id IN ({",".join("?" * len(ids))})')
            params += ids
        clauses.append('(' + ' OR '.join(parts) + ')')
    return ' AND '.join(clauses) or '1=1', params


def list_tickets(f: Filters, me: int, limit: int, offset: int = 0) -> list[sqlite3.Row]:
    where, params = _where(f, me)
    sql = f'SELECT {COLUMNS} {FROM} WHERE {where} ORDER BY {ORDER_BY[f.sort]} LIMIT ? OFFSET ?'
    return conn.execute(sql, [*params, limit, offset]).fetchall()


def count_tickets(f: Filters, me: int) -> int:
    where, params = _where(f, me)
    return conn.execute(f'SELECT count(*) {FROM} WHERE {where}', params).fetchone()[0]


def status_counts(f: Filters, me: int) -> dict[str, int]:
    where, params = _where(f, me, with_status=False)
    rows = conn.execute(f'SELECT t.status, count(*) {FROM} WHERE {where} GROUP BY t.status', params)
    return {s: 0 for s in STATUSES} | {r[0]: r[1] for r in rows}


def view_counts(me: int) -> dict[str, int]:
    row = conn.execute(f'''
        SELECT count(*),
               coalesce(sum(t.assignee_id = ? AND {ACTIVE}), 0),
               coalesce(sum(t.assignee_id IS NULL AND {ACTIVE}), 0),
               coalesce(sum(t.priority = 'urgent' AND {ACTIVE}), 0)
        FROM tickets t''', (me,)).fetchone()
    return dict(zip(VIEWS, row))


def export_rows(f: Filters, me: int):
    """Yield the export rows from a dedicated connection (the cursor stays open across awaits)."""
    where, params = _where(f, me)
    own = connect()
    try:
        cursor = own.execute(
            f'SELECT t.id, t.subject, c.name, t.status, t.priority, coalesce(u.username, \'\'), '
            f't.created_at, t.updated_at {FROM} WHERE {where} ORDER BY {ORDER_BY[f.sort]}', params)
        while chunk := cursor.fetchmany(500):
            yield [tuple(r) for r in chunk]
    finally:
        own.close()


# ── one ticket ────────────────────────────────────────────────────────────

def ticket(tid: int) -> dict | None:
    row = conn.execute(
        'SELECT t.*, c.name AS customer, c.company, c.email AS customer_email, u.display_name AS assignee '
        'FROM tickets t JOIN customers c ON c.id = t.customer_id LEFT JOIN users u ON u.id = t.assignee_id '
        'WHERE t.id = ?', (tid,)).fetchone()
    return dict(row) if row else None


def attachments(tid: int) -> list[sqlite3.Row]:
    return conn.execute('SELECT id, filename, content_type, size FROM attachments WHERE ticket_id = ? '
                        'ORDER BY id', (tid,)).fetchall()


def attachment(aid: int) -> sqlite3.Row | None:
    return conn.execute('SELECT filename, content_type, data FROM attachments WHERE id = ?', (aid,)).fetchone()


def timeline(tid: int) -> list[dict]:
    """Description, comments and field changes, oldest first."""
    t = ticket(tid)
    if t is None:
        return []
    names = {u.id: u.name for u in users()}
    items: list[dict] = [{'kind': 'description', 'at': t['created_at'], 'author': t['customer'],
                          'body': t['description'], 'order': (t['created_at'], 0, 0)}]
    for r in conn.execute('SELECT * FROM comments WHERE ticket_id = ?', (tid,)):
        items.append({'kind': 'comment', 'at': r['created_at'], 'author': names.get(r['user_id'], '?'),
                      'user_id': r['user_id'], 'body': r['body'], 'order': (r['created_at'], 2, r['id'])})
    for r in conn.execute('SELECT * FROM ticket_events WHERE ticket_id = ?', (tid,)):
        items.append({'kind': 'event', 'at': r['at'], 'author': names.get(r['user_id'], '?'),
                      'field': r['field'], 'old': r['old_value'], 'new': r['new_value'],
                      'order': (r['at'], 1, r['id'])})
    return sorted(items, key=lambda item: item['order'])


# ── writes ────────────────────────────────────────────────────────────────

EDITABLE = {'subject', 'status', 'priority', 'assignee_id', 'contact_email'}


def _raw(value: Any) -> str:
    return '' if value is None else str(value)


def update_ticket(tid: int, me: int, **changes: Any) -> list[str]:
    """Apply changed fields, bump updated_at and log one event per changed field."""
    assert set(changes) <= EDITABLE, changes
    with Transaction() as db:
        row = db.execute('SELECT * FROM tickets WHERE id = ?', (tid,)).fetchone()
        if row is None:
            return []
        diff = {k: v for k, v in changes.items() if row[k] != v}
        if not diff:
            return []
        now = now_iso()
        db.execute(f'UPDATE tickets SET {", ".join(f"{k} = ?" for k in diff)}, updated_at = ? WHERE id = ?',
                   [*diff.values(), now, tid])
        db.executemany('INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value) '
                       'VALUES (?, ?, ?, ?, ?, ?)',
                       [(tid, now, me, k, _raw(row[k]), _raw(v)) for k, v in diff.items()])
    return list(diff)


def bulk_set_status(ids: list[int], status: str, me: int) -> list[int]:
    changed = []
    now = now_iso()
    with Transaction() as db:
        for tid in ids:
            row = db.execute('SELECT status FROM tickets WHERE id = ?', (tid,)).fetchone()
            if row is None or row['status'] == status:
                continue
            db.execute('UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?', (status, now, tid))
            db.execute('INSERT INTO ticket_events (ticket_id, at, user_id, field, old_value, new_value) '
                       "VALUES (?, ?, ?, 'status', ?, ?)", (tid, now, me, row['status'], status))
            changed.append(tid)
    return changed


def add_comment(tid: int, me: int, body: str) -> bool:
    now = now_iso()
    with Transaction() as db:
        if db.execute('SELECT 1 FROM tickets WHERE id = ?', (tid,)).fetchone() is None:
            return False
        db.execute('INSERT INTO comments (ticket_id, user_id, body, created_at) VALUES (?, ?, ?, ?)',
                   (tid, me, body, now))
        db.execute('UPDATE tickets SET updated_at = ? WHERE id = ?', (now, tid))
    return True


# Deleted tickets wait here for a possible Undo (the database must not contain them meanwhile).
_trash: dict[int, tuple[float, dict]] = {}
UNDO_SECONDS = 10 * 60


def create_ticket(*, subject: str, description: str, customer_id: int, contact_email: str, priority: str,
                  files: list[tuple[str, str, bytes]]) -> int:
    now = now_iso()
    with Transaction() as db:
        # never reuse the id of a deleted ticket that may still be restored
        top = db.execute('SELECT coalesce(max(id), 0) FROM tickets').fetchone()[0]
        tid = max([top, *_trash]) + 1
        db.execute('INSERT INTO tickets (id, subject, description, status, priority, customer_id, assignee_id, '
                   "contact_email, created_at, updated_at) VALUES (?, ?, ?, 'open', ?, ?, NULL, ?, ?, ?)",
                   (tid, subject, description, priority, customer_id, contact_email, now, now))
        db.executemany('INSERT INTO attachments (ticket_id, filename, content_type, size, data, uploaded_at) '
                       'VALUES (?, ?, ?, ?, ?, ?)',
                       [(tid, name, ctype, len(data), data, now) for name, ctype, data in files])
    return tid


def delete_ticket(tid: int, actor: User) -> bool:
    if not actor.is_admin:
        raise PermissionError('only admins can delete tickets')
    with Transaction() as db:
        row = db.execute('SELECT * FROM tickets WHERE id = ?', (tid,)).fetchone()
        if row is None:
            return False
        snapshot = {'tickets': [tuple(row)]}
        for table in ('ticket_events', 'comments', 'attachments'):
            snapshot[table] = [tuple(r) for r in db.execute(f'SELECT * FROM {table} WHERE ticket_id = ?', (tid,))]
            db.execute(f'DELETE FROM {table} WHERE ticket_id = ?', (tid,))
        db.execute('DELETE FROM tickets WHERE id = ?', (tid,))
    expired = [k for k, (at, _) in _trash.items() if at < time.monotonic() - UNDO_SECONDS]
    for k in expired:
        del _trash[k]
    _trash[tid] = (time.monotonic(), snapshot)
    return True


def restore_ticket(tid: int, actor: User) -> bool:
    if not actor.is_admin or tid not in _trash:
        return False
    _, snapshot = _trash.pop(tid)
    with Transaction() as db:
        for table in ('tickets', 'ticket_events', 'comments', 'attachments'):
            for values in snapshot[table]:
                db.execute(f'INSERT INTO {table} VALUES ({",".join("?" * len(values))})', values)
    return True


# ── dashboard ─────────────────────────────────────────────────────────────

def dashboard_numbers() -> dict[str, int]:
    now = datetime.now(UTC)
    today = now.strftime('%Y-%m-%dT00:00:00Z')
    yesterday = (now - timedelta(days=1)).strftime('%Y-%m-%dT00:00:00Z')
    week = (now - timedelta(days=7)).strftime('%Y-%m-%dT%H:%M:%SZ')
    two_weeks = (now - timedelta(days=14)).strftime('%Y-%m-%dT%H:%M:%SZ')
    row = conn.execute(f'''
        SELECT coalesce(sum({ACTIVE}), 0),
               coalesce(sum(t.priority = 'urgent' AND {ACTIVE}), 0),
               coalesce(sum(t.created_at >= :today), 0),
               coalesce(sum(t.created_at >= :yesterday AND t.created_at < :today), 0),
               coalesce(sum(t.status = 'resolved' AND t.updated_at >= :week), 0),
               coalesce(sum(t.status = 'resolved' AND t.updated_at >= :two_weeks AND t.updated_at < :week), 0)
        FROM tickets t''', {'today': today, 'yesterday': yesterday, 'week': week, 'two_weeks': two_weeks}).fetchone()
    keys = ['open', 'urgent', 'created_today', 'created_yesterday', 'resolved_week', 'resolved_prev_week']
    return dict(zip(keys, row))


def by_status() -> dict[str, int]:
    rows = conn.execute('SELECT status, count(*) FROM tickets GROUP BY status')
    return {s: 0 for s in STATUSES} | {r[0]: r[1] for r in rows}


def created_per_day(days: int) -> list[tuple[str, int]]:
    today = datetime.now(UTC).date()
    start = today - timedelta(days=days - 1)
    rows = conn.execute('SELECT substr(created_at, 1, 10) d, count(*) FROM tickets WHERE created_at >= ? '
                        'GROUP BY d', (f'{start.isoformat()}T00:00:00Z',))
    counts = {r[0]: r[1] for r in rows}
    return [((start + timedelta(days=i)).isoformat(), counts.get((start + timedelta(days=i)).isoformat(), 0))
            for i in range(days)]


def top_customers(limit: int = 5) -> list[sqlite3.Row]:
    return conn.execute(f'SELECT c.name, c.company, count(*) n FROM tickets t JOIN customers c '
                        f'ON c.id = t.customer_id WHERE {ACTIVE} GROUP BY c.id ORDER BY n DESC, c.name '
                        'LIMIT ?', (limit,)).fetchall()
