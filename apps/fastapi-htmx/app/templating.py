"""Jinja2 environment: filters for times, numbers, search highlighting, avatars."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from fastapi import Request
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape

from . import tickets as T

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
env = templates.env
env.trim_blocks = True
env.lstrip_blocks = True


def parse_ts(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def reltime(ts: str, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    dt = parse_ts(ts)
    seconds = (now - dt).total_seconds()
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)} h ago"
    if dt.date() == (now - timedelta(days=1)).date():
        return "yesterday"
    if dt.year == now.year:
        return f"{dt:%b} {dt.day}"
    return f"{dt:%b} {dt.day}, {dt.year}"


def utc(ts: str) -> str:
    return parse_ts(ts).strftime("%Y-%m-%d %H:%M UTC")


def highlight(text: str, q: str) -> Markup:
    if not q:
        return escape(text)
    parts = re.split(f"({re.escape(q)})", text, flags=re.IGNORECASE)
    return Markup("").join(Markup("<mark>{}</mark>").format(p) if i % 2 else escape(p)
                           for i, p in enumerate(parts))


def initials(name: str) -> str:
    return "".join(w[0] for w in name.split()[:2]).upper()


def num(n: int) -> str:
    return f"{n:,}"


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def filesize(n: int) -> str:
    for unit in ("B", "KB", "MB"):
        if n < 1024 or unit == "MB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


def with_ticket(url: str, tid: int | None) -> str:
    """The same URL with the open ticket set (or removed when tid is None)."""
    parts = urlsplit(url)
    pairs = [(k, v) for k, v in parse_qsl(parts.query) if k != "ticket"]
    if tid is not None:
        pairs.append(("ticket", str(tid)))
    return parts.path + ("?" + urlencode(pairs) if pairs else "")


def current_url(request: Request) -> str:
    """The page URL the browser shows (htmx sends it with every request)."""
    return request.headers.get("HX-Current-URL") or str(request.url)


env.filters.update(reltime=reltime, utc=utc, highlight=highlight, initials=initials, num=num,
                   filesize=filesize)
env.globals.update(T=T, plural=plural, with_ticket=with_ticket)


STATIC = Path(__file__).parent / "static"
ASSET_VERSION = str(max(int(p.stat().st_mtime) for p in STATIC.rglob("*") if p.is_file()))


def static(path: str) -> str:
    """A static URL with a cache-busting version (relative, so it works behind a proxy)."""
    return f"/static/{path}?v={ASSET_VERSION}"


env.globals["static"] = static
