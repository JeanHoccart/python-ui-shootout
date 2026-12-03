"""Display rules shared by every screen (SPEC section 2)."""

from __future__ import annotations

from datetime import UTC, datetime

STATUS_COLORS = {"open": "blue", "pending": "yellow", "resolved": "green", "closed": "gray"}
PRIORITY_COLORS = {"urgent": "red", "high": "orange", "normal": "gray", "low": "gray"}
PRIORITY_VARIANTS = {"urgent": "filled", "high": "light", "normal": "light", "low": "outline"}
AVATAR_COLORS = ["indigo", "teal", "grape", "cyan", "pink", "lime", "violet", "orange"]


def parse(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def relative(ts: str, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    then = parse(ts)
    seconds = (now - then).total_seconds()
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)} h ago"
    if (now.date() - then.date()).days == 1:
        return "yesterday"
    label = f"{then:%b} {then.day}"
    return label if then.year == now.year else f"{label}, {then.year}"


def exact(ts: str) -> str:
    return parse(ts).strftime("%Y-%m-%d %H:%M:%S UTC")


def initials(name: str | None) -> str:
    return "".join(part[0] for part in (name or "").split()[:2]).upper()


def avatar_color(name: str | None) -> str:
    return AVATAR_COLORS[sum(map(ord, name or "")) % len(AVATAR_COLORS)]


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / 1024 / 1024:.1f} MB"


def highlight(text: str, q: str) -> list[list]:
    """Split text into [segment, is_match] pairs for <mark> highlighting."""
    q = (q or "").strip().lower()
    if not q:
        return [[text, False]]
    out, low, i = [], text.lower(), 0
    while (j := low.find(q, i)) >= 0:
        if j > i:
            out.append([text[i:j], False])
        out.append([text[j:j + len(q)], True])
        i = j + len(q)
    if i < len(text):
        out.append([text[i:], False])
    return out
