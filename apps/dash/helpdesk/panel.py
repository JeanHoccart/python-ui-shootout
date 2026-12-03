"""The ticket panel: inline editing, conversation, reply, attachments, delete and undo.

The panel lives in the shell, beside the page, so it works over the list and
the board alike. Which ticket it shows comes from the URL (`?ticket=`).
Its controls are created once; callbacks only change their values, so a live
refresh never wipes what the user is typing.
"""

from __future__ import annotations

import re

import dash_mantine_components as dmc
from dash import Input, Output, State, callback, clientside_callback, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from . import db, fmt, urlstate
from .ui import avatar, icon, when

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SUBJECT_ERROR = "Subject must be between 3 and 120 characters"
EMAIL_ERROR = "Enter a valid email address"
PANEL_PAGES = ("/tickets", "/board")
FIELD_NAMES = {"assignee_id": "assignee", "contact_email": "contact email"}


def options(values: list[str]) -> list[dict]:
    return [{"value": v, "label": v.capitalize()} for v in values]


def assignee_options() -> list[dict]:
    return [{"value": "none", "label": "Unassigned"}] + [
        {"value": str(u["id"]), "label": u["display_name"]} for u in db.users()]


def pill_select(id_: str, label: str, data: list[dict]) -> dmc.Select:
    return dmc.Select(id=id_, label=label, data=data, allowDeselect=False, radius="xl", size="sm",
                      checkIconPosition="right", className="pill-select", comboboxProps={"shadow": "md"},
                      withCheckIcon=True)


def ticket_panel(user) -> html.Aside:
    form = dmc.Stack(
        gap="md",
        children=[
            dmc.TextInput(id="panel-subject", label="Subject", n_submit=0, n_blur=0,
                          inputWrapperOrder=["label", "input", "error", "description"],
                          description=html.Span("0/120", id="panel-subject-count")),
            html.Div(className="pill-row", children=[
                pill_select("panel-status", "Status", options(db.STATUSES)),
                pill_select("panel-priority", "Priority", options(db.PRIORITIES)),
                pill_select("panel-assignee", "Assignee", assignee_options()),
            ]),
            dmc.TextInput(id="panel-email", label="Contact email", n_blur=0, n_submit=0,
                          leftSection=icon("mail", 16)),
            html.Div(id="panel-meta"),
            html.Div(id="panel-attachments"),
            dmc.Divider(label="Conversation", labelPosition="left"),
            html.Div(id="panel-timeline"),
            dmc.Paper(withBorder=True, p="sm", radius="md", className="reply-box", children=[
                dmc.Textarea(id="panel-reply", label="Reply", placeholder="Write a reply…", autosize=True,
                             minRows=3, maxRows=10, inputProps={"maxLength": 2000}),
                dmc.Group(justify="space-between", mt="xs", children=[
                    dmc.Text([html.Span("0/2000", id="panel-reply-count"), " · Ctrl+Enter to send"],
                             size="xs", c="dimmed"),
                    dmc.Button("Send", id="panel-send", size="xs", leftSection=icon("send", 14)),
                ]),
            ]),
        ],
    )
    return html.Aside(
        id="panel",
        className="panel",
        hidden=True,
        **{"aria-labelledby": "panel-heading"},
        children=[
            html.Div(className="panel-header", children=[
                html.H2(id="panel-heading", className="panel-heading"),
                dmc.Group(gap=6, wrap="nowrap", children=[
                    html.Div(id="panel-saved", role="status", className="saved"),
                    # Agents never get the button; the callback also checks the role.
                    dmc.Button("Delete ticket", id="panel-delete", color="red", variant="subtle", size="xs",
                               leftSection=icon("trash", 14)) if user.is_admin else None,
                    dmc.ActionIcon(icon("x", 18), id="panel-close", variant="subtle", color="gray", size="lg",
                                   **{"aria-label": "Close panel"}),
                ]),
            ]),
            html.Div(className="panel-body", children=[
                html.Div(id="panel-notfound", hidden=True, className="panel-empty", children=[
                    icon("inbox-off", 40),
                    dmc.Text("Ticket not found", fw=600, size="lg"),
                    dmc.Text("It may have been deleted. Pick another ticket from the list.", c="dimmed",
                             size="sm"),
                ]),
                html.Div(form, id="panel-form"),
            ]),
            dcc.Store(id="panel-snapshot"),
        ],
    )


# ── rendering ────────────────────────────────────────────────────────────

def display_value(field: str, value: str) -> str:
    if value in (None, ""):
        return "—"
    if field in ("status", "priority"):
        return value.capitalize()
    if field == "assignee_id":
        user = db.user_by_id(int(value)) if str(value).isdigit() else None
        return user["display_name"] if user else value
    return value


def message(author: str, ts: str, body: str, customer: bool = False) -> html.Div:
    return html.Div(className="msg" + (" msg-customer" if customer else ""), children=[
        avatar(author, "md"),
        html.Div(className="msg-main", children=[
            dmc.Group(gap=8, children=[
                dmc.Text(author, fw=600, size="sm"),
                dmc.Badge("Customer", size="xs", variant="light", color="gray") if customer else None,
                dmc.Text(when(ts), size="xs", c="dimmed"),
            ]),
            dmc.Paper(dmc.Text(body, size="sm", className="msg-body"), p="sm", radius="md",
                      className="msg-bubble"),
        ]),
    ])


def timeline(t: dict) -> list:
    items = [(t["created_at"], 0, 0, message(t["customer"], t["created_at"], t["description"], True))]
    for c in t["comments"]:
        items.append((c["created_at"], 1, c["id"], message(c["author"], c["created_at"], c["body"])))
    for e in t["events"]:
        field = FIELD_NAMES.get(e["field"], e["field"])
        text = (f"{e['author']} changed {field} from {display_value(e['field'], e['old_value'])} "
                f"to {display_value(e['field'], e['new_value'])}")
        items.append((e["at"], 1, e["id"], html.Div(className="event", children=[
            html.Span(className="event-dot"), dmc.Text(text, size="xs", c="dimmed", className="event-text"),
            dmc.Text(when(e["at"]), size="xs", c="dimmed"),
        ])))
    items.sort(key=lambda i: i[:3])
    return [i[3] for i in items]


def attachments(t: dict):
    if not t["attachments"]:
        return None
    return dmc.Stack(gap=4, children=[
        dmc.Text("Attachments", size="sm", fw=500),
        *[html.A([icon("paperclip", 14), html.Span(a["filename"]),
                  html.Span(fmt.size(a["size"]), className="att-size")],
                 href=f"/attachments/{a['id']}", download=a["filename"], className="attachment")
          for a in t["attachments"]],
    ])


def meta(t: dict):
    return dmc.Group(gap="xs", className="panel-meta", children=[
        icon("building-store", 14), dmc.Text(f"{t['customer']} · {t['company']}", size="xs", c="dimmed"),
        dmc.Text("·", size="xs", c="dimmed"),
        dmc.Text(["Opened ", when(t["created_at"])], size="xs", c="dimmed"),
        dmc.Text("·", size="xs", c="dimmed"),
        dmc.Text(["Updated ", when(t["updated_at"])], size="xs", c="dimmed"),
    ])


def heading(tid: int, subject: str) -> list:
    return [html.Span(f"#{tid}", className="panel-id"), " ", subject]


def snapshot(t: dict) -> dict:
    return {"id": t["id"], "subject": t["subject"], "status": t["status"], "priority": t["priority"],
            "assignee": str(t["assignee_id"]) if t["assignee_id"] else "none",
            "contact_email": t["contact_email"]}


# ── loading the panel from the URL and live refreshes ────────────────────

@callback(
    Output("panel", "hidden"),
    Output("panel-heading", "children"),
    Output("panel-notfound", "hidden"),
    Output("panel-form", "hidden"),
    Output("panel-subject", "value"),
    Output("panel-status", "value"),
    Output("panel-priority", "value"),
    Output("panel-assignee", "value"),
    Output("panel-email", "value"),
    Output("panel-subject", "error"),
    Output("panel-email", "error"),
    Output("panel-meta", "children"),
    Output("panel-attachments", "children"),
    Output("panel-timeline", "children"),
    Output("panel-reply", "value"),
    Output("panel-saved", "children"),
    Output("panel-snapshot", "data"),
    Input("url", "search"),
    Input("url", "pathname"),
    Input("version", "data"),
    State("panel-snapshot", "data"),
)
def load_panel(search, pathname, _version, held):
    tid = urlstate.ticket_id(search)
    if not tid or not (pathname or "").startswith(PANEL_PAGES):
        if held is None and ctx.triggered_id == "version":
            raise PreventUpdate
        return (True, None, True, True, *[no_update] * 5, None, None, None, None, None, "", "", None)
    t = db.ticket(tid)
    if not t:
        return (False, "Unknown ticket", False, True, *[no_update] * 5, None, None, *[no_update] * 3,
                no_update, "", None)
    fresh = snapshot(t)
    old = held if isinstance(held, dict) and held.get("id") == tid else None
    if old is None:
        values = [fresh["subject"], fresh["status"], fresh["priority"], fresh["assignee"],
                  fresh["contact_email"]]
        errors, reply, saved = [None, None], "", ""
    else:
        # Same ticket, live refresh: only overwrite fields someone else changed.
        values = [fresh[k] if fresh[k] != old[k] else no_update
                  for k in ("subject", "status", "priority", "assignee", "contact_email")]
        errors, reply, saved = [no_update, no_update], no_update, no_update
    return (False, heading(tid, t["subject"]), True, False, *values, *errors, meta(t), attachments(t),
            timeline(t), reply, saved, fresh)


# ── saving fields ────────────────────────────────────────────────────────

@callback(
    Output("panel-snapshot", "data", allow_duplicate=True),
    Output("panel-saved", "children", allow_duplicate=True),
    Output("panel-subject", "error", allow_duplicate=True),
    Output("panel-email", "error", allow_duplicate=True),
    Output("panel-heading", "children", allow_duplicate=True),
    Output("panel-timeline", "children", allow_duplicate=True),
    Output("version", "data", allow_duplicate=True),
    Input("panel-status", "value"),
    Input("panel-priority", "value"),
    Input("panel-assignee", "value"),
    Input("panel-subject", "n_submit"),
    Input("panel-subject", "n_blur"),
    Input("panel-email", "n_submit"),
    Input("panel-email", "n_blur"),
    State("panel-subject", "value"),
    State("panel-email", "value"),
    State("panel-snapshot", "data"),
    prevent_initial_call=True,
)
def save_field(status, priority, assignee, _s1, _s2, _e1, _e2, subject, email, held):
    if not isinstance(held, dict):
        raise PreventUpdate
    trigger = ctx.triggered_id
    subject_error = email_error = no_update
    if trigger in ("panel-subject",):
        subject = (subject or "").strip()
        if not 3 <= len(subject) <= 120:
            return no_update, "", SUBJECT_ERROR, no_update, no_update, no_update, no_update
        subject_error = None
        field, value, key = "subject", subject, "subject"
    elif trigger == "panel-email":
        email = (email or "").strip()
        if not EMAIL.match(email):
            return no_update, "", no_update, EMAIL_ERROR, no_update, no_update, no_update
        email_error = None
        field, value, key = "contact_email", email, "contact_email"
    elif trigger == "panel-status":
        field, value, key = "status", status, "status"
    elif trigger == "panel-priority":
        field, value, key = "priority", priority, "priority"
    elif trigger == "panel-assignee":
        field, key = "assignee_id", "assignee"
        value = int(assignee) if assignee and assignee.isdigit() else None
    else:
        raise PreventUpdate
    current = held[key]
    shown = value if key != "assignee" else (str(value) if value else "none")
    if shown == current or value in (None, "") and key in ("status", "priority"):
        if subject_error is None or email_error is None:
            return no_update, no_update, subject_error, email_error, no_update, no_update, no_update
        raise PreventUpdate
    db.update_ticket(held["id"], current_user.id, **{field: value})
    t = db.ticket(held["id"])
    if not t:
        raise PreventUpdate
    return (snapshot(t), saved_badge(), subject_error, email_error, heading(t["id"], t["subject"]),
            timeline(t), db.fingerprint())


def saved_badge():
    return dmc.Badge("Saved", leftSection=icon("check", 12), color="green", variant="light", radius="xl",
                     size="md", className="saved-badge")


clientside_callback(
    "(v) => `${(v || '').trim().length}/120`",
    Output("panel-subject-count", "children"),
    Input("panel-subject", "value"),
)
clientside_callback(
    "(v) => `${(v || '').length}/2000`",
    Output("panel-reply-count", "children"),
    Input("panel-reply", "value"),
)
# Colour the pill selects by their value (Open blue, Urgent red, ...).
for _field in ("status", "priority", "assignee"):
    clientside_callback(
        f"(v) => 'pill-select pill-{_field}-' + (v || 'none')",
        Output(f"panel-{_field}", "className"),
        Input(f"panel-{_field}", "value"),
    )


# ── reply ────────────────────────────────────────────────────────────────

@callback(
    Output("panel-reply", "value", allow_duplicate=True),
    Output("panel-timeline", "children", allow_duplicate=True),
    Output("version", "data", allow_duplicate=True),
    Input("panel-send", "n_clicks"),
    State("panel-reply", "value"),
    State("panel-snapshot", "data"),
    prevent_initial_call=True,
)
def send_reply(_, text, held):
    text = (text or "").strip()
    if not text or not isinstance(held, dict):
        raise PreventUpdate
    db.add_comment(held["id"], current_user.id, text[:2000])
    t = db.ticket(held["id"])
    return "", timeline(t) if t else no_update, db.fingerprint()


# ── closing, deleting, undo ──────────────────────────────────────────────

@callback(
    Output("url", "search", allow_duplicate=True),
    Input("panel-close", "n_clicks"),
    State("url", "search"),
    prevent_initial_call=True,
)
def close_panel(_, search):
    return urlstate.with_params(search, ticket=None)


@callback(
    Output("url", "search", allow_duplicate=True),
    Output("undo-toast", "hidden"),
    Output("undo-message", "children"),
    Output("undo-data", "data"),
    Output("undo-timer", "n_intervals"),
    Output("undo-timer", "disabled"),
    Output("version", "data", allow_duplicate=True),
    Input("panel-delete", "n_clicks"),
    State("panel-snapshot", "data"),
    State("url", "search"),
    prevent_initial_call=True,
)
def delete(_, held, search):
    if not isinstance(held, dict) or not current_user.is_admin:
        raise PreventUpdate
    token = db.delete_ticket(held["id"])
    if not token:
        raise PreventUpdate
    return (urlstate.with_params(search, ticket=None), False, f"Ticket #{held['id']} deleted",
            {"token": token, "id": held["id"]}, 0, False, db.fingerprint())


@callback(
    Output("undo-toast", "hidden", allow_duplicate=True),
    Output("undo-timer", "disabled", allow_duplicate=True),
    Output("notify", "sendNotifications", allow_duplicate=True),
    Output("version", "data", allow_duplicate=True),
    Input("undo-btn", "n_clicks"),
    State("undo-data", "data"),
    prevent_initial_call=True,
)
def undo(_, data):
    if not data or not current_user.is_admin:
        raise PreventUpdate
    restored = db.undo_delete(data["token"])
    note = (f"Ticket #{restored} restored", "green") if restored else ("This ticket can no longer be restored",
                                                                         "red")
    return True, True, [{"action": "show", "message": note[0], "color": note[1]}], db.fingerprint()


@callback(
    Output("undo-toast", "hidden", allow_duplicate=True),
    Input("undo-timer", "n_intervals"),
    prevent_initial_call=True,
)
def hide_undo(n):
    if not n:
        raise PreventUpdate
    return True
