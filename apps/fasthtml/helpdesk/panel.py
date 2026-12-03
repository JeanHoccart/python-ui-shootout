"""The ticket panel (SPEC 6): inline editing, conversation, reply, attachments, delete and undo."""

from __future__ import annotations

import secrets
import time
from urllib.parse import quote

from fasthtml.common import *
from starlette.responses import Response

from . import db
from .live import hub
from .tickets import current_state
from .ui import (Avatar, EmptyPanel, Icon, OobToast, PRIORITY_LABEL, RelTime, STATUS_LABEL, relative)

ar = APIRouter()

SUBJECT_ERROR = "Subject must be between 3 and 120 characters"
EMAIL_ERROR = "Enter a valid email address"
FIELD_LABEL = {"subject": "subject", "status": "status", "priority": "priority", "assignee_id": "assignee",
               "contact_email": "contact email"}


def oob(el):
    el.attrs["hx-swap-oob"] = "true"
    return el


# ── fields ────────────────────────────────────────────────────────────────

def TextField(tid: int, name: str, label: str, value: str, max_len: int | None = None, error: str = "",
              type: str = "text"):
    """A text box saved when the user leaves it or presses Enter."""
    fid = f"p-{name}"
    foot = [Small(error, id=f"{fid}-error", cls="error", aria_live="polite")]
    if max_len:
        foot.append(Small(f"{len(value.strip())}/{max_len}", id=f"{fid}-count", cls="counter"))
    return Div(Label(label, fr=fid),
               Input(id=fid, name=name, value=value, type=type, autocomplete="off",
                     data_counter=f"{fid}-count" if max_len else None, data_max=max_len,
                     aria_describedby=f"{fid}-error", aria_invalid="true" if error else None,
                     hx_post=f"/tickets/{tid}/field/{name}", hx_trigger="change, keydown[key=='Enter']",
                     hx_swap="none", hx_sync="this:queue last"),
               Div(*foot, cls="field-foot"),
               id=f"pf-{name}", cls="field", data_live_field=True)


def PillField(tid: int, name: str, label: str, value: str, choices: list[tuple[str, str]]):
    """A native select styled as a coloured pill; a choice is saved at once."""
    return Div(Label(label, fr=f"p-{name}"),
               Select(*[Option(text, value=v, selected=v == value) for v, text in choices],
                      id=f"p-{name}", name=name, cls="pill-select", data_value=value or "none",
                      onchange="this.dataset.value = this.value || 'none'",
                      hx_post=f"/tickets/{tid}/field/{name}", hx_trigger="change", hx_swap="none"),
               id=f"pf-{name}", cls="field pill-field", data_live_field=True)


def assignee_choices():
    return [("", "Unassigned")] + [(str(u["id"]), u["display_name"]) for u in db.users()]


def Fields(t):
    tid = t["id"]
    return (TextField(tid, "subject", "Subject", t["subject"], max_len=120),
            Div(PillField(tid, "status", "Status", t["status"], list(STATUS_LABEL.items())),
                PillField(tid, "priority", "Priority", t["priority"], list(PRIORITY_LABEL.items())),
                PillField(tid, "assignee", "Assignee", str(t["assignee_id"] or ""), assignee_choices()),
                cls="pill-row"),
            TextField(tid, "contact_email", "Contact email", t["contact_email"], type="email"))


def Heading(t):
    return H2(Span(f"#{t['id']}", cls="tid"), " ", t["subject"], id="panel-title")


def Meta(t):
    return P(Icon("user-round"), Strong(t["customer"]), Span(f" · {t['company']}", cls="muted"),
             Span(" · opened ", RelTime(t["created_at"]), " · updated ", RelTime(t["updated_at"]), cls="muted"),
             id="panel-meta", cls="panel-meta")


# ── conversation ──────────────────────────────────────────────────────────

def display(field: str, value: str, names: dict[int, str]) -> str:
    if value == "":
        return "—"
    if field in ("status", "priority"):
        return value.capitalize()
    if field == "assignee_id":
        return names.get(int(value), value) if value.isdigit() else value
    return value


def Message(author: str, at: str, body: str, kind: str):
    return Li(Avatar(author, "md"),
              Div(Div(Strong(author), Span("customer" if kind == "customer" else "", cls="role"), RelTime(at),
                      cls="msg-head"),
                  P(body, cls="msg-body"), cls="bubble"),
              cls=f"msg {kind}")


def Timeline(t):
    names = db.user_names()
    items = [Message(t["customer"], t["created_at"], t["description"] or "(no description)", "customer")]
    for i in db.timeline(t["id"]):
        if i["kind"] == "comment":
            items.append(Message(i["author"], i["at"], i["body"], "agent"))
        else:
            f = i["field"]
            text = (f"{i['author']} changed {FIELD_LABEL.get(f, f)} from {display(f, i['old_value'], names)}"
                    f" to {display(f, i['new_value'], names)}")
            items.append(Li(Icon("arrow-right-left"), Span(text, cls="event-text"), RelTime(i["at"]), cls="event"))
    return Ol(*items, id="timeline", cls="timeline")


def Attachments(tid: int):
    files = db.attachments(tid)
    if not files:
        return Div(id="attachments")
    return Div(H3("Attachments"),
               Ul(*[Li(A(Icon("paperclip"), f["filename"], href=f"/attachments/{f['id']}"),
                       Small(human_size(f["size"]), cls="muted")) for f in files]),
               id="attachments", cls="attachments")


def human_size(n: int) -> str:
    return f"{n} B" if n < 1024 else f"{n / 1024:.1f} KB" if n < 1024 ** 2 else f"{n / 1024 ** 2:.1f} MB"


def ReplyForm(tid: int):
    return Form(Label("Reply", fr="p-reply"),
                Textarea(id="p-reply", name="message", rows=3, required=True, maxlength=2000,
                         placeholder="Write a reply…  Ctrl+Enter to send", data_counter="p-reply-count",
                         data_max=2000),
                Div(Small("0/2000", id="p-reply-count", cls="counter"),
                    Button(Icon("send"), "Send", type="submit"), cls="reply-foot"),
                id="reply-form", cls="reply", hx_post=f"/tickets/{tid}/comments", hx_swap="none",
                hx_trigger="submit, keydown[(ctrlKey||metaKey)&&key=='Enter'] from:#p-reply",
                hx_on__after_request="if (event.detail.successful) this.reset()")


# ── the panel ─────────────────────────────────────────────────────────────

def CloseButton():
    return Button(Icon("x"), id="close-panel", aria_label="Close panel", title="Close (Esc)", type="button",
                  hx_get="/panel/close", hx_target="#panel", hx_swap="outerHTML", cls="icon-button secondary")


def Panel(t, user):
    tid = t["id"]
    delete = Div(Button(Icon("trash-2"), "Delete ticket", hx_post=f"/tickets/{tid}/delete", hx_target="#panel",
                        hx_swap="outerHTML", cls="outline danger small"),
                 cls="danger-zone") if user["role"] == "admin" else None
    return Aside(
        Header(Heading(t), CloseButton(), cls="panel-head"),
        Div(Meta(t),
            Div(*Fields(t), Span(id="save-status", role="status", cls="save-status"), cls="fields"),
            Attachments(tid),
            Section(H3("Conversation"), Timeline(t), cls="conversation", aria_label="Conversation"),
            ReplyForm(tid),
            delete,
            cls="panel-body"),
        Div(hx_get=f"/tickets/{tid}/live", hx_trigger=f"sse:ticket-{tid} delay:100ms", hx_swap="none",
            cls="live-listener"),
        id="panel", cls="panel", aria_labelledby="panel-title", data_ticket=tid)


def NotFound(tid=None):
    return Aside(Header(H2("Ticket not found", id="panel-title"), CloseButton(), cls="panel-head"),
                 Div(Icon("inbox", cls="big"),
                     P(f"Ticket #{tid} does not exist or was deleted." if tid else "This ticket does not exist."),
                     P("Pick another ticket from the list.", cls="muted"), cls="empty-state"),
                 id="panel", cls="panel", aria_labelledby="panel-title")


def panel_for(tid: int, user):
    t = db.ticket(tid)
    return Panel(t, user) if t else NotFound(tid)


def Saved():
    return Span(Icon("check"), Span("Saved"), id="save-status", role="status", cls="save-status shown",
                hx_swap_oob="true")


# ── routes ────────────────────────────────────────────────────────────────

@ar("/tickets/{tid}/panel")
def get(tid: int, auth):
    return panel_for(tid, auth)


@ar("/panel/close")
def get(req):
    state = current_state(req)
    return EmptyPanel(), HtmxResponseHeaders(push_url=state.url(ticket=None))


@ar("/tickets/{tid}/live")
def get(tid: int, auth):
    """Refresh what another user may have changed; the browser skips fields being edited."""
    t = db.ticket(tid)
    if t is None:
        return oob(NotFound(tid))
    return (oob(Heading(t)), oob(Meta(t)), *[oob(f) for f in _flat(Fields(t))], oob(Attachments(tid)),
            oob(Timeline(t)))


def _flat(fields):
    for f in fields:
        if "pill-row" in (f.attrs.get("class") or ""):
            yield from f.children
        else:
            yield f


@ar("/tickets/{tid}/field/{name}")
def post(tid: int, name: str, auth, data: dict):
    value = str(data.get(name, ""))
    if name == "subject":
        value = value.strip()
        if not 3 <= len(value) <= 120:
            return oob(Small(SUBJECT_ERROR, id="p-subject-error", cls="error", aria_live="polite"))
        changes = {"subject": value}
    elif name == "contact_email":
        value = value.strip()
        if not db.EMAIL_RE.match(value):
            return oob(Small(EMAIL_ERROR, id="p-contact_email-error", cls="error", aria_live="polite"))
        changes = {"contact_email": value}
    elif name == "status" and value in db.STATUSES:
        changes = {"status": value}
    elif name == "priority" and value in db.PRIORITIES:
        changes = {"priority": value}
    elif name == "assignee" and (value == "" or value.isdigit() and db.user(int(value))):
        changes = {"assignee_id": int(value) if value else None}
    else:
        return Response("Invalid value", status_code=400)
    changed = db.update_ticket(tid, auth["id"], **changes)
    if changed is None:
        return oob(NotFound(tid))
    if changed:
        hub.publish(tid)
    t = db.ticket(tid)
    error_id = {"subject": "p-subject-error", "contact_email": "p-contact_email-error"}.get(name)
    return (Saved(), oob(Heading(t)), oob(Meta(t)), oob(Timeline(t)),
            oob(Small(id=error_id, cls="error", aria_live="polite")) if error_id else None)


@ar("/tickets/{tid}/comments")
def post(tid: int, auth, message: str = ""):
    body = message.strip()[:2000]
    if not body:
        return Response(status_code=204)
    if not db.add_comment(tid, auth["id"], body):
        return oob(NotFound(tid))
    hub.publish(tid)
    t = db.ticket(tid)
    return oob(Timeline(t)), oob(Meta(t))


@ar("/attachments/{aid}")
def get(aid: int):
    a = db.attachment(aid)
    if a is None:
        return Response("Not found", status_code=404)
    return Response(a["data"], media_type=a["content_type"], headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(a['filename'])}"})


# ── delete and undo ───────────────────────────────────────────────────────

UNDO: dict[str, tuple[float, dict]] = {}
UNDO_SECONDS = 600


@ar("/tickets/{tid}/delete")
def post(tid: int, req, auth):
    if auth["role"] != "admin":
        return Response("Only admins can delete tickets", status_code=403)
    snap = db.delete_ticket(tid)
    if snap is None:
        return NotFound(tid)
    now = time.monotonic()
    for k in [k for k, (at, _) in UNDO.items() if now - at > UNDO_SECONDS]:
        del UNDO[k]
    token = secrets.token_urlsafe(12)
    UNDO[token] = (now, snap)
    hub.publish(tid)
    toast = OobToast(Span(f"Ticket #{tid} deleted"),
                     Button(Icon("undo-2"), "Undo", hx_post=f"/undo/{token}", hx_swap="none", type="button",
                            cls="small", hx_on__after_request="this.closest('.toast').remove()"),
                     kind="info", timeout=10)
    return (EmptyPanel(), Div(id="del-row", hx_swap_oob=f"delete:#row-{tid}"),
            Div(id="del-card", hx_swap_oob=f"delete:#card-{tid}"), toast,
            HtmxResponseHeaders(push_url=current_state(req).url(ticket=None)))


@ar("/undo/{token}")
def post(token: str, auth):
    entry = UNDO.pop(token, None)
    if entry is None:
        return OobToast("Nothing to undo any more", kind="info")
    snap = entry[1]
    tid = snap["tickets"][0]["id"]
    if not db.restore_ticket(snap):
        return OobToast(f"Ticket #{tid} could not be restored", kind="info")
    hub.publish(tid)
    return OobToast(f"Ticket #{tid} restored")
