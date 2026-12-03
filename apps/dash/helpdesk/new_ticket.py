"""The New ticket dialog (a Mantine Modal) and its callbacks."""

from __future__ import annotations

import base64

import dash_mantine_components as dmc
from dash import ALL, Input, Output, State, callback, clientside_callback, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate

from . import db, fmt, urlstate
from .panel import EMAIL, EMAIL_ERROR, SUBJECT_ERROR, options
from .ui import icon

MAX_BYTES = 5 * 1024 * 1024
TOO_LARGE = "File is too large (max 5 MB)"


def new_ticket_modal() -> dmc.Modal:
    customers = [{"value": str(c["id"]), "label": c["name"]} for c in db.customers()]
    return dmc.Modal(
        id="nt-modal",
        title=dmc.Text("New ticket", fw=650, size="lg"),
        size="lg",
        radius="md",
        opened=False,
        closeButtonProps={"aria-label": "Close"},
        children=[
            dcc.Store(id="nt-files", data=[]),
            dmc.Stack(gap="sm", children=[
                dmc.TextInput(id="nt-subject", label="Subject", placeholder="Short summary of the problem",
                              inputWrapperOrder=["label", "input", "error", "description"],
                              description=html.Span("0/120", id="nt-subject-count"), n_submit=0),
                dmc.Textarea(id="nt-description", label="Description", autosize=True, minRows=3, maxRows=8,
                             placeholder="What happened? What did the customer already try?"),
                dmc.SimpleGrid(cols={"base": 1, "sm": 2}, spacing="sm", children=[
                    dmc.Select(id="nt-customer", label="Customer", data=customers, searchable=True,
                               placeholder="Type to search", nothingFoundMessage="No customer",
                               comboboxProps={"shadow": "md"}, leftSection=icon("building-store", 16)),
                    dmc.TextInput(id="nt-email", label="Contact email", leftSection=icon("mail", 16),
                                  n_submit=0),
                ]),
                dmc.Select(id="nt-priority", label="Priority", data=options(db.PRIORITIES), value="normal",
                           allowDeselect=False, w={"base": "100%", "sm": "50%"}),
                dmc.Stack(gap=6, children=[
                    dmc.Text("Attachments", size="sm", fw=500),
                    dcc.Upload(
                        id="nt-upload",
                        multiple=True,
                        className="dropzone",
                        className_active="dropzone dropzone-active",
                        children=dmc.Group(justify="center", gap="sm", children=[
                            icon("cloud-upload", 24),
                            html.Div([
                                dmc.Text(["Drop files here or ", html.Span("browse", className="link")],
                                         size="sm"),
                                dmc.Text("Several files allowed, up to 5 MB each", size="xs", c="dimmed"),
                            ]),
                        ]),
                    ),
                    html.Div(id="nt-file-list"),
                ]),
                dmc.Group(justify="flex-end", mt="sm", children=[
                    dmc.Button("Cancel", id="nt-cancel", variant="default"),
                    dmc.Button("Create ticket", id="nt-create", leftSection=icon("plus", 16)),
                ]),
            ]),
        ],
    )


@callback(
    Output("nt-modal", "opened"),
    Output("nt-subject", "value"),
    Output("nt-description", "value"),
    Output("nt-customer", "value"),
    Output("nt-email", "value"),
    Output("nt-priority", "value"),
    Output("nt-files", "data"),
    Output("nt-subject", "error"),
    Output("nt-email", "error"),
    Output("nt-customer", "error"),
    Input("new-ticket-btn", "n_clicks"),
    Input("new-ticket-btn-mobile", "n_clicks"),
    Input("nt-cancel", "n_clicks"),
    prevent_initial_call=True,
)
def open_or_cancel(*_):
    if ctx.triggered_id == "nt-cancel":
        return False, *[no_update] * 9
    return True, "", "", None, "", "normal", [], None, None, None


@callback(Output("nt-email", "value", allow_duplicate=True), Input("nt-customer", "value"),
          prevent_initial_call=True)
def prefill_email(customer_id):
    c = db.customer(int(customer_id)) if customer_id else None
    return c["email"] if c else no_update


clientside_callback(
    "(v) => `${(v || '').trim().length}/120`",
    Output("nt-subject-count", "children"),
    Input("nt-subject", "value"),
)


@callback(
    Output("nt-files", "data", allow_duplicate=True),
    Output("nt-upload", "contents"),
    Input("nt-upload", "contents"),
    Input({"type": "nt-remove", "index": ALL}, "n_clicks"),
    State("nt-upload", "filename"),
    State("nt-files", "data"),
    prevent_initial_call=True,
)
def collect_files(contents, removes, names, files):
    files = list(files or [])
    if isinstance(ctx.triggered_id, dict):
        if not any(removes):
            raise PreventUpdate
        index = ctx.triggered_id["index"]
        return [f for i, f in enumerate(files) if i != index], no_update
    if not contents:
        raise PreventUpdate
    for content, name in zip(contents, names, strict=True):
        header, _, data = content.partition(",")
        mime = header.removeprefix("data:").split(";")[0] or "application/octet-stream"
        size = len(data) * 3 // 4 - data[-2:].count("=")
        files.append({"name": name, "type": mime, "size": size,
                      "data": data if size <= MAX_BYTES else None})
    return files, None


@callback(Output("nt-file-list", "children"), Input("nt-files", "data"))
def show_files(files):
    rows = []
    for i, f in enumerate(files or []):
        too_large = f["data"] is None
        rows.append(dmc.Group(className="file-row" + (" file-row-error" if too_large else ""), gap="xs",
                              wrap="nowrap", children=[
            icon("file", 16),
            dmc.Text(f["name"], size="sm", truncate="end", style={"flex": 1}),
            dmc.Text(TOO_LARGE if too_large else fmt.size(f["size"]), size="xs",
                     c="red" if too_large else "dimmed"),
            dmc.ActionIcon(icon("x", 14), id={"type": "nt-remove", "index": i}, variant="subtle", color="gray",
                           size="sm", **{"aria-label": f"Remove {f['name']}"}),
        ]))
    return rows


@callback(
    Output("nt-subject", "error", allow_duplicate=True),
    Output("nt-email", "error", allow_duplicate=True),
    Output("nt-customer", "error", allow_duplicate=True),
    Output("nt-modal", "opened", allow_duplicate=True),
    Output("url", "pathname", allow_duplicate=True),
    Output("url", "search", allow_duplicate=True),
    Output("notify", "sendNotifications", allow_duplicate=True),
    Output("version", "data", allow_duplicate=True),
    Input("nt-create", "n_clicks"),
    Input("nt-subject", "n_submit"),
    State("nt-subject", "value"),
    State("nt-description", "value"),
    State("nt-customer", "value"),
    State("nt-email", "value"),
    State("nt-priority", "value"),
    State("nt-files", "data"),
    State("url", "pathname"),
    State("url", "search"),
    prevent_initial_call=True,
)
def create(_, _submit, subject, description, customer_id, email, priority, files, pathname, search):
    subject, email = (subject or "").strip(), (email or "").strip()
    errors = [
        None if 3 <= len(subject) <= 120 else SUBJECT_ERROR,
        None if EMAIL.match(email) else EMAIL_ERROR,
        None if customer_id else "Choose a customer",
    ]
    files = files or []
    if any(f["data"] is None for f in files):
        return (*errors, no_update, no_update, no_update,
                [{"action": "show", "message": TOO_LARGE, "color": "red", "icon": icon("paperclip", 16)}],
                no_update)
    if any(errors):
        return (*errors, no_update, no_update, no_update, no_update, no_update)
    tid = db.create_ticket(subject, (description or "").strip(), int(customer_id), email,
                           priority if priority in db.PRIORITIES else "normal",
                           [{**f, "data": base64.b64decode(f["data"])} for f in files])
    if (pathname or "").startswith(("/tickets", "/board")):
        target_path, target_search = no_update, urlstate.with_params(search, ticket=str(tid))
    else:
        target_path, target_search = "/tickets/all", urlstate.build({"ticket": tid})
    return (None, None, None, False, target_path, target_search,
            [{"action": "show", "message": "Ticket created", "color": "green", "icon": icon("check", 16)}],
            db.fingerprint())
