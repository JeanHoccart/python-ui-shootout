"""The ticket panel (SPEC section 6): open beside the list, edited inline.

The open ticket is ``View().ticket`` — in the URL, so a link reopens it.
Every field saves by itself; the zone is broadcast on ``Rev``, so another
user's edit reaches an open panel, while what is being typed lives in a
``ClientState`` and survives that re-render.
"""

from __future__ import annotations

import secrets
import time
from functools import partial
from urllib.parse import quote, urlencode

from bretzel import refreshable, ui
from bretzel.state import ClientExpression
from fastapi import APIRouter
from starlette.responses import Response

from helpdesk.core import db
from helpdesk.core.domain import (
    PILL,
    PRIORITIES,
    PRIORITY_PILL,
    REPLY_MAX,
    STATUS_PILL,
    STATUSES,
    SUBJECT_MAX,
    email_error,
    label,
    subject_error,
    view_path,
)
from helpdesk.features.session import is_admin, me
from helpdesk.features.state import FieldDraft, PanelState, ReplyDraft, Rev, Toast, View, bump
from helpdesk.features.widgets import avatar, when

#: Deleted tickets, kept whole until Undo (process memory: the database
#: must not contain the ticket while it is deleted).
UNDO: dict[str, tuple[float, db.Snapshot]] = {}
UNDO_SECONDS = 600

FIELD_LABEL = {"subject": "subject", "status": "status", "priority": "priority",
               "assignee_id": "assignee", "contact_email": "contact email"}


def ticket_href(tid: int) -> str:
    """The address of the current screen with this ticket open — what a
    middle-click on a subject opens in a new tab."""
    v = View()
    path = "/board" if v.page == "board" else view_path(v.view)
    params = {"q": v.q, "status": v.status, "priority": v.priority, "assignee": v.assignee,
              "sort": "" if v.sort == "newest" else v.sort}
    return f"{path}?{urlencode({**{k: p for k, p in params.items() if p}, 'ticket': tid})}"


# ── handlers ──────────────────────────────────────────────────────────────

def open_ticket(tid: int) -> None:
    View().ticket = tid
    panel = PanelState()
    panel.subject_error = panel.email_error = ""
    panel.saved = False


def close_panel() -> None:
    View().ticket = 0


def _save(**changes: object) -> None:
    if db.update_ticket(View().ticket, me()["id"], **changes):
        bump()
    PanelState().saved = True


def save_subject() -> None:
    subject = FieldDraft().subject.strip()
    panel = PanelState()
    panel.subject_error = subject_error(subject)
    if not panel.subject_error:
        _save(subject=subject)


def save_email() -> None:
    email = FieldDraft().email.strip()
    panel = PanelState()
    panel.email_error = email_error(email)
    if not panel.email_error:
        _save(contact_email=email)


def save_status(status: str = "") -> None:
    if status in STATUSES:
        _save(status=status)


def save_priority(priority: str = "") -> None:
    if priority in PRIORITIES:
        _save(priority=priority)


def save_assignee(assignee: str = "") -> None:
    ids = {str(u["id"]) for u in db.users()}
    if assignee == "none" or assignee in ids:
        _save(assignee_id=None if assignee == "none" else int(assignee))


def send_reply() -> None:
    draft = ReplyDraft()
    text = draft.text.strip()
    if not text or len(text) > REPLY_MAX or not View().ticket:
        return
    db.add_comment(View().ticket, me()["id"], text)
    draft.text = ""
    bump()


def delete_ticket() -> None:
    if not is_admin():
        return
    tid = View().ticket
    snap = db.delete_ticket(tid)
    if snap is None:
        return
    now = time.monotonic()
    for key in [k for k, (at, _) in UNDO.items() if now - at > UNDO_SECONDS]:
        del UNDO[key]
    token = secrets.token_urlsafe(12)
    UNDO[token] = (now, snap)
    View().ticket = 0
    toast = Toast()
    toast.message, toast.token = f"Ticket #{tid} deleted", token
    bump()


def undo_delete(token: str) -> None:
    entry = UNDO.pop(token, None)
    Toast().message = Toast().token = ""
    if entry is None:
        return
    db.restore(entry[1])
    bump()
    ui.notification(f"Ticket #{entry[1].ticket['id']} restored", color="success")


def dismiss_toast() -> None:
    Toast().message = Toast().token = ""


#: Raw routes for files. ``@download`` is Bretzel's routable for a file,
#: but it passes no path parameter to its function, so an attachment id
#: cannot reach it; the app's login middleware still guards these.
router = APIRouter()


@router.get("/attachments/{aid}")
def attachment_file(aid: int) -> Response:
    att = db.attachment(aid)
    if att is None:
        return Response("Not found", status_code=404)
    name = quote(att["filename"])
    return Response(att["data"], media_type=att["content_type"], headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


# ── rendering ─────────────────────────────────────────────────────────────

def _display(field: str, raw: str, names: dict[str, str]) -> str:
    if raw == "":
        return "—"
    if field in ("status", "priority"):
        return label(raw)
    if field == "assignee_id":
        return names.get(raw, raw)
    return raw


def _seed_drafts(t: dict) -> None:
    """Copy the server's subject and email into the drafts — only when they
    changed, so a broadcast re-render never rewrites what is being typed."""
    panel = PanelState()
    seen = f"{t['id']}\x1f{t['subject']}\x1f{t['contact_email']}"
    if panel.seeded != seen:
        draft = FieldDraft()
        draft.subject, draft.email = t["subject"], t["contact_email"]
        panel.seeded = seen


def _counter(binding: object, limit: int) -> None:
    length = ClientExpression(f"(({binding.binding_path()}) || '').trim().length")
    ui.text(length + f"/{limit}", size="xs", color="muted", classes="tabular-nums")


def _fields(t: dict) -> None:
    panel, draft = PanelState(), FieldDraft()
    users = db.users()
    with ui.form(on_submit=save_subject):
        with ui.form_field(label="Subject", error=panel.subject_error or None):
            ui.input(value=draft.subject, on_blur=save_subject, size="sm")
        with ui.hstack(justify="end"):
            _counter(draft.subject, SUBJECT_MAX)
    with ui.grid(cols={"base": 1, "sm": 3}, gap="sm"):
        with ui.form_field(label="Status"):
            ui.select(name="status", value=t["status"], size="sm", on_change=save_status,
                      options=[(s, label(s)) for s in STATUSES],
                      slots={"trigger": f"{PILL} {STATUS_PILL[t['status']]}"})
        with ui.form_field(label="Priority"):
            ui.select(name="priority", value=t["priority"], size="sm", on_change=save_priority,
                      options=[(p, label(p)) for p in PRIORITIES],
                      slots={"trigger": f"{PILL} {PRIORITY_PILL[t['priority']]}"})
        with ui.form_field(label="Assignee"):
            ui.select(name="assignee", size="sm", on_change=save_assignee,
                      slots={"trigger": PILL},
                      value=str(t["assignee_id"]) if t["assignee_id"] else "none",
                      options=[("none", "Unassigned"),
                               *[(str(u["id"]), u["display_name"]) for u in users]])
    with ui.form(on_submit=save_email):
        with ui.form_field(label="Contact email", error=panel.email_error or None):
            ui.input(value=draft.email, type="email", on_blur=save_email, size="sm",
                     icon_left="mail")


def _message(name: str, user_id: int | None, at: str, body: str, *, customer: bool = False):
    with ui.hstack(gap="sm", align="start"):
        if customer:
            ui.avatar(name=name, size="sm", color="gray")
        else:
            avatar(name, user_id, size="sm")
        with ui.card(padding="sm", classes="flex-1 min-w-0 " + ("bg-text/3" if customer else "")):
            with ui.hstack(gap="sm", align="center", wrap=True):
                ui.text(name, size="sm", weight="semibold")
                if customer:
                    ui.badge("Customer", size="xs", variant="soft", color="gray")
                when(at, size="xs")
            ui.text(body, size="sm", classes="whitespace-pre-wrap break-words")


def _conversation(t: dict) -> None:
    names = {str(u["id"]): u["display_name"] for u in db.users()}
    with ui.vstack(gap="sm"):
        ui.heading("Conversation", level=3, size="sm")
        _message(t["customer"], None, t["created_at"], t["description"], customer=True)
        for item in ui.each(db.timeline(t["id"]), key=lambda e: f"{e['kind']}{e['id']}"):
            if item["kind"] == "comment":
                _message(item["name"], item["user_id"], item["at"], item["body"])
                continue
            field = item["field"]
            with ui.hstack(gap="sm", align="center", classes="pl-2"):
                ui.icon("history", size="xs", color="muted")
                ui.text(f"{item['name']} changed {FIELD_LABEL.get(field, field)} from "
                        f"{_display(field, item['old'], names)} to "
                        f"{_display(field, item['new'], names)}", size="xs", color="muted")
                when(item["at"], size="xs")


def _reply() -> None:
    draft = ReplyDraft()
    submit = ("if (($event.ctrlKey || $event.metaKey) && $event.key === 'Enter') "
              "{ $event.preventDefault(); $el.closest('form').requestSubmit(); }")
    with ui.form(on_submit=send_reply), ui.vstack(gap="xs"):
        with ui.form_field(label="Reply"):
            ui.textarea(value=draft.text, rows=3, maxlength=REPLY_MAX, size="sm",
                        placeholder="Write a reply… (Ctrl+Enter to send)", on_keydown=submit)
        with ui.hstack(justify="between", align="center"):
            _counter(draft.text, REPLY_MAX)
            ui.button("Send", type="submit", color="primary", size="sm", icon_left="send")


def _attachments(tid: int) -> None:
    files = db.attachments(tid)
    if not files:
        return
    with ui.vstack(gap="xs"):
        ui.heading("Attachments", level=3, size="sm")
        for f in files:
            with ui.hstack(gap="sm", align="center"):
                ui.icon("paperclip", size="xs", color="muted")
                ui.link(f["filename"], href=f"/attachments/{f['id']}", download=True)
                ui.text(f"{max(1, f['size'] // 1024):,} KB", size="xs", color="muted")


@refreshable
def ticket_panel() -> None:
    Rev().n  # every write bumps it: this zone follows the database
    view = View()
    if not view.ticket:
        return
    t = db.ticket(view.ticket)
    with ui.vstack(tag="aside", gap="md", attrs={"aria-label": "Ticket"},
                   classes="max-md:fixed max-md:inset-0 max-md:z-30 md:sticky md:top-14 "
                           "md:h-[calc(100dvh-3.5rem)] w-full md:w-[30rem] shrink-0 "
                           "border-l border-text/10 bg-background p-4 md:p-5 overflow-y-auto"):
        with ui.hstack(justify="between", align="start", gap="sm"):
            if t is None:
                ui.heading("Ticket", level=2, size="lg")
            else:
                ui.heading(f"#{t['id']} {t['subject']}", level=2, size="lg",
                           classes="break-words min-w-0")
            ui.icon_button("x", variant="ghost", size="sm", on_click=close_panel,
                           attrs={"aria-label": "Close panel"}, tooltip="Close (Esc)")
        if t is None:
            ui.empty_state(title="Ticket not found", icon="file-question",
                           description="It may have been deleted. Pick another ticket.")
            return
        _seed_drafts(t)
        with ui.hstack(gap="sm", align="center", wrap=True):
            ui.icon("building-2", size="sm", color="muted")
            ui.text(f"{t['customer']} · {t['company']}", size="sm", color="muted")
            when(t["created_at"], size="sm")
            ui.spacer()
            with ui.hstack(gap="xs", align="center", attrs={"role": "status"}):
                if PanelState().saved:
                    ui.icon("check", size="xs", color="success")
                    ui.text("Saved", size="xs", color="success")
        _fields(t)
        _attachments(t["id"])
        ui.divider()
        _conversation(t)
        _reply()
        if is_admin():
            ui.divider()
            with ui.hstack(justify="end"):
                ui.button("Delete ticket", variant="ghost", color="error", size="sm",
                          icon_left="trash-2", on_click=delete_ticket)


@refreshable
def undo_toast() -> None:
    toast = Toast()
    if not toast.message:
        return
    with ui.card(padding="sm", attrs={"role": "status"},
                 classes="fixed bottom-4 right-4 left-auto z-50 w-auto! "
                         "max-w-[calc(100vw-2rem)] shadow-lg"):
        with ui.hstack(gap="md", align="center"):
            ui.icon("trash-2", size="sm", color="error")
            ui.text(toast.message, size="sm", weight="medium")
            ui.button("Undo", size="sm", variant="soft", color="primary", icon_left="undo-2",
                      on_click=partial(undo_delete, toast.token))
            ui.icon_button("x", variant="ghost", size="xs", on_click=dismiss_toast,
                           attrs={"aria-label": "Dismiss"})
        ui.interval(on_tick=dismiss_toast, seconds=10)
