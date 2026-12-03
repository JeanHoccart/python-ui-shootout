"""CSV export (SPEC section 9): slow on purpose, with a progress bar.

The click starts a ``@background`` job (it runs after the response, on
the event loop, sleeping 100 ms after each chunk of 500 rows — nobody else
waits). The button's zone polls the job with ``ui.interval`` while it
runs, shows a progress bar, then sends the browser to the finished file.
"""

from __future__ import annotations

import asyncio
import csv
import io
import secrets
from dataclasses import asdict

from bretzel import background, redirect, refreshable, ui
from bretzel.core import call_without_blocking
from bretzel.state import PageState, field
from fastapi import APIRouter
from starlette.responses import Response

from helpdesk.core import db
from helpdesk.features.tickets_logic import filters

HEADER = ["id", "subject", "customer", "status", "priority", "assignee", "created_at",
          "updated_at"]

#: Running and finished jobs: progress (0-100) and, once done, the CSV.
JOBS: dict[str, dict] = {}

router = APIRouter()


class ExportState(PageState):
    job: str = field(default="")
    progress: int = field(default=0)


@background
async def run_export(job: str, query: dict) -> None:
    f = db.Filters(**{k: tuple(v) if isinstance(v, list) else v for k, v in query.items()})
    total = max(1, await call_without_blocking(db.count_tickets, f))
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(HEADER)
    done, offset = 0, 0
    while True:
        rows = await call_without_blocking(db.list_tickets, f, 500, offset)
        if not rows:
            break
        writer.writerows([r["id"], r["subject"], r["customer"], r["status"], r["priority"],
                          r["assignee_username"] or "", r["created_at"], r["updated_at"]]
                         for r in rows)
        done += len(rows)
        offset += 500
        JOBS[job]["progress"] = min(99, done * 100 // total)
        await asyncio.sleep(0.1)
    JOBS[job].update(progress=100, data=out.getvalue().encode("utf-8"))


def start_export() -> None:
    state = ExportState()
    if state.job:
        return
    job = secrets.token_urlsafe(12)
    JOBS[job] = {"progress": 0, "data": None}
    state.job, state.progress = job, 0
    run_export.schedule(job=job, query=asdict(filters()))


def poll_export() -> None:
    state = ExportState()
    info = JOBS.get(state.job)
    if info is None:
        state.job = ""
        return
    state.progress = info["progress"]
    if info["data"] is not None:
        job, state.job = state.job, ""
        redirect(f"/exports/{job}/tickets.csv")


@router.get("/exports/{job}/tickets.csv")
def export_file(job: str) -> Response:
    info = JOBS.pop(job, None)
    if not info or info["data"] is None:
        return Response("This export is gone; start a new one.", status_code=404)
    return Response(info["data"], media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="tickets.csv"'})


@refreshable
def export_button() -> None:
    state = ExportState()
    if not state.job:
        ui.button("Export CSV", variant="outline", size="sm", icon_left="download",
                  on_click=start_export)
        return
    with ui.hstack(gap="sm", align="center", classes="min-w-48"):
        ui.progress(value=state.progress, max=100, size="sm", classes="w-28",
                    label="Export progress")
        ui.text(f"Exporting… {state.progress}%", size="xs", color="muted",
                classes="tabular-nums whitespace-nowrap")
        ui.interval(on_tick=poll_export, seconds=0.3)
