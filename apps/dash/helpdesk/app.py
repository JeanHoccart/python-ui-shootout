"""The Dash application: server, theme, root layout. Pages live in pages/."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

import dash
import dash_mantine_components as dmc
import diskcache
from dash import Dash, DiskcacheManager, State, dcc, html
from flask_login import current_user

from . import auth, db

HERE = Path(__file__).resolve().parent
DATA = Path(db.DB_PATH).resolve().parent

dmc.pre_render_color_scheme()

background = DiskcacheManager(diskcache.Cache(str(DATA / "dash-cache")))

app = Dash(
    __name__,
    use_pages=True,
    pages_folder=str(HERE / "pages"),
    assets_folder=str(HERE / "assets"),
    title="Helpdesk",
    update_title=None,
    compress=True,  # gzip/brotli the large JS bundles (flask-compress)
    suppress_callback_exceptions=True,
    background_callback_manager=background,
    # The page router also receives the key of the page currently on screen,
    # so a page can keep itself when only the search text or open ticket changes.
    routing_callback_inputs={"rendered": State("rendered-page", "data")},
)
server = app.server
server.secret_key = os.environ.get("HELPDESK_SECRET") or secrets.token_hex(32)
server.config.update(SESSION_COOKIE_SAMESITE="Lax", REMEMBER_COOKIE_SAMESITE="Lax")
auth.init(server)

THEME = {
    "primaryColor": "indigo",
    "defaultRadius": "md",
    "fontFamily": "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
    "headings": {"fontWeight": "650"},
    "components": {
        "Badge": {"styles": {"root": {"textTransform": "none", "fontWeight": 600}}},
    },
}


def root_layout():
    common = [dcc.Store(id="rendered-page")]
    if current_user.is_authenticated:
        body = shell.shell(current_user)  # module imported at the bottom (it registers callbacks)
    else:
        body = html.Div(dash.page_container, className="login-root")
    return dmc.MantineProvider(common + [body], theme=THEME, defaultColorScheme="auto")


app.layout = root_layout

# Tell the router which page is on screen (see urlstate.page_key).
app.clientside_callback(
    "(keys) => (keys.length ? keys[0] : null)",
    dash.Output("rendered-page", "data"),
    dash.Input({"type": "page-key", "page": dash.ALL}, "data"),
    prevent_initial_call=False,
)

from . import new_ticket, panel, shell  # noqa: E402,F401  (register callbacks)
