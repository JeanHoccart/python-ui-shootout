"""The ticket panel: inline editing saved on the fly, conversation, reply, attachments, delete + undo.

It is the nested `ui.sub_pages` route `/{ticket_id}` of both the list and the board,
so opening or closing it changes the URL without rebuilding the page behind it.
"""

from __future__ import annotations

from nicegui import ui

from . import db, fmt, live
from .theme import Heading, avatar

SUBJECT_ERROR = 'Subject must be between 3 and 120 characters'
EMAIL_ERROR = 'Enter a valid email address'
EVENT_ICON = {'status': 'swap_horiz', 'priority': 'flag', 'assignee_id': 'person', 'subject': 'edit',
              'contact_email': 'alternate_email'}


def subject_ok(value: str | None) -> bool:
    return 3 <= len((value or '').strip()) <= 120


def email_ok(value: str | None) -> bool:
    return bool(fmt.EMAIL_RE.match((value or '').strip()))


def panel_routes() -> dict:
    return {'/': no_panel, '/{ticket_id}': panel_page}


def no_panel(shell) -> None:
    shell.panel = None
    if hasattr(shell.page, 'set_compact'):
        shell.page.set_compact(False)


def panel_page(shell, base: str, ticket_id: str) -> None:
    shell.panel = TicketPanel(shell, int(ticket_id) if ticket_id.isdigit() else 0, base)
    if hasattr(shell.page, 'set_compact'):
        shell.page.set_compact(True)


def counter(field: ui.input, limit: int, *, trim: bool) -> None:
    """A live `{n}/{limit}` counter in the field's Quasar counter slot."""
    field.props('counter')
    with field.add_slot('counter'):
        ui.label().bind_text_from(field, 'value',
                                  backward=lambda v: f'{len((v or "").strip() if trim else (v or ""))}/{limit}')


class TicketPanel:

    def __init__(self, shell, tid: int, base: str) -> None:
        self.shell = shell
        self.tid = tid
        self.base = base
        self.me = shell.user
        self._syncing = False
        self.ticket = db.ticket(tid)
        overlay = ' overlay' if base == '/board' else ''
        with ui.element('aside').classes('ticket-panel h-full flex flex-col shrink-0 w-full sm:w-[520px] xl:w-[480px]' + overlay) as self.root:
            if self.ticket is None:
                self._build_not_found()
            else:
                self.root.props(f'aria-label="Ticket #{tid}"')
                self._build()

    # ── layout ──

    def _close_button(self) -> None:
        ui.button(icon='close', on_click=self.close).props('flat round dense aria-label="Close panel"') \
            .tooltip('Close (Esc)')

    def _build_not_found(self) -> None:
        with ui.row().classes('w-full items-center px-4 py-3 border-b border-neutral-200 dark:border-neutral-800'):
            ui.label('Ticket').classes('text-base font-semibold')
            ui.space()
            self._close_button()
        with ui.column().classes('flex-1 w-full items-center justify-center text-center gap-2 p-6'):
            ui.icon('find_in_page', size='48px').classes('text-grey-5')
            self.not_found = ui.label('Ticket not found').classes('text-lg font-medium')
            ui.label('It may have been deleted, or the link is wrong.').classes('text-sm text-grey-7')
            ui.button('Back to the list', on_click=self.close).props('outline no-caps').classes('mt-2')

    def _build(self) -> None:
        t = self.ticket
        self.server = {k: t[k] for k in db.EDITABLE}
        with ui.column().classes('w-full gap-1 px-4 pt-3 pb-2 border-b border-neutral-200 dark:border-neutral-800'):
            with ui.row().classes('w-full items-start no-wrap gap-1'):
                self.heading = Heading(f'#{t["id"]} {t["subject"]}', 2) \
                    .classes('flex-1 min-w-0 text-base font-semibold leading-snug pt-1.5 break-words')
                with ui.row().classes('items-center gap-1 text-positive text-sm pt-2 shrink-0') \
                        .props('role=status aria-live=polite') as self.saved:
                    ui.icon('check_circle', size='16px')
                    ui.label('Saved')
                self.saved.set_visibility(False)
                if self.me.is_admin:
                    ui.button(icon='delete_outline', on_click=self.delete) \
                        .props('flat round dense color=grey-7 aria-label="Delete ticket"').tooltip('Delete ticket')
                self._close_button()
            self.meta = ui.label().classes('text-xs text-grey-7 dark:text-grey-5')
        self._update_meta()

        with ui.scroll_area().classes('panel-scroller flex-1 min-h-0 w-full') as self.scroller:
            with ui.column().classes('w-full gap-4 p-4'):
                self._build_fields()
                self._build_attachments()
                with ui.column().classes('w-full gap-3'):
                    ui.label('Conversation').classes('text-xs font-semibold uppercase tracking-wide text-grey-6')
                    self.timeline()

        with ui.column().classes('w-full gap-2 p-3 border-t border-neutral-200 dark:border-neutral-800'):
            self.reply = ui.textarea('Reply', placeholder='Write a reply to the customer…',
                                     validation={'Replies are limited to 2000 characters':
                                                 lambda v: len(v or '') <= 2000}) \
                .props('outlined autogrow dense input-style="max-height: 9rem"').classes('w-full')
            counter(self.reply, 2000, trim=False)
            self.reply.on('keydown.ctrl.enter', self.send).on('keydown.meta.enter', self.send)
            with ui.row().classes('w-full items-center'):
                ui.label('Ctrl + Enter to send').classes('text-xs text-grey-6 max-sm:hidden')
                ui.space()
                ui.button('Send', icon='send', on_click=self.send).props('unelevated no-caps') \
                    .bind_enabled_from(self.reply, 'value', backward=lambda v: bool((v or '').strip()))

    def _build_fields(self) -> None:
        t = self.ticket
        with ui.grid().classes('w-full gap-2 grid-cols-2 sm:grid-cols-3'):
            self.status = ui.select({s: fmt.STATUS_LABEL[s] for s in db.STATUSES}, label='Status',
                                    value=t['status'], on_change=lambda e: self._save_choice(status=e.value)) \
                .props('dense outlined rounded options-dense')
            with self.status.add_slot('prepend'):
                self.status_dot = ui.icon('circle', size='10px', color=fmt.STATUS_COLOR[t['status']])
            self.priority = ui.select({p: fmt.PRIORITY_LABEL[p] for p in db.PRIORITIES}, label='Priority',
                                      value=t['priority'], on_change=lambda e: self._save_choice(priority=e.value)) \
                .props('dense outlined rounded options-dense')
            with self.priority.add_slot('prepend'):
                self.priority_icon = ui.icon(fmt.PRIORITY_ICON[t['priority']], size='16px',
                                             color=fmt.PRIORITY_COLOR[t['priority']])
            self.assignee = ui.select({0: 'Unassigned'} | {u.id: u.name for u in db.users()}, label='Assignee',
                                      value=t['assignee_id'] or 0,
                                      on_change=lambda e: self._save_choice(assignee_id=e.value or None)) \
                .props('dense outlined rounded options-dense')
        self.subject = ui.input('Subject', value=t['subject'], validation={SUBJECT_ERROR: subject_ok}) \
            .without_auto_validation().props('outlined dense').classes('w-full')
        counter(self.subject, 120, trim=True)
        self.subject.on('keydown.enter', self.save_subject).on('blur', self.save_subject)
        self.email = ui.input('Contact email', value=t['contact_email'], validation={EMAIL_ERROR: email_ok}) \
            .without_auto_validation().props('outlined dense type=email').classes('w-full')
        self.email.on('blur', self.save_email).on('keydown.enter', self.save_email)
        for field in (self.subject, self.email):  # once an error shows, re-check while the user fixes it
            field.on_value_change(lambda e: e.sender.validate() if e.sender.error else None)

    def _build_attachments(self) -> None:
        files = db.attachments(self.tid)
        if not files:
            return
        with ui.column().classes('w-full gap-1'):
            ui.label('Attachments').classes('text-xs font-semibold uppercase tracking-wide text-grey-6')
            with ui.row().classes('gap-2'):
                for f in files:
                    with ui.row().classes('items-center gap-1.5 rounded-md border border-neutral-200 '
                                          'dark:border-neutral-700 px-2 py-1 text-sm'):
                        ui.icon('attach_file', size='16px').classes('text-grey-6')
                        ui.link(f['filename'], f'/attachments/{f["id"]}') \
                            .props(f'download="{f["filename"]}"').classes('no-underline text-primary')
                        ui.label(fmt.size(f['size'])).classes('text-xs text-grey-6')

    @ui.refreshable_method
    def timeline(self) -> None:
        names = {u.id: u.name for u in db.users()}
        for item in db.timeline(self.tid):
            when = fmt.relative(item['at'])
            if item['kind'] == 'event':
                field = fmt.FIELD_LABEL.get(item['field'], item['field'])
                old = fmt.event_value(item['field'], item['old'], names)
                new = fmt.event_value(item['field'], item['new'], names)
                with ui.row().classes('w-full items-center no-wrap gap-2 pl-1.5 text-xs text-grey-7 '
                                      'dark:text-grey-5'):
                    ui.icon(EVENT_ICON.get(item['field'], 'edit'), size='16px').classes('shrink-0')
                    ui.label(f'{item["author"]} changed {field} from {old} to {new}').classes('min-w-0')
                    ui.label(f'· {when}').classes('shrink-0').props(f'title="{fmt.exact(item["at"])}"')
                continue
            customer = item['kind'] == 'description'
            with ui.row().classes('w-full no-wrap items-start gap-3'):
                if customer:
                    avatar(item['author'], None, color='blue-grey-2', text_color='blue-grey-9')
                else:
                    avatar(item['author'], item['user_id'])
                with ui.column().classes('flex-1 min-w-0 gap-1'):
                    with ui.row().classes('items-baseline gap-2'):
                        ui.label(item['author']).classes('text-sm font-medium')
                        if customer:
                            ui.label('Customer').classes('text-[11px] px-1.5 rounded bg-blue-grey-1 '
                                                         'text-blue-grey-8 dark:bg-white/10 dark:text-grey-4')
                        ui.label(when).classes('text-xs text-grey-6').props(f'title="{fmt.exact(item["at"])}"')
                    ui.label(item['body']).classes('bubble w-full px-3 py-2 text-sm whitespace-pre-wrap break-words')

    def _update_meta(self) -> None:
        t = self.ticket
        self.meta.set_text(f'{t["customer"]} · {t["company"]} · opened {fmt.relative(t["created_at"])}')

    # ── saving ──

    def _flash_saved(self) -> None:
        self.saved.set_visibility(True)
        if getattr(self, '_saved_timer', None):
            self._saved_timer.cancel()
        with self.root:
            self._saved_timer = ui.timer(3.0, lambda: self.saved.set_visibility(False), once=True)

    def _save(self, **changes) -> None:
        changed = db.update_ticket(self.tid, self.me.id, **changes)
        if changed:
            self.server.update(changes)
            self._flash_saved()
            live.changed(self.tid)
        elif db.ticket(self.tid) is None:
            ui.notify('This ticket no longer exists', type='warning')

    def _save_choice(self, **changes) -> None:
        if self._syncing:
            return
        self._update_icons()
        self._save(**changes)

    def save_subject(self) -> None:
        if self.subject.validate():
            value = self.subject.value.strip()
            if value != self.server['subject']:
                self._save(subject=value)

    def save_email(self) -> None:
        if self.email.validate():
            value = self.email.value.strip()
            if value != self.server['contact_email']:
                self._save(contact_email=value)

    def _update_icons(self) -> None:
        self.status_dot.props(f'color={fmt.STATUS_COLOR[self.status.value]}')
        self.priority_icon.set_name(fmt.PRIORITY_ICON[self.priority.value])
        self.priority_icon.props(f'color={fmt.PRIORITY_COLOR[self.priority.value]}')

    def send(self) -> None:
        body = (self.reply.value or '').strip()
        if not body or not self.reply.validate():
            return
        if db.add_comment(self.tid, self.me.id, body):
            self.reply.set_value('')
            live.changed(self.tid)
            with self.root:
                ui.timer(0.1, lambda: self.scroller.scroll_to(percent=1.0), once=True)
        else:
            ui.notify('This ticket no longer exists', type='warning')

    # ── live updates from other users ──

    def refresh_live(self, ids: list[int] | None) -> None:
        if self.ticket is None or (ids and self.tid not in ids):
            return
        t = db.ticket(self.tid)
        if t is None:
            self.root.clear()
            with self.root:
                self._build_not_found()
                self.not_found.set_text('This ticket was deleted')
            return
        self.ticket = t
        self._syncing = True
        try:
            for name, control in (('status', self.status), ('priority', self.priority),
                                  ('assignee_id', self.assignee), ('subject', self.subject),
                                  ('contact_email', self.email)):
                if t[name] == self.server[name]:
                    continue
                editing = control in (self.subject, self.email) and \
                    (control.value or '').strip() != (self.server[name] or '')
                if not editing:  # never overwrite text the user is still typing
                    control.set_value(t[name] or 0 if name == 'assignee_id' else t[name])
                self.server[name] = t[name]
            self._update_icons()
        finally:
            self._syncing = False
        self.heading.set_text(f'#{t["id"]} {t["subject"]}')
        self._update_meta()
        self.timeline.refresh()

    # ── close and delete ──

    def close(self) -> None:
        query = self.shell.query
        ui.navigate.to(self.base + (f'?{query}' if query else ''))

    def delete(self) -> None:
        try:
            deleted = db.delete_ticket(self.tid, self.me)
        except PermissionError:
            ui.notify('Only admins can delete tickets', type='negative')
            return
        if not deleted:
            ui.notify('This ticket no longer exists', type='warning')
            return
        ui.notification(f'Ticket #{self.tid} deleted', timeout=8, icon='delete_outline', close_button=False,
                        actions=[{'label': 'Undo', 'color': 'yellow-4', 'noCaps': True,
                                  ':handler': f'() => emitEvent("undo-delete", {self.tid})'}])
        self.close()
        live.changed(self.tid)
