"""The board (/board): four status columns, drag and drop (SortableJS via make_sortable) or a Move menu."""

from __future__ import annotations

from urllib.parse import parse_qs, urlencode, urlsplit

from nicegui import events, ui

from . import db, fmt, live
from .panel import panel_routes
from .theme import Heading, avatar, pill

PER_COLUMN = 20


def board_page(shell) -> None:
    ui.page_title('Board · Helpdesk')
    Board(shell)


def board_columns(q: str) -> dict[str, tuple[int, list]]:
    where = 'WHERE t.status = ?'
    params: list = []
    if q.strip():
        where += ' AND (instr(lower(t.subject), ?) > 0 OR instr(lower(c.name), ?) > 0)'
        params = [q.strip().lower()] * 2
    columns = {}
    for status in db.STATUSES:
        total = db.conn.execute(f'SELECT count(*) {db.FROM} {where}', [status, *params]).fetchone()[0]
        cards = db.conn.execute(f'SELECT {db.COLUMNS} {db.FROM} {where} ORDER BY t.updated_at DESC, t.id DESC '
                                'LIMIT ?', [status, *params, PER_COLUMN]).fetchall()
        columns[status] = (total, cards)
    return columns


class Board:

    def __init__(self, shell) -> None:
        self.shell = shell
        shell.page = self  # before building: the nested panel route below already asks for it
        self.q = parse_qs(shell.query).get('q', [''])[0]
        shell.set_search(self.q)
        self.containers: dict[int, str] = {}
        with ui.row().classes('app-page w-full no-wrap gap-0 items-stretch') as self.root:
            with ui.column().classes('flex-1 min-w-0 h-full gap-3 p-3 sm:p-4'):
                with ui.row().classes('w-full items-baseline gap-3'):
                    Heading('Board', 1).classes('text-xl font-semibold')
                    ui.label('Drag a card to change its status, or use its ⋮ menu.') \
                        .classes('text-sm text-grey-7 dark:text-grey-5 max-sm:hidden')
                with ui.element('div').classes('flex-1 min-h-0 w-full overflow-x-auto'):
                    self.columns()
            ui.sub_pages(panel_routes(), data={'shell': shell, 'base': '/board'}).classes('panel-host')

    def query(self) -> str:
        return f'?{urlencode({"q": self.q})}' if self.q else ''

    @ui.refreshable_method
    def columns(self) -> None:
        self.containers = {}
        with ui.element('div').classes('grid grid-cols-4 gap-3 h-full min-w-[960px]'):
            for status, (total, cards) in board_columns(self.q).items():
                label = fmt.STATUS_LABEL[status]
                with ui.element('section').classes('board-column flex flex-col min-h-0 h-full') \
                        .props(f'aria-label="{label} {total:,}"'):
                    with ui.row().classes('items-center gap-2 px-3 pt-3 pb-2 no-wrap'):
                        ui.icon(fmt.STATUS_ICON[status], size='18px', color=fmt.STATUS_COLOR[status])
                        Heading(label, 2).classes('text-sm font-semibold')
                        ui.label(f'{total:,}').classes(f'pill {fmt.PILL[status]}')
                    with ui.scroll_area().classes('flex-1 min-h-0 board-scroller'):
                        # no flex gap between cards: a drop in a gap would be ignored by SortableJS,
                        # so each card sits in an item padded at the bottom instead
                        with ui.column().classes('w-full gap-0 min-h-[4rem]') as container:
                            for card in cards:
                                self.card(card)
                        container.make_sortable(group='board', on_end=self.on_drop, ghost_class='opacity-40')
                        self.containers[container.id] = status
                        if total > len(cards):
                            ui.label(f'+{total - len(cards):,} more').classes('w-full text-center text-xs text-grey-6 py-1')
                        elif total == 0:
                            ui.label('No tickets').classes('w-full text-center text-xs text-grey-6 py-4')

    def card(self, t) -> None:
        href = f'/board/{t["id"]}{self.query()}'
        with ui.element('div').classes('w-full pb-2') as item, \
                ui.card().props('flat bordered').classes('board-card w-full p-3 gap-1.5'):
            item.ticket_id = t['id']
            with ui.row().classes('w-full items-center no-wrap gap-2'):
                ui.label(f'#{t["id"]}').classes('text-xs text-grey-7 tabular-nums')
                ui.space()
                pill(t['priority'], fmt.PRIORITY_LABEL[t['priority']], dot=False)
                with ui.button(icon='more_vert').props(f'flat round dense size=sm aria-label="Move ticket #{t["id"]}"'):
                    with ui.menu():
                        ui.label('Move to').classes('px-4 pt-2 text-xs text-grey-6')
                        for status in db.STATUSES:
                            if status != t['status']:
                                ui.menu_item(fmt.STATUS_LABEL[status],
                                             on_click=lambda s=status, tid=t['id']: self.move(tid, s)) \
                                    .props('role=menuitem')
            ui.link(t['subject'], href) \
                .classes('text-sm font-medium leading-snug text-inherit no-underline hover:underline break-words')
            with ui.row().classes('w-full items-center no-wrap gap-2'):
                ui.label(t['customer']).classes('text-xs text-grey-7 dark:text-grey-5 truncate flex-1 min-w-0')
                if t['assignee']:
                    avatar(t['assignee'], t['assignee_id'], '22px').tooltip(t['assignee'])
                else:
                    ui.icon('person_outline', size='18px').classes('text-grey-5').tooltip('Unassigned')

    def on_drop(self, e: events.SortableEventArguments) -> None:
        status = self.containers.get(e.target.id)
        tid = getattr(e.item, 'ticket_id', None)
        if status and tid:
            self.move(tid, status)
        else:
            self.columns.refresh()

    def move(self, tid: int, status: str) -> None:
        if db.update_ticket(tid, self.shell.user.id, status=status):
            ui.notify(f'#{tid} moved to {fmt.STATUS_LABEL[status]}', type='positive', timeout=1500)
            live.changed(tid)
        else:
            self.columns.refresh()

    def refresh_live(self, ids: list[int] | None) -> None:
        self.columns.refresh()

    def on_search(self, q: str) -> None:
        self.q = q
        path = urlsplit(self.shell.router.current_path).path
        self.shell.replace_url(path + self.query())
        self.columns.refresh()
