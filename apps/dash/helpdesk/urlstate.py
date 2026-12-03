"""The list state lives in the URL: /tickets/<view>?q=&status=&priority=&assignee=&sort=&ticket=

The URL is the single source of truth. Controls write to it; pages and
callbacks read from it, so a shared link or the Back button restores the
same screen.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlencode

from . import db

LIST_KEYS = ("status", "priority", "assignee")


def parse(search: str | None) -> dict[str, str]:
    raw = parse_qs((search or "").lstrip("?"), keep_blank_values=False)
    return {k: v[-1] for k, v in raw.items()}


def build(params: dict) -> str:
    clean = {k: v for k, v in params.items() if v not in (None, "", [])}
    return "?" + urlencode(clean) if clean else ""


def with_params(search: str | None, **changes) -> str:
    params = parse(search)
    for key, value in changes.items():
        if isinstance(value, list):
            value = ",".join(value)
        params[key] = value
    return build(params)


def view_of(pathname: str | None) -> str:
    parts = (pathname or "").strip("/").split("/")
    if len(parts) == 2 and parts[0] == "tickets" and parts[1] in db.VIEWS:
        return parts[1]
    return "all"


def list_state(pathname: str | None, params: dict) -> dict:
    """The list query (view, search, filters, sort) described by a URL."""
    def many(key: str) -> list[str]:
        return [v for v in (params.get(key) or "").split(",") if v]

    sort = params.get("sort")
    return {
        "view": view_of(pathname),
        "q": (params.get("q") or "").strip(),
        "status": [s for s in db.STATUSES if s in many("status")],
        "priority": [p for p in db.PRIORITIES[::-1] if p in many("priority")],
        "assignee": many("assignee"),
        "sort": sort if sort in db.SORTS else "newest",
    }


def page_key(pathname: str) -> str:
    """What a page layout depends on: the path only.

    The query string (search, filters, sort, open ticket) is applied by
    callbacks, so changing it never rebuilds the page: the grid keeps its
    scroll position and open dropdowns stay open.
    """
    return pathname.rstrip("/")


def ticket_id(search: str | None) -> int | None:
    value = parse(search).get("ticket", "")
    return int(value) if value.isdigit() else None
