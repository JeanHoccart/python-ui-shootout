"""The signed-in frame: header, sidebar, shared search and the sub pages (an SPA built with ui.sub_pages)."""

from __future__ import annotations

from typing import Any, Protocol
from urllib.parse import urlsplit

from nicegui import app, ui

from . import db, live
from .auth import current_user
from .theme import apply_theme, avatar, theme_button

NAV_VIEWS = [('all', 'All tickets', 'inbox'), ('mine', 'My tickets', 'person'),
             ('unassigned', 'Unassigned', 'person_off'), ('urgent', 'Urgent', 'local_fire_department')]
NAV_PAGES = [('board', 'Board', 'view_kanban', '/board'), ('dashboard', 'Dashboard', 'insights', '/dashboard')]

CTRL_K = '''(e) => {
  if (e.action === "keydown" && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.event.preventDefault();
    document.querySelector('input[aria-label="Search"]')?.focus();
  }
}'''


class Page(Protocol):
    root: ui.element

    def refresh_live(self, ids: list[int] | None) -> None: ...


class Shell:
    """Per-browser-tab state shared by the frame and whatever sub page is shown."""

    def __init__(self, user: db.User) -> None:
        self.user = user
        self.client = ui.context.client
        self.router = self.client.sub_pages_router
        self.page: Any = None   # the sub page currently shown (TicketList, Board or Dashboard)
        self.panel: Any = None  # the open TicketPanel, if any
        self.new_ticket: Any = None
        self.search: ui.input
        self.nav: dict[str, tuple[ui.link, ui.label | None, str]] = {}
        self._syncing_search = False

    # ── routing helpers ──

    @property
    def path(self) -> str:
        return urlsplit(self.router.current_path).path

    @property
    def query(self) -> str:
        return urlsplit(self.router.current_path).query

    def replace_url(self, url: str) -> None:
        """Change the address bar without a history entry (typing in the search box)."""
        self.router.current_path = url
        ui.navigate.history.replace(url)

    def page_alive(self, page: Any) -> bool:
        return page is not None and not page.root.is_deleted

    # ── search box shared by list, board and dashboard ──

    def set_search(self, text: str) -> None:
        if (self.search.value or '') != text:
            self._syncing_search = True
            try:
                self.search.set_value(text)
            finally:
                self._syncing_search = False

    def _on_search(self, value: str | None) -> None:
        if self._syncing_search:
            return
        if self.page_alive(self.page) and hasattr(self.page, 'on_search'):
            self.page.on_search(value or '')
        else:
            ui.navigate.to('/tickets' + db.Filters(q=value or '').to_query())

    # ── live updates and navigation ──

    def on_change(self, ids: list[int] | None) -> None:
        self.update_counts()
        if self.page_alive(self.page):
            self.page.refresh_live(ids)
        if self.page_alive(self.panel):
            self.panel.refresh_live(ids)

    def on_path(self, path: str) -> None:
        self.highlight_nav(path)
        if self.page_alive(self.page) and hasattr(self.page, 'on_path'):
            self.page.on_path(path)

    def update_counts(self) -> None:
        counts = db.view_counts(self.user.id)
        for key, (link, count_label, label) in self.nav.items():
            if count_label is not None:
                count_label.set_text(f'{counts[key]:,}')
                link.props['aria-label'] = f'{label} {counts[key]:,}'
                link.update()

    def highlight_nav(self, full_path: str) -> None:
        parts = urlsplit(full_path)
        if parts.path.startswith('/tickets'):
            current = db.Filters.from_query(parts.query).view
        else:
            current = parts.path.strip('/').split('/')[0]
        for key, (link, _, _) in self.nav.items():
            active = key == current
            link.classes(add='active') if active else link.classes(remove='active')
            if active:
                link.props['aria-current'] = 'page'
            else:
                link.props.pop('aria-current', None)
            link.update()

    def on_key(self, e) -> None:
        if e.key.escape and e.action.keydown:
            if self.new_ticket and self.new_ticket.dialog.value:
                return  # the dialog closes itself
            if self.page_alive(self.panel):
                self.panel.close()


def root() -> None:
    from . import board, dashboard, new_ticket, tickets  # pylint: disable=import-outside-toplevel

    user = current_user()
    if user is None:
        ui.navigate.to('/login')
        return
    shell = Shell(user)
    dark = apply_theme()

    with ui.header().classes('app-header h-14 px-2 sm:px-4 gap-1 sm:gap-3 items-center no-wrap'):
        ui.button(icon='menu', on_click=lambda: drawer.toggle(), color=None) \
            .props('flat round aria-label=Menu').classes('md:hidden text-neutral-600 dark:text-neutral-300')
        with ui.link(target='/tickets').classes('items-center gap-2 no-underline text-inherit max-md:hidden '
                                                'flex w-[200px] shrink-0'):
            ui.icon('support_agent', size='28px', color='primary')
            ui.label('Helpdesk').classes('text-lg font-semibold tracking-tight')
        shell.search = ui.input(placeholder='Search tickets', on_change=lambda e: shell._on_search(e.value)) \
            .props('dense outlined rounded clearable debounce=250 type=search aria-label=Search '
                   'aria-keyshortcuts=Control+K') \
            .classes('flex-1 max-w-xl min-w-0')
        with shell.search.add_slot('prepend'):
            ui.icon('search', size='20px')
        with shell.search.add_slot('append'):
            ui.html('<kbd>Ctrl K</kbd>', sanitize=False).classes('max-sm:hidden')
        ui.space().classes('max-sm:hidden')
        with ui.button(icon='add', on_click=lambda: shell.new_ticket.open()) \
                .props('unelevated no-caps aria-label="New ticket"').classes('shrink-0 px-2 sm:px-3'):
            ui.label('New ticket').classes('max-sm:hidden ml-1')
        theme_button(dark)
        with ui.button(color=None).props(f'flat no-caps aria-label="{user.name}" aria-haspopup=menu') \
                .classes('px-1 shrink-0 text-neutral-700 dark:text-neutral-200'):
            avatar(user.name, user.id, '30px')
            ui.label(user.name).classes('max-lg:hidden ml-2 text-sm')
            ui.icon('expand_more', size='18px').classes('max-lg:hidden')
            with ui.menu().props('role=menu anchor="bottom right" self="top right"'):
                with ui.column().classes('px-4 py-3 gap-0'):
                    ui.label(user.name).classes('font-medium')
                    ui.label(f'{user.username} · {user.role}').classes('text-xs text-grey-6')
                ui.separator()
                with ui.menu_item(on_click=lambda: sign_out()).props('role=menuitem'):
                    with ui.item_section().props('avatar'):
                        ui.icon('logout', size='20px')
                    ui.item_section('Sign out')

    with ui.left_drawer(bordered=True, fixed=False).props('breakpoint=767 width=240') \
            .classes('app-drawer p-3') as drawer:
        close_on_mobile = f'() => {{ if (window.innerWidth < 768) getElement({drawer.id}).hide(); }}'
        with ui.element('nav').props('aria-label="Views"').classes('w-full flex flex-col gap-0.5'):
            ui.label('Views').classes('px-3 pb-1 text-xs font-semibold uppercase tracking-wide text-grey-6')
            for key, label, icon in NAV_VIEWS:
                href = '/tickets' + db.Filters(view=key).to_query()
                with ui.link(target=href).classes('nav-link') as link:
                    ui.icon(icon, size='20px')
                    ui.label(label)
                    count = ui.label().classes('nav-count')
                link.on('click', js_handler=close_on_mobile)
                shell.nav[key] = (link, count, label)
            ui.separator().classes('my-3')
            for key, label, icon, href in NAV_PAGES:
                with ui.link(target=href).classes('nav-link') as link:
                    ui.icon(icon, size='20px')
                    ui.label(label)
                link.on('click', js_handler=close_on_mobile)
                shell.nav[key] = (link, None, label)

    def sign_out() -> None:
        app.storage.user.pop('user_id', None)
        shell.client.open('/login')

    shell.new_ticket = new_ticket.NewTicketDialog(shell)
    ui.keyboard(ignore=[]).on('key', js_handler=CTRL_K)
    ui.keyboard(on_key=shell.on_key, ignore=['input', 'textarea', 'select'])
    ui.on('undo-delete', lambda e: tickets.undo_delete(shell, int(e.args)))

    ui.sub_pages({
        '/tickets': tickets.tickets_page,
        '/board': board.board_page,
        '/dashboard': dashboard.dashboard_page,
    }, data={'shell': shell}).classes('w-full gap-0')

    shell.update_counts()
    shell.highlight_nav(shell.router.current_path)
    shell.router.on_path_changed(shell.on_path)
    live.tickets_changed.subscribe(shell.on_change)
    ui.timer(60, lambda: shell.on_change([]))  # keep relative times ("5 min ago") fresh
