"""Helpdesk — the Reflex implementation of the shared spec."""

from __future__ import annotations

import reflex as rx
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from . import db, live
from .board import board_page
from .dashboard import dashboard_page
from .login import login_page
from .state import AppState, BoardState, DashboardState, ListState, verify
from .tickets import tickets_page


async def download_attachment(request: Request) -> Response:
    """Serve an attachment BLOB with its original name and content type."""
    if verify(request.cookies.get("helpdesk_session", "")) is None:
        return Response("Sign in first", status_code=401)
    aid = request.path_params["aid"]
    row = db.attachment(aid)
    if row is None:
        return Response("Not found", status_code=404)
    name = row["filename"].replace('"', "")
    return Response(row["data"], media_type=row["content_type"],
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


files_api = Starlette(routes=[Route("/files/{aid:int}", download_attachment)])


def index() -> rx.Component:
    return rx.center(rx.spinner(size="3"), height="100dvh")


app = rx.App(
    stylesheets=["/app.css"],
    head_components=[rx.el.link(rel="icon", href="/favicon.svg", type="image/svg+xml")],
    api_transformer=files_api,
)
app.add_page(index, route="/", title="Helpdesk", on_load=rx.redirect("/tickets", replace=True))
app.add_page(login_page, route="/login", title="Sign in · Helpdesk",
             on_load=AppState.login_page_load)
app.add_page(tickets_page, route="/tickets", title="Tickets · Helpdesk", on_load=ListState.on_load)
app.add_page(board_page, route="/board", title="Board · Helpdesk", on_load=BoardState.on_load)
app.add_page(dashboard_page, route="/dashboard", title="Dashboard · Helpdesk",
             on_load=DashboardState.on_load)
app.register_lifespan_task(live.watch_database)
live.app = app
