"""The New ticket dialog (SPEC 7): customer type-ahead, drop zone, validation."""

from __future__ import annotations

from fasthtml.common import *
from starlette.datastructures import UploadFile

from . import db
from .live import hub
from .panel import EMAIL_ERROR, SUBJECT_ERROR, Panel
from .tickets import current_state
from .ui import Icon, OobToast, PRIORITY_LABEL

ar = APIRouter()

MAX_FILE = 5 * 1024 * 1024
TOO_LARGE = "File is too large (max 5 MB)"


def Err(name: str, errors: dict):
    return Small(errors.get(name, ""), id=f"n-{name}-error", cls="error", aria_live="polite")


def CustomerField(cust=None, typed: str = "", errors: dict | None = None):
    """An ARIA combobox; the options come from the server as the user types."""
    return Div(Label("Customer", fr="n-customer"),
               Input(id="n-customer", name="customer_name", value=cust["name"] if cust else typed,
                     role="combobox", aria_autocomplete="list", aria_controls="n-customer-options",
                     aria_expanded="false", autocomplete="off", placeholder="Type a name…",
                     hx_get="/customers/options", hx_trigger="input changed delay:150ms, focus",
                     hx_target="#n-customer-options", aria_invalid="true" if (errors or {}).get("customer") else None),
               Hidden(name="customer_id", value=cust["id"] if cust else "", id="n-customer-id"),
               Div(id="n-customer-options", role="listbox", aria_label="Customers", cls="options"),
               Err("customer", errors or {}),
               id="n-customer-field", cls="field combobox")


def EmailField(value: str = "", errors: dict | None = None):
    return Div(Label("Contact email", fr="n-email"),
               Input(id="n-email", name="contact_email", type="email", value=value, autocomplete="off",
                     placeholder="name@company.example",
                     aria_invalid="true" if (errors or {}).get("contact_email") else None),
               Err("contact_email", errors or {}),
               id="n-email-field", cls="field")


def NewTicketForm(v: dict | None = None, errors: dict | None = None, cust=None):
    v, errors = v or {}, errors or {}
    subject = v.get("subject", "")
    return Form(
        Div(Label("Subject", fr="n-subject"),
            Input(id="n-subject", name="subject", value=subject, autofocus=True, autocomplete="off",
                  placeholder="Short summary of the problem", data_counter="n-subject-count", data_max=120,
                  aria_invalid="true" if errors.get("subject") else None),
            Div(Err("subject", errors), Small(f"{len(subject.strip())}/120", id="n-subject-count", cls="counter"),
                cls="field-foot"),
            cls="field"),
        Div(Label("Description", fr="n-description"),
            Textarea(v.get("description", ""), id="n-description", name="description", rows=3,
                     placeholder="What happened? What has been tried?"), cls="field"),
        Div(CustomerField(cust, v.get("customer_name", ""), errors), EmailField(v.get("contact_email", ""), errors),
            cls="grid"),
        Div(Label("Priority", fr="n-priority"),
            Select(*[Option(t, value=p, selected=p == v.get("priority", "normal")) for p, t in PRIORITY_LABEL.items()],
                   id="n-priority", name="priority"),
            cls="field narrow"),
        Div(Span("Attachments", cls="label", id="n-files-label"),
            Label(Icon("cloud-upload", cls="big"),
                  Span(Strong("Drop files here"), " or ", Span("browse", cls="link")),
                  Small("Several files, up to 5 MB each", cls="muted"),
                  Input(type="file", id="n-files", name="files", multiple=True, aria_labelledby="n-files-label"),
                  fr="n-files", cls="dropzone"),
            Ul(id="n-file-list", cls="file-list"),
            Err("files", errors),
            cls="field"),
        id="new-form", hx_post="/tickets/new", hx_encoding="multipart/form-data", hx_target="#panel",
        hx_swap="outerHTML", hx_indicator="#new-submit", hx_disinherit="*", novalidate=True)


def NewTicketDialog():
    return Dialog(
        Article(
            Header(Button(aria_label="Close", rel="prev", type="button", onclick="this.closest('dialog').close()"),
                   H2(Icon("plus"), "New ticket", id="new-title")),
            NewTicketForm(),
            Footer(Button("Cancel", type="button", cls="secondary", onclick="this.closest('dialog').close()"),
                   Button("Create ticket", type="submit", form="new-form", id="new-submit"))),
        id="new-dialog", aria_labelledby="new-title", data_modal=True, onclose="this.remove()")


@ar("/tickets/new")
def get():
    return NewTicketDialog()


@ar("/customers/options")
def get(customer_name: str = ""):
    matches = db.customers(customer_name)
    if not matches:
        return P("No customer matches", cls="muted no-match")
    return tuple(Button(Span(c["name"]), Small(c["company"], cls="muted"), type="button", role="option",
                        aria_label=c["name"], hx_get=f"/customers/{c['id']}/pick", hx_target="#n-customer-field",
                        hx_swap="outerHTML", cls="option")
                 for c in matches)


@ar("/customers/{cid}/pick")
def get(cid: int):
    c = db.customer(cid)
    email = EmailField(c["email"] if c else "")
    email.attrs["hx-swap-oob"] = "true"
    return CustomerField(c), email


@ar("/tickets/new")
async def post(req, auth):
    form = await req.form()
    v = {k: (form.get(k) or "").strip() for k in ("subject", "description", "customer_name", "contact_email",
                                                   "priority", "customer_id")}
    files = [f for f in form.getlist("files") if isinstance(f, UploadFile) and f.filename]
    errors = {}
    if not 3 <= len(v["subject"]) <= 120:
        errors["subject"] = SUBJECT_ERROR
    cust = db.customer(int(v["customer_id"])) if v["customer_id"].isdigit() else None
    if cust is None:
        errors["customer"] = "Choose a customer from the list"
    if not db.EMAIL_RE.match(v["contact_email"]):
        errors["contact_email"] = EMAIL_ERROR
    if v["priority"] not in db.PRIORITIES:
        v["priority"] = "normal"
    big = [f.filename for f in files if (f.size or 0) > MAX_FILE]
    if big:
        errors["files"] = f"{', '.join(big)}: {TOO_LARGE}"
    if errors:
        return (NewTicketForm(v, errors, cust),
                HtmxResponseHeaders(retarget="#new-form", reswap="outerHTML"))
    blobs = [(f.filename, f.content_type or "application/octet-stream", await f.read()) for f in files]
    tid = db.create_ticket(v["subject"], v["description"], cust["id"], v["contact_email"], v["priority"], blobs)
    hub.publish(tid)
    state = current_state(req)
    return (Panel(db.ticket(tid), auth), Div(id="modal", hx_swap_oob="true"), OobToast("Ticket created"),
            HtmxResponseHeaders(push_url=state.url(ticket=tid)))
