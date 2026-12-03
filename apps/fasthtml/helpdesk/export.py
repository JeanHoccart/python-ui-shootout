"""CSV export (SPEC 9): a background job in a worker thread, polled by htmx for its progress."""

from __future__ import annotations

import csv
import io
import json
import secrets
import time

from fasthtml.common import *
from starlette.background import BackgroundTask
from starlette.responses import Response

from . import db
from .tickets import state_of
from .ui import Icon

ar = APIRouter()

CHUNK, PAUSE = 500, 0.1
HEADER = ["id", "subject", "customer", "status", "priority", "assignee", "created_at", "updated_at"]
JOBS: dict[str, dict] = {}


def run_export(job_id: str, state: db.ListState, me: int):
    """Deliberately slow: 500 rows, then 100 ms of sleep, until done (runs in a worker thread)."""
    job = JOBS[job_id]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(HEADER)
    offset = 0
    while True:
        rows = db.export_chunk(state, me, offset, CHUNK)
        writer.writerows(tuple(r) for r in rows)
        offset += len(rows)
        job["done"] = min(offset, job["total"])
        time.sleep(PAUSE)
        if len(rows) < CHUNK:
            break
    job["csv"] = out.getvalue().encode("utf-8")


def Progress_(job_id: str, job: dict):
    pct = int(job["done"] * 100 / job["total"]) if job["total"] else 0
    return Div(Progress(value=pct, max=100, aria_label="Export progress"), Span(f"Exporting… {pct}%"),
               id="export-status", cls="export-status", hx_get=f"/export/{job_id}", hx_trigger="every 250ms",
               hx_swap="outerHTML")


@ar("/export")
def post(req, auth, data: dict):
    state = state_of(req, data)
    now = time.monotonic()
    for k in [k for k, j in JOBS.items() if now - j["started"] > 600]:
        del JOBS[k]
    job_id = secrets.token_urlsafe(10)
    JOBS[job_id] = {"done": 0, "total": db.count(state, auth["id"]), "csv": None, "user": auth["id"], "started": now}
    return Progress_(job_id, JOBS[job_id]), BackgroundTask(run_export, job_id, state, auth["id"])


@ar("/export/{job_id}")
def get(job_id: str, auth):
    job = JOBS.get(job_id)
    if job is None or job["user"] != auth["id"]:
        return Div(id="export-status")
    if job["csv"] is None:
        return Progress_(job_id, job)
    url = f"/export/{job_id}/download"
    return (Div(Icon("circle-check-big"), Span(f"Exported {job['total']:,} rows."), A("Download again", href=url),
                id="export-status", cls="export-status done"),
            HtmxResponseHeaders(trigger=json.dumps({"download": {"url": url}})))


@ar("/export/{job_id}/download")
def get(job_id: str, auth):
    job = JOBS.get(job_id)
    if job is None or job["csv"] is None or job["user"] != auth["id"]:
        return Response("Export not found", status_code=404)
    return Response(job["csv"], media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="tickets.csv"'})
