"""The ticket list (/tickets): views, search, filters, infinite scroll, bulk status and CSV export."""

from __future__ import annotations

import asyncio
import csv
import io
from urllib.parse import urlsplit

from nicegui import ui

from . import db, fmt, live
from .panel import panel_routes
from .theme import Heading

PAGE_SIZE = 50
ROW_HEIGHT = 44

COLUMNS = [
    {'name': 'id', 'label': 'ID', 'field': 'id', 'align': 'left', 'headerStyle': 'width: 5.5rem'},
    {'name': 'subject', 'label': 'Subject', 'field': 'subject', 'align': 'left'},
    {'name': 'customer', 'label': 'Customer', 'field': 'customer', 'align': 'left',
     'classes': 'gt-xs', 'headerClasses': 'gt-xs'},
    {'name': 'status', 'label': 'Status', 'field': 'status', 'align': 'left'},
    {'name': 'priority', 'label': 'Priority', 'field': 'priority', 'align': 'left',
     'classes': 'gt-xs', 'headerClasses': 'gt-xs'},
    {'name': 'assignee', 'label': 'Assignee', 'field': 'assignee', 'align': 'left',
     'classes': 'gt-sm', 'headerClasses': 'gt-sm'},
    {'name': 'updated', 'label': 'Updated', 'field': 'updated_at', 'align': 'left',
     'classes': 'gt-xs', 'headerClasses': 'gt-xs'},
]

# Vue templates for QTable cells: the rows are rendered in the browser from plain dicts.
SLOTS = {
    'body-selection': '''<q-checkbox v-model="props.selected" dense
                           :aria-label="'Select ticket #' + props.row.id" />''',
    'header-selection': '<q-checkbox v-model="props.selected" dense aria-label="Select all loaded tickets" />',
    'body-cell-id': '<q-td :props="props" class="text-grey-7 tabular-nums">#{{ props.row.id }}</q-td>',
    'body-cell-subject': '''<q-td :props="props" class="subject-cell">
        <a :href="props.row.href" class="subject-link" v-html="props.row.subject_html"></a></q-td>''',
    'body-cell-customer': '<q-td :props="props"><span v-html="props.row.customer_html"></span></q-td>',
    'body-cell-status': '''<q-td :props="props"><span class="pill" :class="props.row.status_class">
        <span class="pill-dot"></span>{{ props.row.status_label }}</span></q-td>''',
    'body-cell-priority': '''<q-td :props="props"><span class="pill" :class="props.row.priority_class">
        {{ props.row.priority_label }}</span></q-td>''',
    'body-cell-assignee': '''<q-td :props="props"><div class="row no-wrap items-center" style="gap: 8px">
        <q-avatar v-if="props.row.assignee" size="24px" :color="props.row.avatar_color" text-color="white"
                  font-size="10px" class="font-semibold" aria-hidden="true">{{ props.row.initials }}</q-avatar>
        <q-icon v-else name="person_outline" size="20px" class="text-grey-5" />
        <span :class="props.row.assignee ? '' : 'text-grey-6'">{{ props.row.assignee || 'Unassigned' }}</span>
        </div></q-td>''',
    'body-cell-updated': '''<q-td :props="props" class="text-grey-7">
        <span :title="props.row.updated_exact">{{ props.row.updated }}</span></q-td>''',
}


def tickets_page(shell) -> None:
    ui.page_title('Tickets · Helpdesk')
    TicketList(shell)


class TicketList:

    def __init__(self, shell) -> None:
        self.shell = shell
        shell.page = self  # before building: the nested panel route below already asks for it
        self.me = shell.user.id
        self.f = db.Filters.from_query(shell.query)
        self.limit = PAGE_SIZE
        self.total = 0
        self.loading = False
        self._syncing = False
        shell.set_search(self.f.q)

        with ui.row().classes('app-page w-full no-wrap gap-0 items-stretch') as self.root:
            with ui.column().classes('flex-1 min-w-0 h-full gap-3 p-3 sm:p-4'):
                self._build_toolbar()
                self._build_filters()
                self._build_bulk_bar()
                self._build_table()
                self._build_empty_state()
            ui.sub_pages(panel_routes(), data={'shell': shell, 'base': '/tickets'}) \
                .classes('panel-host')
        self.refresh()

    # ── building ──

    def _build_toolbar(self) -> None:
        with ui.row().classes('w-full items-center gap-x-3 gap-y-1 no-wrap'):
            with ui.column().classes('gap-0 min-w-0'):
                self.title = Heading(db.VIEWS[self.f.view], 1).classes('text-xl font-semibold leading-tight')
                self.count_label = ui.label().classes('text-sm text-grey-7 dark:text-grey-5 tabular-nums')
            ui.space()
            with ui.row().classes('items-center gap-2 no-wrap') as self.progress_row:
                self.progress = ui.linear_progress(value=0, show_value=False, size='6px') \
                    .props('rounded instant-feedback').classes('w-28 sm:w-40')
                self.progress_label = ui.label('Exporting… 0%').classes('text-sm text-grey-7 tabular-nums')
            self.progress_row.set_visibility(False)
            self.export_button = ui.button('Export CSV', icon='download', on_click=self.export) \
                .props('outline no-caps').classes('shrink-0')

    def _build_filters(self) -> None:
        with ui.row().classes('w-full items-center gap-2'):
            self.status_buttons: dict[str, ui.button] = {}
            with ui.element('div').props('role=group aria-label=Status').classes('flex flex-wrap gap-1.5'):
                for status in db.STATUSES:
                    with ui.button(on_click=lambda s=status: self.toggle_status(s), color=None) \
                            .props('flat no-caps dense aria-pressed=false') \
                            .classes('toggle-chip px-3 text-sm') as button:
                        ui.icon('circle', size='9px', color=fmt.STATUS_COLOR[status]).classes('mr-2')
                        ui.label(fmt.STATUS_LABEL[status])
                        button.count = ui.label().classes('ml-1.5 opacity-60 tabular-nums')
                    self.status_buttons[status] = button
            self.priority = ui.select({p: fmt.PRIORITY_LABEL[p] for p in db.PRIORITIES}, label='Priority',
                                      multiple=True, value=list(self.f.priorities),
                                      on_change=lambda e: self.set_filter(priorities=e.value or [])) \
                .props('dense outlined options-dense clearable').classes('w-36 max-sm:flex-1')
            self.assignee = ui.select({'unassigned': 'Unassigned'} | {u.username: u.name for u in db.users()},
                                      label='Assignee', multiple=True, value=list(self.f.assignees),
                                      on_change=lambda e: self.set_filter(assignees=e.value or [])) \
                .props('dense outlined options-dense clearable').classes('w-40 max-sm:flex-1')
            self.sort = ui.select(db.SORTS, label='Sort', value=self.f.sort,
                                  on_change=lambda e: self.set_filter(sort=e.value or 'newest')) \
                .props('dense outlined options-dense').classes('w-32 max-sm:flex-1')
            self.clear_button = ui.button('Clear filters', icon='filter_alt_off', on_click=self.clear_filters) \
                .props('flat no-caps dense').classes('px-2 text-grey-8 dark:text-grey-4')

    def _build_bulk_bar(self) -> None:
        with ui.row().classes('w-full items-center gap-3 rounded-lg px-3 py-1.5 bg-indigo-50 '
                              'dark:bg-indigo-400/10') as self.bulk_bar:
            self.selected_label = ui.label().classes('font-medium text-sm')
            self.bulk_status = ui.select({s: fmt.STATUS_LABEL[s] for s in db.STATUSES}, label='Set status',
                                         on_change=self.apply_bulk_status) \
                .props('dense outlined options-dense').classes('w-40')
            ui.button('Clear selection', on_click=self.clear_selection).props('flat no-caps dense')
        self.bulk_bar.set_visibility(False)

    def _build_table(self) -> None:
        self.scroller = ui.scroll_area().classes('table-scroller flex-1 min-h-0 w-full rounded-lg border '
                                                 'border-neutral-200 dark:border-neutral-800')
        self.scroller.on('scroll', self.on_scroll, args=['verticalPosition', 'verticalSize',
                                                         'verticalContainerSize'], throttle=0.15)
        with self.scroller:
            self.table = ui.table(columns=COLUMNS, rows=[], row_key='id', selection='multiple',
                                  pagination={'rowsPerPage': 0}, on_select=self.on_select) \
                .props('flat hide-bottom wrap-cells=false').classes('ticket-table')
            for name, template in SLOTS.items():
                self.table.add_slot(name, template)
            # optimistic selection: tick the checkbox at once instead of after the server round trip
            self.table.on('update:selected',
                          js_handler=f'(rows) => {{ mounted_app.elements[{self.table.id}].props.selected = rows; }}')
            with ui.row().classes('w-full justify-center py-3 text-sm text-grey-6 gap-2 items-center') as self.footer:
                self.footer_spinner = ui.spinner(size='16px')
                self.footer_label = ui.label()

    def _build_empty_state(self) -> None:
        with ui.column().classes('flex-1 w-full items-center justify-center gap-2 text-center') as self.empty:
            ui.icon('search_off', size='48px').classes('text-grey-5')
            ui.label('No tickets match these filters').classes('text-lg font-medium')
            ui.label('Try another search term or remove some filters.').classes('text-sm text-grey-7')
            ui.button('Clear filters', icon='filter_alt_off', on_click=self.clear_filters) \
                .props('unelevated no-caps').classes('mt-2')
        self.empty.set_visibility(False)

    # ── data ──

    def refresh(self, *, reset: bool = False) -> None:
        if reset:
            self.limit = PAGE_SIZE
            self.table.selected = []
            self.scroller.scroll_to(pixels=0)
        self.total = db.count_tickets(self.f, self.me)
        rows = db.list_tickets(self.f, self.me, self.limit)
        self.table.rows = [self._row(r) for r in rows]
        self.count_label.set_text(f'{self.total:,} ticket{"" if self.total == 1 else "s"}')
        self.title.set_text(db.VIEWS[self.f.view])
        counts = db.status_counts(self.f, self.me)
        for status, button in self.status_buttons.items():
            pressed = status in self.f.statuses
            button.count.set_text(f'{counts[status]:,}')
            button.props['aria-pressed'] = 'true' if pressed else 'false'
            button.props['aria-label'] = f'{fmt.STATUS_LABEL[status]} {counts[status]:,}'
            button.update()
        self.clear_button.set_visibility(self.f.narrowed and self.total > 0)
        self.scroller.set_visibility(self.total > 0)
        self.empty.set_visibility(self.total == 0)
        loaded = len(rows)
        self.footer_spinner.set_visibility(loaded < self.total)
        self.footer_label.set_text(f'Loading more… ({loaded:,} of {self.total:,})' if loaded < self.total
                                   else ('' if self.total <= PAGE_SIZE else f'All {self.total:,} loaded'))
        self._update_bulk_bar()

    def _row(self, r) -> dict:
        query = self.f.to_query()
        return {
            'id': r['id'],
            'href': f'/tickets/{r["id"]}{query}',
            'subject': r['subject'],
            'subject_html': fmt.highlight(r['subject'], self.f.q),
            'customer': r['customer'],
            'customer_html': fmt.highlight(r['customer'], self.f.q),
            'status': r['status'],
            'status_label': fmt.STATUS_LABEL[r['status']],
            'status_class': fmt.PILL[r['status']],
            'priority': r['priority'],
            'priority_label': fmt.PRIORITY_LABEL[r['priority']],
            'priority_class': fmt.PILL[r['priority']],
            'assignee': r['assignee'] or '',
            'initials': fmt.initials(r['assignee']),
            'avatar_color': fmt.avatar_color(r['assignee_id']),
            'updated': fmt.relative(r['updated_at']),
            'updated_exact': fmt.exact(r['updated_at']),
            'updated_at': r['updated_at'],
        }

    def set_compact(self, compact: bool) -> None:
        """Fewer columns while the ticket panel takes the right side of the screen."""
        if compact:
            self.table.props['visible-columns'] = ['id', 'subject', 'customer', 'status', 'priority']
        else:
            self.table.props.pop('visible-columns', None)
        self.table.update()

    def refresh_live(self, ids: list[int] | None) -> None:
        self.refresh()

    def on_scroll(self, e) -> None:
        position, size, container = (e.args.get(k, 0) for k in ('verticalPosition', 'verticalSize',
                                                                  'verticalContainerSize'))
        if position + container >= size - 6 * ROW_HEIGHT and len(self.table.rows) < self.total:
            self.limit += PAGE_SIZE
            self.refresh()

    # ── filters and URL ──

    def url(self) -> str:
        panel = self.shell.panel
        tid = f'/{panel.tid}' if self.shell.page_alive(panel) else ''
        return f'/tickets{tid}{self.f.to_query()}'

    def set_filter(self, *, push: bool = True, **changes) -> None:
        if self._syncing:
            return
        for key, value in changes.items():
            setattr(self.f, key, value)
        self.refresh(reset=True)
        if push:
            ui.navigate.to(self.url())  # a history entry, so Back restores the previous filters
        else:
            self.shell.replace_url(self.url())

    def toggle_status(self, status: str) -> None:
        statuses = [s for s in db.STATUSES if (s in self.f.statuses) != (s == status)]
        self.set_filter(statuses=statuses)

    def on_search(self, q: str) -> None:
        # the first keystroke of a search creates a history entry, the following ones replace it
        self.set_filter(q=q, push=not self.f.q)

    def clear_filters(self) -> None:
        self._sync_controls(db.Filters(view=self.f.view, sort=self.f.sort))
        self.set_filter(q='', statuses=[], priorities=[], assignees=[])

    def on_path(self, path: str) -> None:
        """Back/forward (or a sidebar link) changed the URL: show what it describes."""
        parts = urlsplit(path)
        if not parts.path.startswith('/tickets'):
            return
        f = db.Filters.from_query(parts.query)
        if f != self.f:
            self._sync_controls(f)
            self.f = f
            self.refresh(reset=True)

    def _sync_controls(self, f: db.Filters) -> None:
        self._syncing = True
        try:
            self.priority.set_value(list(f.priorities))
            self.assignee.set_value(list(f.assignees))
            self.sort.set_value(f.sort)
            self.shell.set_search(f.q)
        finally:
            self._syncing = False

    # ── selection and bulk status ──

    def on_select(self, _=None) -> None:
        self._update_bulk_bar()

    def _update_bulk_bar(self) -> None:
        n = len(self.table.selected)
        self.bulk_bar.set_visibility(n > 0)
        self.selected_label.set_text(f'{n} selected')

    def clear_selection(self) -> None:
        self.table.selected = []
        self._update_bulk_bar()

    def apply_bulk_status(self, e) -> None:
        if not e.value:
            return
        ids = [row['id'] for row in self.table.selected]
        changed = db.bulk_set_status(ids, e.value, self.me)
        self.bulk_status.set_value(None)
        self.table.selected = []
        ui.notify(f'{len(ids)} ticket{"" if len(ids) == 1 else "s"} updated', type='positive')
        live.changed(*changed)

    # ── export ──

    async def export(self) -> None:
        f, total = db.Filters(**vars(self.f)), max(self.total, 1)
        self.export_button.set_visibility(False)
        self.progress_row.set_visibility(True)
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator='\n')
        writer.writerow(['id', 'subject', 'customer', 'status', 'priority', 'assignee', 'created_at', 'updated_at'])
        done = 0
        try:
            for chunk in db.export_rows(f, self.me):
                writer.writerows(chunk)
                done += len(chunk)
                self.progress.set_value(done / total)
                self.progress_label.set_text(f'Exporting… {min(100, round(100 * done / total))}%')
                await asyncio.sleep(0.1)  # deliberately slow (SPEC 9); other users keep working meanwhile
            ui.download.content(buffer.getvalue().encode('utf-8'), 'tickets.csv', 'text/csv; charset=utf-8')
            ui.notify(f'Exported {done:,} ticket{"" if done == 1 else "s"}', type='positive')
        finally:
            self.progress_row.set_visibility(False)
            self.export_button.set_visibility(True)
            self.progress.set_value(0)


def undo_delete(shell, tid: int) -> None:
    if db.restore_ticket(tid, shell.user):
        ui.notify(f'Ticket #{tid} restored', type='positive')
        live.changed(tid)
    else:
        ui.notify(f'Ticket #{tid} can no longer be restored', type='warning')
