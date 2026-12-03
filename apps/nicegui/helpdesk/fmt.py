"""Display helpers shared by every screen: labels, colours, relative times, highlighting."""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime, timedelta

STATUS_LABEL = {'open': 'Open', 'pending': 'Pending', 'resolved': 'Resolved', 'closed': 'Closed'}
PRIORITY_LABEL = {'urgent': 'Urgent', 'high': 'High', 'normal': 'Normal', 'low': 'Low'}

# Colour carries meaning, the same everywhere (registered with app.colors in main.py).
STATUS_COLOR = {'open': 'open', 'pending': 'pending', 'resolved': 'resolved', 'closed': 'closed'}
PRIORITY_COLOR = {'urgent': 'urgent', 'high': 'high', 'normal': 'grey-6', 'low': 'grey-5'}
STATUS_ICON = {'open': 'radio_button_unchecked', 'pending': 'schedule', 'resolved': 'check_circle',
               'closed': 'lock'}
PRIORITY_ICON = {'urgent': 'priority_high', 'high': 'keyboard_double_arrow_up', 'normal': 'drag_handle',
                 'low': 'keyboard_arrow_down'}

# soft "pill" classes (Tailwind, with dark variants)
PILL = {
    'open': 'bg-blue-100 text-blue-800 dark:bg-blue-400/15 dark:text-blue-300',
    'pending': 'bg-amber-100 text-amber-800 dark:bg-amber-400/15 dark:text-amber-300',
    'resolved': 'bg-green-100 text-green-800 dark:bg-green-400/15 dark:text-green-300',
    'closed': 'bg-neutral-200 text-neutral-700 dark:bg-neutral-400/15 dark:text-neutral-300',
    'urgent': 'bg-red-100 text-red-800 dark:bg-red-400/15 dark:text-red-300',
    'high': 'bg-orange-100 text-orange-800 dark:bg-orange-400/15 dark:text-orange-300',
    'normal': 'bg-neutral-100 text-neutral-700 dark:bg-neutral-400/10 dark:text-neutral-300',
    'low': 'bg-neutral-100 text-neutral-500 dark:bg-neutral-400/10 dark:text-neutral-400',
}

AVATAR_COLORS = ['indigo-5', 'teal-6', 'deep-orange-5', 'purple-5', 'cyan-7', 'pink-5']
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s.]+$')
FIELD_LABEL = {'assignee_id': 'assignee', 'contact_email': 'contact email'}


def initials(name: str | None) -> str:
    return ''.join(part[0] for part in (name or '?').split()[:2]).upper()


def avatar_color(user_id: int | None) -> str:
    return 'grey-5' if user_id is None else AVATAR_COLORS[(user_id - 1) % len(AVATAR_COLORS)]


def parse(ts: str) -> datetime:
    return datetime.strptime(ts, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=UTC)


def relative(ts: str, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    at = parse(ts)
    seconds = (now - at).total_seconds()
    if seconds < 60:
        return 'just now'
    if seconds < 3600:
        return f'{int(seconds // 60)} min ago'
    if seconds < 86400:
        return f'{int(seconds // 3600)} h ago'
    if at.date() == now.date() - timedelta(days=1):
        return 'yesterday'
    if at.year == now.year:
        return f'{at:%b} {at.day}'
    return f'{at:%b} {at.day}, {at.year}'


def exact(ts: str) -> str:
    return parse(ts).strftime('%Y-%m-%d %H:%M:%S UTC')


def highlight(text: str, query: str) -> str:
    """HTML-escaped text with every case-insensitive match of `query` wrapped in <mark>."""
    query = query.strip()
    if not query:
        return html.escape(text)
    parts = re.split(f'({re.escape(query)})', text, flags=re.IGNORECASE)
    return ''.join(f'<mark>{html.escape(p)}</mark>' if i % 2 else html.escape(p) for i, p in enumerate(parts))


def event_value(field: str, raw: str, names: dict[int, str]) -> str:
    if raw == '':
        return '—'
    if field == 'status':
        return STATUS_LABEL.get(raw, raw)
    if field == 'priority':
        return PRIORITY_LABEL.get(raw, raw)
    if field == 'assignee_id':
        return names.get(int(raw), raw) if raw.isdigit() else raw
    return raw


def size(n: int) -> str:
    if n < 1024:
        return f'{n} B'
    if n < 1024 * 1024:
        return f'{n / 1024:.1f} KB'
    return f'{n / 1024 / 1024:.1f} MB'
