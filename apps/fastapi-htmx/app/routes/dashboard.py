"""The dashboard: tiles, two server-rendered SVG charts, top customers."""

from __future__ import annotations

import math
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Request

from .. import tickets as T
from ..auth import User, current_user
from ..db import get_db
from .common import is_htmx, render, shell_context

router = APIRouter()

RANGES = (7, 30, 90)


def nice_scale(value: int, ticks: int = 4) -> tuple[int, int]:
    """A round axis maximum above `value` and its step, e.g. 38 -> (40, 10)."""
    raw = max(value, 1) / ticks
    magnitude = 10 ** math.floor(math.log10(raw))
    step = max(1, int(next(s * magnitude for s in (1, 2, 5, 10) if s * magnitude >= raw)))
    return max(step, math.ceil(value / step) * step), step


def line_chart(series: list[tuple[Any, int]], width: int = 640, height: int = 220) -> dict[str, Any]:
    left, right, top, bottom = 34, 12, 12, 26
    w, h = width - left - right, height - top - bottom
    top_value, tick = nice_scale(max((n for _, n in series), default=0))
    step = w / max(1, len(series) - 1)
    points = [(left + i * step, top + h - n / top_value * h, d, n) for i, (d, n) in enumerate(series)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in points)
    area = f"{left},{top + h} {line} {left + w:.1f},{top + h}"
    every = max(1, len(series) // 6)
    x_labels = [(x, f"{d:%b} {d.day}") for i, (x, _, d, _) in enumerate(points)
                if (len(series) - 1 - i) % every == 0]
    grid = [(top + h - v / top_value * h, v) for v in range(0, top_value + 1, tick)]
    return {"width": width, "height": height, "left": left, "right": width - right, "bottom": top + h,
            "points": points, "line": line, "area": area, "x_labels": x_labels, "grid": grid,
            "dots": len(series) <= 31}


def bar_chart(by_status: dict[str, int], width: int = 420, height: int = 220) -> dict[str, Any]:
    top, bottom, left = 22, 28, 8
    h = height - top - bottom
    top_value = max(by_status.values(), default=0) * 1.08 or 1
    slot = (width - 2 * left) / len(by_status)
    bars = []
    for i, (status, n) in enumerate(by_status.items()):
        bh = n / top_value * h
        bars.append({"status": status, "n": n, "x": left + i * slot + slot * 0.2, "w": slot * 0.6,
                     "y": top + h - bh, "h": bh, "cx": left + i * slot + slot / 2})
    return {"width": width, "height": height, "bars": bars, "baseline": top + h}


def dashboard_context(db: sqlite3.Connection, days: int) -> dict[str, Any]:
    data = T.dashboard(db, days)
    return {"data": data, "days": days, "ranges": RANGES,
            "line": line_chart(data["series"]), "bars": bar_chart(data["by_status"])}


@router.get("/dashboard")
def dashboard(request: Request, range: int = 30, user: User = Depends(current_user),  # noqa: A002
              db: sqlite3.Connection = Depends(get_db)):
    days = range if range in RANGES else 30
    ctx = dashboard_context(db, days)
    if is_htmx(request):
        return render(request, "partials/dashboard.html", **ctx)
    return render(request, "dashboard.html", **ctx, **shell_context(request, db, user, "dashboard"))
