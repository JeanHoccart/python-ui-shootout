"""Unit tests for the pure helpers (display rules and URL state). Run: uv run pytest tests"""

from datetime import UTC, datetime

from helpdesk import fmt, urlstate

NOW = datetime(2026, 10, 21, 12, 0, 0, tzinfo=UTC)


def test_relative_times_follow_the_spec():
    assert fmt.relative("2026-10-21T11:59:30Z", NOW) == "just now"
    assert fmt.relative("2026-10-21T11:15:00Z", NOW) == "45 min ago"
    assert fmt.relative("2026-10-21T01:00:00Z", NOW) == "11 h ago"
    assert fmt.relative("2026-10-20T08:00:00Z", NOW) == "yesterday"
    assert fmt.relative("2026-10-03T08:00:00Z", NOW) == "Oct 3"
    assert fmt.relative("2025-10-03T08:00:00Z", NOW) == "Oct 3, 2025"


def test_under_24_hours_wins_over_yesterday():
    assert fmt.relative("2026-10-20T23:00:00Z", NOW) == "13 h ago"


def test_highlight_splits_matches_case_insensitively():
    assert fmt.highlight("Printer out of toner", "PRINT") == [["Print", True], ["er out of toner", False]]
    assert fmt.highlight("abc", "") == [["abc", False]]


def test_plural():
    assert fmt.plural(1, "ticket") == "1 ticket"
    assert fmt.plural(2277, "ticket") == "2,277 tickets"


def test_list_state_from_url():
    state = urlstate.list_state("/tickets/mine", urlstate.parse("?q=vpn&status=pending,open&priority=high&sort=bogus"))
    assert state == {"view": "mine", "q": "vpn", "status": ["open", "pending"], "priority": ["high"],
                     "assignee": [], "sort": "newest"}


def test_with_params_keeps_other_keys_and_drops_empty_ones():
    assert urlstate.with_params("?q=vpn&ticket=12", ticket=None) == "?q=vpn"
    assert urlstate.with_params("?q=vpn", status=["open", "closed"]) == "?q=vpn&status=open%2Cclosed"
    assert urlstate.ticket_id("?ticket=42&q=x") == 42
    assert urlstate.ticket_id("?ticket=abc") is None
