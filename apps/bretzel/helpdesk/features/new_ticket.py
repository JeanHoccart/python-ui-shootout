"""The New ticket dialog (SPEC section 7).

Opening and closing is client state (:class:`NewUI`): no round trip to
show a dialog. What is typed lives in :class:`NewDraft`; the server only
sees it on Create, validates it, and either answers with the errors or
creates the ticket and opens it in the panel.
"""

from __future__ import annotations

from typing import Any

from bretzel import redirect, refreshable, ui
from bretzel.state import ClientExpression, ClientState, PageState, field
from starlette.datastructures import UploadFile

from helpdesk.core import db
from helpdesk.core.domain import (
    FILE_ERROR,
    MAX_UPLOAD,
    PRIORITIES,
    SUBJECT_MAX,
    email_error,
    label,
    subject_error,
)
from helpdesk.features.state import NewDraft, PanelState, View, bump


class NewUI(ClientState):
    """Whether the dialog is open — purely visual, so browser-side."""

    open: bool = field(default=False)


class NewErrors(PageState):
    subject: str = field(default="")
    email: str = field(default="")
    customer: str = field(default="")
    files: str = field(default="")


def open_new_ticket() -> str:
    """The New ticket button's client action."""
    return NewUI().open.set(True)


def pick_customer(customer: str = "") -> None:
    """Choosing a customer pre-fills the contact email (still editable)."""
    match = next((c for c in db.customers() if str(c["id"]) == customer), None)
    if match:
        NewDraft().email = match["email"]
        NewErrors().customer = ""


def _uploads(raw: Any) -> list[UploadFile]:
    if raw is None or raw == "":
        return []
    items = raw if isinstance(raw, list) else [raw]
    return [f for f in items if isinstance(f, UploadFile) and f.filename]


def create_ticket(customer: str = "", priority: str = "normal", files: Any = None) -> None:
    draft, errors = NewDraft(), NewErrors()
    uploads = _uploads(files)
    blobs = [(f.filename, f.content_type or "application/octet-stream", f.file.read())
             for f in uploads]
    errors.subject = subject_error(draft.subject)
    errors.email = email_error(draft.email)
    errors.customer = "" if customer.isdigit() else "Choose a customer"
    errors.files = FILE_ERROR if any(len(b) > MAX_UPLOAD for _, _, b in blobs) else ""
    if errors.subject or errors.email or errors.customer or errors.files:
        return
    tid = db.create_ticket(
        subject=draft.subject.strip(), description=draft.description.strip(),
        customer_id=int(customer), contact_email=draft.email.strip(),
        priority=priority if priority in PRIORITIES else "normal", files=blobs)
    draft.subject = draft.description = draft.email = ""
    NewUI().open = False
    bump()
    ui.notification("Ticket created", color="success")
    view = View()
    if view.page in ("tickets", "board"):
        view.ticket = tid
        PanelState().saved = False
    else:
        redirect(f"/tickets?ticket={tid}")


def cancel() -> None:
    errors = NewErrors()
    errors.subject = errors.email = errors.customer = errors.files = ""


@refreshable
def new_ticket_form() -> None:
    draft, errors = NewDraft(), NewErrors()
    customers = db.customers()
    length = ClientExpression(f"(({draft.subject.binding_path()}) || '').trim().length")
    with ui.form(on_submit=create_ticket), ui.vstack(gap="md"):
        with ui.form_field(label="Subject", required=True, error=errors.subject or None):
            ui.input(value=draft.subject, placeholder="What is the problem?")
        with ui.hstack(justify="end", classes="-mt-3"):
            ui.text(length + f"/{SUBJECT_MAX}", size="xs", color="muted")
        with ui.form_field(label="Description"):
            ui.textarea(value=draft.description, rows=4,
                        placeholder="What happened, what was tried, who is affected")
        with ui.grid(cols={"base": 1, "sm": 2}, gap="md"):
            with ui.form_field(label="Customer", required=True, error=errors.customer or None):
                ui.combobox(name="customer", placeholder="Search customers…",
                            options=[(str(c["id"]), c["name"]) for c in customers],
                            on_change=pick_customer, empty_text="No customer matches")
            with ui.form_field(label="Contact email", required=True,
                               error=errors.email or None):
                ui.input(value=draft.email, type="email", icon_left="mail",
                         placeholder="name@company.com")
        with ui.form_field(label="Priority"):
            ui.select(name="priority", value="normal",
                      options=[(p, label(p)) for p in PRIORITIES])
        with ui.form_field(label="Attachments", hint="Several files, 5 MB each at most",
                           error=errors.files or None):
            ui.file_upload(name="files", multiple=True, display="chips")
        with ui.hstack(justify="end", gap="sm"):
            ui.button("Cancel", variant="ghost", on_click=[NewUI().open.set(False), cancel])
            ui.button("Create ticket", type="submit", color="primary", icon_left="plus")


def new_ticket_dialog() -> None:
    with ui.dialog(open=NewUI().open, title="New ticket", width="lg", on_close=cancel):
        new_ticket_form()
