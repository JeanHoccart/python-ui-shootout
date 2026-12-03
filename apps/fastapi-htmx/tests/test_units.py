from datetime import UTC, datetime

from starlette.datastructures import QueryParams

from app.templating import highlight, reltime
from app.tickets import ListQuery

NOW = datetime(2026, 10, 21, 12, 0, tzinfo=UTC)


def test_relative_times():
    assert reltime("2026-10-21T11:59:30Z", NOW) == "just now"
    assert reltime("2026-10-21T11:15:00Z", NOW) == "45 min ago"
    assert reltime("2026-10-21T02:00:00Z", NOW) == "10 h ago"
    assert reltime("2026-10-20T09:00:00Z", NOW) == "yesterday"
    assert reltime("2026-10-03T09:00:00Z", NOW) == "Oct 3"
    assert reltime("2025-10-03T09:00:00Z", NOW) == "Oct 3, 2025"


def test_highlight_escapes_and_marks():
    assert str(highlight("VPN <down>", "vpn")) == "<mark>VPN</mark> &lt;down&gt;"


def test_list_query_round_trip():
    lq = ListQuery.parse(QueryParams("view=mine&q=vpn&status=pending&status=open&priority=urgent&sort=oldest&bogus=1"))
    assert lq.status == ("open", "pending")  # canonical order
    assert ListQuery.parse(QueryParams(lq.qs())) == lq
    assert ListQuery.parse(QueryParams("view=nope&sort=nope")) == ListQuery()
