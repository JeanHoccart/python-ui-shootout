"""Sign-in: a login page, a middleware guarding every other route, and the current user."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import Request
from fastapi.responses import RedirectResponse
from nicegui import app, ui
from starlette.middleware.base import BaseHTTPMiddleware

from . import db
from .theme import Heading, apply_theme

PUBLIC_PATHS = {'/login'}


def current_user() -> db.User | None:
    return db.user(app.storage.user.get('user_id'))


class AuthMiddleware(BaseHTTPMiddleware):
    """Send anonymous visitors to /login (NiceGUI's own assets and websocket stay public)."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path == '/':
            return RedirectResponse('/tickets')
        if not path.startswith(('/_nicegui', '/static')) and path not in PUBLIC_PATHS \
                and not app.storage.user.get('user_id'):
            target = path + (f'?{request.url.query}' if request.url.query else '')
            return RedirectResponse(f'/login?redirect_to={quote(target)}')
        return await call_next(request)


def _safe_target(target: str) -> str:
    return target if target.startswith('/') and not target.startswith('//') else '/tickets'


@ui.page('/login', title='Sign in · Helpdesk')
def login_page(redirect_to: str = '/tickets'):
    if current_user():
        return RedirectResponse(_safe_target(redirect_to))
    apply_theme()
    ui.query('body').classes('login-page')

    def sign_in() -> None:
        user = db.check_password(username.value or '', password.value or '')
        if user is None:
            error.set_visibility(True)
            password.set_value('')
            password.run_method('focus')
            return
        app.storage.user['user_id'] = user.id
        ui.navigate.to(_safe_target(redirect_to))

    with ui.column().classes('absolute-center w-full max-w-sm px-4 items-stretch gap-6'):
        with ui.row().classes('items-center gap-3 self-center'):
            ui.icon('support_agent', size='36px', color='primary')
            ui.label('Helpdesk').classes('text-2xl font-semibold tracking-tight')
        with ui.card().props('flat bordered').classes('w-full p-6 gap-4'):
            with ui.column().classes('gap-0'):
                Heading('Sign in', 1).classes('text-lg font-semibold')
                ui.label('Use your support team account.').classes('text-sm text-grey-7 dark:text-grey-5')
            with ui.row().classes('w-full items-center gap-2 rounded-md px-3 py-2 bg-red-50 text-red-800 '
                                  'dark:bg-red-400/15 dark:text-red-200').props('role=alert') as error:
                ui.icon('error_outline', size='20px')
                ui.label('Invalid username or password').classes('text-sm')
            error.set_visibility(False)
            username = ui.input('Username').props('outlined autofocus autocomplete=username').classes('w-full')
            password = ui.input('Password', password=True, password_toggle_button=True) \
                .props('outlined autocomplete=current-password').classes('w-full')
            for field in (username, password):
                field.on('keydown.enter', sign_in)
            ui.button('Sign in', on_click=sign_in).props('unelevated no-caps size=md').classes('w-full')
