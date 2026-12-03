"""Small building blocks shared by the pages: icons, pills, avatars, relative times."""

from __future__ import annotations

import dash_mantine_components as dmc
from dash import html

from . import fmt


def icon(name: str, size: int = 18, **style) -> html.Span:
    """A Tabler icon shipped in assets/icons, drawn with the current text colour (CSS mask)."""
    return html.Span(className="icon", **{"aria-hidden": "true"}, style={
        "--icon": f"url(/assets/icons/{name}.svg)", "width": size, "height": size, **style})


def priority_badge(priority: str, **kwargs) -> dmc.Badge:
    return dmc.Badge(priority.capitalize(), color=fmt.PRIORITY_COLORS[priority],
                     variant=fmt.PRIORITY_VARIANTS[priority],
                     radius="xl", **kwargs)


def avatar(name: str | None, size: str | int = "sm") -> dmc.Avatar:
    if not name:
        return dmc.Avatar(icon("user", 14), size=size, radius="xl", color="gray", variant="outline")
    return dmc.Avatar(fmt.initials(name), size=size, radius="xl", color=fmt.avatar_color(name))


def when(ts: str, **kwargs) -> html.Span:
    """Relative time with the exact UTC timestamp on hover."""
    return html.Span(fmt.relative(ts), title=fmt.exact(ts), className="when", **kwargs)

