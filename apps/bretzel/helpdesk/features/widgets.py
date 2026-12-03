"""Small pieces shared by the list, the board and the panel."""

from __future__ import annotations

import re
from html import escape

from bretzel import ui

from helpdesk.core.domain import (
    PRIORITY_COLOR,
    PRIORITY_ICON,
    STATUS_COLOR,
    STATUS_ICON,
    USER_COLOR,
    exact,
    label,
    relative,
)


def status_pill(status: str, size: str = "sm"):
    return ui.badge(label(status), color=STATUS_COLOR[status], variant="soft", size=size,
                    icon_left=STATUS_ICON[status])


def priority_pill(priority: str, size: str = "sm"):
    return ui.badge(label(priority), color=PRIORITY_COLOR[priority], variant="soft", size=size,
                    icon_left=PRIORITY_ICON[priority])


def avatar(name: str | None, user_id: int | None, size: str = "xs"):
    if not name:
        return ui.icon("circle-dashed", size="md" if size == "xs" else "lg", color="muted",
                       attrs={"aria-hidden": "true"})
    return ui.avatar(name=name, size=size, color=USER_COLOR.get(user_id or 0, "gray"))


def assignee(name: str | None, user_id: int | None):
    with ui.hstack(gap="sm", align="center", wrap=False, classes="min-w-0") as root:
        avatar(name, user_id)
        ui.text(name or "Unassigned", size="sm", color=None if name else "muted",
                truncate=True)
    return root


def when(ts: str, size: str = "sm"):
    """Relative time, the exact UTC timestamp on hover."""
    return ui.text(relative(ts), size=size, color="muted", attrs={"title": exact(ts)},
            classes="whitespace-nowrap")


def highlighted(text: str, q: str, *, nowrap: bool = False):
    """``text`` with every match of ``q`` wrapped in ``<mark>``.

    ``ui.text`` is a leaf, so the marked-up run is built as escaped HTML
    and handed to ``ui.html`` — every piece of user text goes through
    ``html.escape`` first.
    """
    q = q.strip()
    parts, pos = [], 0
    if q:
        for m in re.finditer(re.escape(q), text, re.IGNORECASE):
            parts.append(escape(text[pos:m.start()]))
            parts.append(f'<mark class="rounded-sm bg-ui-yellow/45 text-inherit">'
                         f"{escape(m.group(0))}</mark>")
            pos = m.end()
    parts.append(escape(text[pos:]))
    style = ' class="whitespace-nowrap"' if nowrap else ""
    return ui.html(f"<span{style}>{''.join(parts)}</span>", classes="contents")
