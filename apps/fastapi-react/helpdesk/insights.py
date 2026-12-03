"""Read-only aggregates: reference data, sidebar view counts, the board and the dashboard."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from .auth import CurrentUser
from .db import ACTIVE, STATUSES, Db
from .schemas import (Board, BoardColumn, Customer, Dashboard, DayCount, Meta, Tile, TicketRow, TopCustomer,
                      User, ViewCounts)
from .tickets import FROM, ROW_COLUMNS

router = APIRouter(prefix="/api", tags=["insights"])

ACTIVE_SQL = f"status IN {ACTIVE!r}"


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


@router.get("/meta")
def meta(db: Db, user: CurrentUser) -> Meta:
    users = [User(**dict(r)) for r in db.execute("SELECT id, username, display_name, role FROM users ORDER BY id")]
    customers = [Customer(**dict(r)) for r in db.execute("SELECT id, name, email, company FROM customers ORDER BY name")]
    return Meta(users=users, customers=customers)


@router.get("/views")
def view_counts(db: Db, user: CurrentUser) -> ViewCounts:
    r = db.execute(
        f"SELECT count(*), "
        f"sum(assignee_id = ? AND {ACTIVE_SQL}), "
        f"sum(assignee_id IS NULL AND {ACTIVE_SQL}), "
        f"sum(priority = 'urgent' AND {ACTIVE_SQL}) FROM tickets", (user.id,)).fetchone()
    return ViewCounts(all=r[0], mine=r[1] or 0, unassigned=r[2] or 0, urgent=r[3] or 0)


@router.get("/board")
def board(db: Db, user: CurrentUser, q: str = "") -> Board:
    clause, params = "1=1", []
    if q := q.strip():
        clause = "(instr(lower(t.subject), lower(?)) > 0 OR instr(lower(c.name), lower(?)) > 0)"
        params = [q, q]
    columns = []
    for s in STATUSES:
        total = db.execute(f"SELECT count(*) {FROM} WHERE t.status = ? AND {clause}", [s, *params]).fetchone()[0]
        rows = db.execute(f"SELECT {ROW_COLUMNS} {FROM} WHERE t.status = ? AND {clause} "
                          "ORDER BY t.updated_at DESC, t.id DESC LIMIT 20", [s, *params]).fetchall()
        columns.append(BoardColumn(status=s, total=total, tickets=[TicketRow(**dict(r)) for r in rows]))
    return Board(columns=columns)


def trend(current: int, previous: int) -> float | None:
    return None if previous == 0 else round((current - previous) / previous * 100, 1)


@router.get("/dashboard")
def dashboard(db: Db, user: CurrentUser, days: Annotated[int, Query()] = 30) -> Dashboard:
    if days not in (7, 30, 90):
        raise HTTPException(422, "days must be 7, 30 or 90")
    now = datetime.now(UTC)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    one = lambda sql, *p: db.execute(sql, p).fetchone()[0]  # noqa: E731

    created_today = one("SELECT count(*) FROM tickets WHERE created_at >= ?", iso(today))
    created_yesterday = one("SELECT count(*) FROM tickets WHERE created_at >= ? AND created_at < ?",
                            iso(today - timedelta(days=1)), iso(now - timedelta(days=1)))
    week, two_weeks = iso(now - timedelta(days=7)), iso(now - timedelta(days=14))
    resolved_week = one("SELECT count(*) FROM tickets WHERE status = 'resolved' AND updated_at >= ?", week)
    resolved_prev = one("SELECT count(*) FROM tickets WHERE status = 'resolved' AND updated_at >= ? "
                        "AND updated_at < ?", two_weeks, week)

    by_status = dict(db.execute("SELECT status, count(*) FROM tickets GROUP BY status").fetchall())
    start = today - timedelta(days=days - 1)
    per_day_rows = dict(db.execute("SELECT substr(created_at, 1, 10), count(*) FROM tickets WHERE created_at >= ? "
                                   "GROUP BY 1", (iso(start),)).fetchall())
    per_day = [DayCount(date=d, count=per_day_rows.get(d, 0))
               for d in ((start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days))]
    top = db.execute(f"SELECT c.id, c.name, c.company, count(*) AS count FROM tickets t "
                     f"JOIN customers c ON c.id = t.customer_id WHERE t.{ACTIVE_SQL} "
                     f"GROUP BY c.id ORDER BY count DESC, c.name LIMIT 5").fetchall()
    return Dashboard(
        open_tickets=Tile(value=one(f"SELECT count(*) FROM tickets WHERE {ACTIVE_SQL}")),
        urgent_open=Tile(value=one(f"SELECT count(*) FROM tickets WHERE priority = 'urgent' AND {ACTIVE_SQL}")),
        created_today=Tile(value=created_today, trend=trend(created_today, created_yesterday)),
        resolved_week=Tile(value=resolved_week, trend=trend(resolved_week, resolved_prev)),
        by_status={s: by_status.get(s, 0) for s in STATUSES},
        per_day=per_day,
        top_customers=[TopCustomer(**dict(r)) for r in top],
    )
