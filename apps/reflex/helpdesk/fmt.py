"""Display rules shared by every screen (SPEC section 2)."""

from __future__ import annotations

from datetime import UTC, datetime

STATUS_COLOR = {"open": "blue", "pending": "amber", "resolved": "green", "closed": "gray"}
PRIORITY_COLOR = {"urgent": "red", "high": "orange", "normal": "gray", "low": "gray"}
AVATAR_COLORS = ["indigo", "cyan", "crimson", "jade", "violet", "amber", "teal", "pink"]


def parse(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def relative(ts: str, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    dt = parse(ts)
    seconds = (now - dt).total_seconds()
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)} h ago"
    if (now.date() - dt.date()).days == 1:
        return "yesterday"
    if dt.year == now.year:
        return f"{dt:%b} {dt.day}"
    return f"{dt:%b} {dt.day}, {dt.year}"


def exact(ts: str) -> str:
    """The hover text: the exact UTC timestamp."""
    return parse(ts).strftime("%Y-%m-%d %H:%M UTC")


def initials(name: str) -> str:
    parts = name.split()
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper() if parts else "?"


def avatar_color(key: int | str) -> str:
    """A stable colour per person (user id or customer name)."""
    n = key if isinstance(key, int) else sum(map(ord, key))
    return AVATAR_COLORS[n % len(AVATAR_COLORS)]


def highlight(text: str, needle: str) -> list[tuple[str, bool]]:
    """Split `text` into (chunk, is_match) parts for case-insensitive `needle`."""
    needle = needle.strip().lower()
    if not needle:
        return [(text, False)]
    parts: list[tuple[str, bool]] = []
    low, i = text.lower(), 0
    while (j := low.find(needle, i)) >= 0:
        if j > i:
            parts.append((text[i:j], False))
        parts.append((text[j:j + len(needle)], True))
        i = j + len(needle)
    if i < len(text):
        parts.append((text[i:], False))
    return parts or [(text, False)]


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}" + ("" if n == 1 else "s")
