"""CSV export as a background job with a polled progress bar (the htmx "progress bar" pattern).

The job is deliberately slow (spec section 9): chunks of 500 rows, 100 ms of
sleep after each. It runs on the event loop with the database reads in a
worker thread, so other users are never blocked.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import secrets
import time
from dataclasses import dataclass, field

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from .. import tickets as T
from ..auth import User, current_user
from ..db import connect
from .common import form_data, render

router = APIRouter()

CHUNK = 500
PAUSE = 0.1
HEADER = ["id", "subject", "customer", "status", "priority", "assignee", "created_at", "updated_at"]


@dataclass
class Job:
    user_id: int
    total: int = 0
    done: int = 0
    finished: bool = False
    failed: bool = False
    data: bytes = b""
    created: float = field(default_factory=time.monotonic)
    task: asyncio.Task | None = None

    @property
    def percent(self) -> int:
        return 100 if self.finished else int(self.done * 100 / self.total) if self.total else 0


JOBS: dict[str, Job] = {}


async def run(job: Job, lq: T.ListQuery) -> None:
    conn = connect()
    try:
        sql, args = T.export_query(lq, job.user_id)
        job.total = await run_in_threadpool(
            lambda: conn.execute(f"SELECT count(*) FROM ({sql})", args).fetchone()[0])
        cursor = await run_in_threadpool(conn.execute, sql, args)
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(HEADER)
        while rows := await run_in_threadpool(cursor.fetchmany, CHUNK):
            writer.writerows(rows)
            job.done += len(rows)
            await asyncio.sleep(PAUSE)
        job.data = out.getvalue().encode("utf-8")
        job.finished = True
    except Exception:
        job.failed = True
        raise
    finally:
        conn.close()


def own_job(job_id: str, user: User) -> Job:
    job = JOBS.get(job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(404, "No such export")
    return job


@router.post("/export")
async def start(request: Request, form=Depends(form_data), user: User = Depends(current_user)):
    now = time.monotonic()
    for key in [k for k, j in JOBS.items() if now - j.created > 600]:
        del JOBS[key]
    job_id = secrets.token_urlsafe(12)
    job = JOBS[job_id] = Job(user_id=user.id)
    job.task = asyncio.create_task(run(job, T.ListQuery.parse(form)))
    return render(request, "partials/export.html", job_id=job_id, job=job)


@router.get("/export/{job_id}")
def progress(request: Request, job_id: str, user: User = Depends(current_user)):
    job = own_job(job_id, user)
    if job.failed:
        return render(request, "partials/export.html", job=None, error="Export failed, try again")
    if job.finished:  # back to the button, and let the browser download the file
        trigger = {"helpdesk:download": {"url": f"/export/{job_id}/tickets.csv"}}
        return render(request, "partials/export.html", job=None, headers={"HX-Trigger": json.dumps(trigger)})
    return render(request, "partials/export.html", job_id=job_id, job=job)


@router.get("/export/{job_id}/tickets.csv")
def download(job_id: str, user: User = Depends(current_user)):
    job = own_job(job_id, user)
    if not job.finished:
        raise HTTPException(409, "Export still running")
    return Response(job.data, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="tickets.csv"'})
