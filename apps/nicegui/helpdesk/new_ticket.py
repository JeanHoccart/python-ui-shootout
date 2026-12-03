"""The "New ticket" dialog."""

from __future__ import annotations

import asyncio

from nicegui import events, ui

from . import db, live
from .panel import EMAIL_ERROR, SUBJECT_ERROR, counter, email_ok, subject_ok
from .theme import Heading

MAX_FILE = 5 * 1024 * 1024
TOO_LARGE = 'File is too large (max 5 MB)'


class NewTicketDialog:

    def __init__(self, shell) -> None:
        self.shell = shell
        self.files: list[tuple[str, str, bytes]] = []
        self.expected_files = 0
        customers = db.customers()
        self.customer_email = {c['id']: c['email'] for c in customers}

        with ui.dialog().props('aria-label="New ticket"') as self.dialog, \
                ui.card().classes('w-[560px] max-w-full p-0 gap-0'):
            with ui.row().classes('w-full items-center px-5 pt-4 pb-2'):
                Heading('New ticket', 2).classes('text-lg font-semibold')
                ui.space()
                ui.button(icon='close', on_click=self.dialog.close).props('flat round dense aria-label=Cancel')
            with ui.column().classes('w-full gap-3 px-5 py-2'):
                self.subject = ui.input('Subject', validation={SUBJECT_ERROR: subject_ok}) \
                    .without_auto_validation().props('outlined dense autofocus').classes('w-full')
                counter(self.subject, 120, trim=True)
                self.description = ui.textarea('Description').props('outlined dense autogrow rows=3') \
                    .classes('w-full')
                with ui.row().classes('w-full gap-3 no-wrap max-sm:flex-wrap'):
                    self.customer = ui.select({c['id']: c['name'] for c in customers}, label='Customer',
                                              with_input=True, on_change=self.on_customer,
                                              validation={'Choose a customer': lambda v: v is not None}) \
                        .without_auto_validation().props('outlined dense options-dense hide-bottom-space') \
                        .classes('flex-1 min-w-48')
                    self.priority = ui.select({p: p.capitalize() for p in reversed(db.PRIORITIES)},
                                              label='Priority', value='normal') \
                        .props('outlined dense options-dense hide-bottom-space').classes('w-36 max-sm:w-full')
                self.email = ui.input('Contact email', validation={EMAIL_ERROR: email_ok}) \
                    .without_auto_validation().props('outlined dense type=email hide-bottom-space').classes('w-full')
                for field in (self.subject, self.email, self.customer):
                    field.on_value_change(lambda e: e.sender.validate() if e.sender.error else None)
                with ui.column().classes('w-full gap-1'):
                    ui.label('Attachments').classes('text-sm font-medium')
                    self.upload = ui.upload(multiple=True, auto_upload=True, max_file_size=MAX_FILE,
                                            on_upload=self.on_upload, on_rejected=self.on_rejected) \
                        .props('flat bordered no-thumbnails').classes('drop-zone w-full')
                    self.upload.add_slot('header', '''
                        <div class="row no-wrap items-center q-pa-sm q-gutter-sm">
                          <q-icon name="cloud_upload" size="24px" class="text-grey-6" />
                          <div class="col">
                            <div class="text-body2">Drop files here, or browse</div>
                            <div class="text-caption text-grey-6">Several files allowed, up to 5 MB each</div>
                          </div>
                          <q-spinner v-if="props.isUploading" size="20px" />
                          <q-btn v-if="props.canAddFiles" type="a" icon="add" label="Browse" no-caps outline
                                 dense class="q-px-sm"><q-uploader-add-trigger /></q-btn>
                        </div>''')
                    self.upload.on('added', self.on_added, js_handler='(files) => emit(files.length)')
                    with ui.row().classes('items-center gap-1 text-negative text-sm') \
                            .props('role=alert') as self.file_error:
                        ui.icon('error_outline', size='18px')
                        ui.label(TOO_LARGE)
                        ui.button('Dismiss', on_click=lambda: self.file_error.set_visibility(False)) \
                            .props('flat dense no-caps size=sm')
                    self.file_error.set_visibility(False)
            with ui.row().classes('w-full justify-end gap-2 px-5 pt-2 pb-4'):
                ui.button('Cancel', on_click=self.dialog.close).props('flat no-caps')
                self.create_button = ui.button('Create ticket', icon='check', on_click=self.create) \
                    .props('unelevated no-caps')

    def open(self) -> None:
        for field in (self.subject, self.description, self.email):
            field.set_value('')
        self.customer.set_value(None)
        self.priority.set_value('normal')
        for field in (self.subject, self.email, self.customer):
            field.error = None
        self.files, self.expected_files = [], 0
        self.file_error.set_visibility(False)
        self.upload.reset()
        self.dialog.open()

    def on_customer(self, e: events.ValueChangeEventArguments) -> None:
        if e.value is not None:
            self.email.set_value(self.customer_email.get(e.value, ''))
            self.email.error = None

    def on_added(self, e: events.GenericEventArguments) -> None:
        count = e.args[0] if isinstance(e.args, list) else e.args
        self.expected_files += int(count or 0)
        self.file_error.set_visibility(False)

    async def on_upload(self, e: events.UploadEventArguments) -> None:
        data = await e.file.read()
        if len(data) > MAX_FILE:  # the browser already checks; never trust it alone
            self.file_error.set_visibility(True)
        else:
            self.files.append((e.file.name, e.file.content_type or 'application/octet-stream', data))
        self.expected_files = max(self.expected_files, len(self.files))

    def on_rejected(self) -> None:
        self.file_error.set_visibility(True)

    async def create(self) -> None:
        valid = [field.validate() for field in (self.subject, self.customer, self.email)]
        if not all(valid) or self.file_error.visible:
            return
        self.create_button.props('loading')
        try:
            for _ in range(200):  # wait for files still being uploaded (at most 10 s)
                if len(self.files) >= self.expected_files:
                    break
                await asyncio.sleep(0.05)
            tid = db.create_ticket(subject=self.subject.value.strip(), description=(self.description.value or '').strip(),
                                   customer_id=self.customer.value, contact_email=self.email.value.strip(),
                                   priority=self.priority.value, files=self.files)
        finally:
            self.create_button.props(remove='loading')
        self.dialog.close()
        ui.notify('Ticket created', type='positive')
        live.changed(tid)
        base = self.shell.path.split('/')[1] if self.shell.path.startswith('/board') else 'tickets'
        query = self.shell.query
        ui.navigate.to(f'/{base}/{tid}' + (f'?{query}' if query else ''))
