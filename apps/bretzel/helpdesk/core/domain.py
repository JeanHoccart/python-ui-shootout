"""The helpdesk's vocabulary: statuses, priorities, views, colours, dates.

Pure Python, no framework import: every feature reads its labels and
colours from here, so Open is blue and Urgent is red on every screen.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

STATUSES = ("open", "pending", "resolved", "closed")
PRIORITIES = ("low", "normal", "high", "urgent")

#: Bretzel palette shades (``color=`` on badges, avatars, icons).
STATUS_COLOR = {"open": "blue", "pending": "amber", "resolved": "green", "closed": "gray"}
STATUS_ICON = {"open": "circle-dot", "pending": "circle-pause", "resolved": "circle-check",
               "closed": "circle-x"}
PRIORITY_COLOR = {"urgent": "red", "high": "orange", "normal": "gray", "low": "gray"}
PRIORITY_ICON = {"urgent": "chevrons-up", "high": "chevron-up", "normal": "equal",
                 "low": "chevron-down"}
#: The panel's selects are drawn as pills tinted like the badges: the
#: ``bz-c-<colour>`` class sets the same soft background / readable text
#: variables a ``ui.badge(variant="soft")`` uses (whole class strings:
#: Tailwind only ships classes it can read in the source).
_SOFT = "bg-(--bz-bg)! text-(--bz-text)! border-transparent!"
STATUS_PILL = {
    "open": f"bz-c-blue {_SOFT}",
    "pending": f"bz-c-amber {_SOFT}",
    "resolved": f"bz-c-green {_SOFT}",
    "closed": f"bz-c-gray {_SOFT}",
}
PRIORITY_PILL = {
    "urgent": f"bz-c-red {_SOFT}",
    "high": f"bz-c-orange {_SOFT}",
    "normal": f"bz-c-gray {_SOFT}",
    "low": f"bz-c-gray {_SOFT}",
}
PILL = "rounded-full! font-medium"
PRIORITY_RANK = {"urgent": 0, "high": 1, "normal": 2, "low": 3}

#: The sidebar's views: key, label, icon.
VIEWS = (
    ("all", "All tickets", "inbox"),
    ("mine", "My tickets", "user-round"),
    ("unassigned", "Unassigned", "user-round-x"),
    ("urgent", "Urgent", "flame"),
)
VIEW_LABEL = {key: label for key, label, _ in VIEWS}


def view_path(view: str) -> str:
    """Each view is its own route, so the sidebar highlights it by path."""
    return "/tickets" if view == "all" else f"/tickets/{view}"

SORTS = (("newest", "Newest"), ("oldest", "Oldest"), ("priority", "Priority"))

#: One colour per agent, for avatars.
USER_COLOR = {1: "violet", 2: "teal", 3: "pink", 4: "indigo"}

SUBJECT_MIN, SUBJECT_MAX = 3, 120
REPLY_MAX = 2000
MAX_UPLOAD = 5 * 1024 * 1024
PAGE_SIZE = 50
BOARD_LIMIT = 20

SUBJECT_ERROR = "Subject must be between 3 and 120 characters"
EMAIL_ERROR = "Enter a valid email address"
FILE_ERROR = "File is too large (max 5 MB)"

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def label(value: str) -> str:
    return value.capitalize()


def subject_error(subject: str) -> str:
    return "" if SUBJECT_MIN <= len(subject.strip()) <= SUBJECT_MAX else SUBJECT_ERROR


def email_error(email: str) -> str:
    return "" if _EMAIL.match(email.strip()) else EMAIL_ERROR


def initials(name: str) -> str:
    return "".join(part[0] for part in name.split()[:2]).upper()


def now() -> datetime:
    return datetime.now(UTC)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def relative(ts: str, *, at: datetime | None = None) -> str:
    """SPEC section 2: just now, 5 min ago, 3 h ago, yesterday, Oct 3."""
    at = at or now()
    then = parse(ts)
    seconds = (at - then).total_seconds()
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)} h ago"
    if then.date() == (at - timedelta(days=1)).date():
        return "yesterday"
    if then.year == at.year:
        return f"{then:%b} {then.day}"
    return f"{then:%b} {then.day}, {then.year}"


def exact(ts: str) -> str:
    """The hover text: the exact UTC timestamp."""
    return parse(ts).strftime("%Y-%m-%d %H:%M UTC")


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}" + ("" if n == 1 else "s")
