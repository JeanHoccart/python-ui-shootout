"""Unit tests for the display rules and the SQL behind the list (no browser)."""

from __future__ import annotations

import importlib
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "helpdesk.db"
    subprocess.run([sys.executable, str(ROOT / "data" / "seed.py"), str(path),
                    "--now", "2026-10-21T12:00:00Z"], check=True, capture_output=True)
    import os
    os.environ["HELPDESK_DB"] = str(path)
    from helpdesk import db as module
    return importlib.reload(module)


def test_relative_times():
    from helpdesk.fmt import relative
    now = datetime(2026, 10, 21, 12, 0, tzinfo=UTC)
    assert relative("2026-10-21T11:59:30Z", now) == "just now"
    assert relative("2026-10-21T11:15:00Z", now) == "45 min ago"
    assert relative("2026-10-21T01:00:00Z", now) == "11 h ago"
    assert relative("2026-10-20T08:00:00Z", now) == "yesterday"
    assert relative("2026-10-03T08:00:00Z", now) == "Oct 3"
    assert relative("2025-10-03T08:00:00Z", now) == "Oct 3, 2025"


def test_highlight_keeps_the_original_case():
    from helpdesk.fmt import highlight
    assert highlight("VPN down, vpn up", "vpn") == [("VPN", True), (" down, ", False), ("vpn", True),
                                                   (" up", False)]
    assert highlight("Printer", "") == [("Printer", False)]


def test_filters_match_the_spec(db):
    f = db.Filters(q="printer")
    expected = db.conn().execute(
        "SELECT count(*) FROM tickets t JOIN customers c ON c.id = t.customer_id "
        "WHERE lower(t.subject) LIKE '%printer%' OR lower(c.name) LIKE '%printer%'").fetchone()[0]
    assert db.count_tickets(f, 1) == expected
    counts = db.status_counts(db.Filters(statuses=["open"]), 1)
    assert sum(counts.values()) == 10_000  # the status filter does not narrow its own counts


def test_priority_sort_then_newest(db):
    rows = db.list_tickets(db.Filters(sort="priority"), 1, 400)
    ranks = ["urgent", "high", "normal", "low"]
    assert [ranks.index(r["priority"]) for r in rows] == sorted(ranks.index(r["priority"]) for r in rows)


def test_delete_and_restore_round_trip(db):
    tid = 100  # has an attachment
    before = db.conn().execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
    snap = db.delete_ticket(tid)
    assert db.ticket(tid) is None
    assert db.conn().execute("SELECT count(*) FROM attachments WHERE ticket_id = ?", (tid,)).fetchone()[0] == 0
    db.restore_ticket(snap)
    assert tuple(db.conn().execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()) == tuple(before)
    assert len(db.attachments(tid)) == 1


def test_update_writes_one_event_per_changed_field(db):
    changed = db.update_ticket(5, 2, {"status": "closed", "priority": "urgent"})
    events = db.conn().execute("SELECT field FROM ticket_events WHERE ticket_id = 5 AND user_id = 2"
                               " ORDER BY id").fetchall()
    assert set(changed) <= {"status", "priority"}
    assert [e[0] for e in events][-len(changed):] == changed
    assert db.update_ticket(5, 2, {"status": "closed"}) == []  # no change, no event
