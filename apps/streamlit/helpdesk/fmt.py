"""Display helpers shared by every page: labels, colours, relative times, avatars."""

from __future__ import annotations

import base64
import hashlib
from datetime import UTC, datetime, timedelta
from functools import lru_cache

STATUS_COLOR = {"open": "blue", "pending": "orange", "resolved": "green", "closed": "gray"}
PRIORITY_COLOR = {"urgent": "red", "high": "orange", "normal": "gray", "low": "gray"}
STATUS_ICON = {"open": ":material/radio_button_unchecked:", "pending": ":material/schedule:",
               "resolved": ":material/check_circle:", "closed": ":material/lock:"}
PRIORITY_ICON = {"urgent": ":material/priority_high:", "high": ":material/keyboard_double_arrow_up:",
                 "normal": ":material/drag_handle:", "low": ":material/keyboard_double_arrow_down:"}
FIELD_LABEL = {"assignee_id": "assignee", "contact_email": "contact email"}

# Hex values used where Streamlit's named colours are not available (charts, avatars).
HEX = {"blue": "#2563eb", "orange": "#d97706", "green": "#16a34a", "gray": "#64748b", "red": "#dc2626"}
AVATAR_COLORS = ["#2563eb", "#7c3aed", "#db2777", "#0891b2", "#16a34a", "#ea580c", "#4f46e5", "#0d9488"]


def parse(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def relative(ts: str, now: datetime | None = None) -> str:
    """SPEC 2: just now / {n} min ago / {n} h ago / yesterday / Oct 3 / Oct 3, 2025."""
    now = now or datetime.now(UTC)
    when = parse(ts)
    delta = now - when
    if delta < timedelta(minutes=1):
        return "just now"
    if delta < timedelta(hours=1):
        return f"{int(delta.total_seconds() // 60)} min ago"
    if delta < timedelta(hours=24):
        return f"{int(delta.total_seconds() // 3600)} h ago"
    if when.date() == (now - timedelta(days=1)).date():
        return "yesterday"
    label = f"{when:%b} {when.day}"
    return label if when.year == now.year else f"{label}, {when.year}"


def exact(ts: str) -> str:
    return parse(ts).strftime("%Y-%m-%d %H:%M UTC")


def initials(name: str | None) -> str:
    if not name:
        return "?"
    parts = name.split()
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


def avatar_color(name: str) -> str:
    return AVATAR_COLORS[int(hashlib.md5(name.encode()).hexdigest(), 16) % len(AVATAR_COLORS)]


def person(name: str | None) -> dict:
    """Assignee fields the custom table and board render (initials avatar)."""
    return {"assignee": name or "", "initials": initials(name) if name else "",
            "color": avatar_color(name) if name else ""}


@lru_cache(maxsize=256)
def avatar(name: str | None, size: int = 32) -> str:
    """A small round SVG avatar with initials, as a data URI (no network)."""
    if not name:
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 32 32">'
               '<circle cx="16" cy="16" r="12" fill="none" stroke="#94a3b8" stroke-width="1.5" '
               'stroke-dasharray="3 3"/></svg>')
    else:
        color = avatar_color(name)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 32 32">'
               f'<circle cx="16" cy="16" r="13" fill="{color}"/>'
               f'<text x="16" y="20" text-anchor="middle" font-family="sans-serif" font-size="10.5" '
               f'font-weight="600" fill="#fff">{initials(name)}</text></svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def badge(kind: str, value: str) -> str:
    """Markdown badge for a status or priority, e.g. :blue-badge[Open]."""
    color = (STATUS_COLOR if kind == "status" else PRIORITY_COLOR)[value]
    icon = (STATUS_ICON if kind == "status" else PRIORITY_ICON)[value]
    return f":{color}-badge[{icon} {value.capitalize()}]"
