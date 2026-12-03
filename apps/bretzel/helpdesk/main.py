"""The Helpdesk on Bretzel — ``./run.sh`` serves it in production mode."""

from __future__ import annotations

import os

from bretzel import Bretzel
from bretzel.runtime import is_public_asset_path
from bretzel.server import action_path, auth, redirect_response

from helpdesk.core.theme import TEXTS, THEME
from helpdesk.features import (
    board,
    dashboard,
    export,
    login,
    new_ticket,
    panel,
    shell,
    state,
    tickets,
    tickets_logic,
)
from helpdesk.features.login import LOGIN_PATH

app = Bretzel(
    title="Helpdesk",
    secret_key=os.environ.get("BRETZEL_SECRET_KEY", "helpdesk-shootout-local-secret-key"),
    mode=os.environ.get("BRETZEL_MODE", "prod"),
    lang="en",
    theme=THEME,
    translations={"en": TEXTS},
)

PUBLIC_ACTIONS = frozenset({action_path(login.sign_in)})


@app.middleware
async def require_login(request, call_next):
    path = request.url.path
    if (path == LOGIN_PATH or is_public_asset_path(path) or path in PUBLIC_ACTIONS
            or auth.user_id(request)):
        return await call_next(request)
    return redirect_response(request, LOGIN_PATH)


app.include(state, login, shell, tickets_logic, panel, new_ticket, tickets, board,
            dashboard, export)
app.fastapi.include_router(panel.router)
app.fastapi.include_router(export.router)
