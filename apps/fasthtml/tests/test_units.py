"""Unit tests for the pure helpers (run: uv run pytest tests)."""

from datetime import UTC, datetime

from starlette.datastructures import QueryParams

from helpdesk.db import ListState
from helpdesk.ui import relative

NOW = datetime(2026, 10, 21, 12, 0, tzinfo=UTC)


def test_relative_times():
    assert relative("2026-10-21T11:59:30Z", NOW) == "just now"
    assert relative("2026-10-21T11:55:00Z", NOW) == "5 min ago"
    assert relative("2026-10-21T09:00:00Z", NOW) == "3 h ago"
    assert relative("2026-10-20T08:00:00Z", NOW) == "yesterday"
    assert relative("2026-10-03T08:00:00Z", NOW) == "Oct 3"
    assert relative("2025-10-03T08:00:00Z", NOW) == "Oct 3, 2025"


def test_state_round_trips_through_the_url():
    url = "view=mine&q=vpn&status=open&status=pending&priority=urgent&assignee=none&assignee=3&sort=priority&ticket=12"
    state = ListState.parse(QueryParams(url))
    assert state.status == ["open", "pending"] and state.assignee == ["none", "3"] and state.ticket == 12
    assert ListState.parse(QueryParams(state.url().partition("?")[2])) == state


def test_defaults_are_left_out_and_junk_ignored():
    state = ListState.parse(QueryParams("view=nope&sort=bad&status=weird&ticket=x"))
    assert state == ListState()
    assert state.url() == "/tickets"
