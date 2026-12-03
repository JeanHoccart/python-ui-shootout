"""Everything that floats over a page: the ticket panel, the New ticket dialog,
export progress, the undo bar, and the live-update watcher."""

from __future__ import annotations

import html
import re
import time
import uuid

import streamlit as st

from helpdesk import db, fmt
from helpdesk.state import me

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SUBJECT_ERROR = "Subject must be between 3 and 120 characters"
EMAIL_ERROR = "Enter a valid email address"
MAX_FILE = 5 * 1024 * 1024
SAVED_FOR = 6  # seconds the "Saved" badge stays in the panel


def _error(key: str) -> None:
    """Validation message shown right under the field it belongs to."""
    if msg := st.session_state.errors.get(key):
        st.markdown(f":red[:material/error: {msg}]")


def _valid_subject(value: str) -> bool:
    return 3 <= len(value.strip()) <= 120


# ── ticket panel ─────────────────────────────────────────────────────────

def open_ticket(tid: int) -> None:
    st.query_params["ticket"] = str(tid)


def close_panel() -> None:
    st.query_params.pop("ticket", None)
    redraw_app()


def redraw_app() -> None:
    """Ask for a full-app rerun after a callback fired inside a dialog.

    Widgets in a dialog only rerun the dialog (it is a fragment), and st.rerun()
    is a no-op inside callbacks, so the dialog body checks this flag first.
    """
    st.session_state.app_rerun = True


def notify(body: str, icon: str) -> None:
    """Queue a toast; flush_toasts() shows it in the next full run.

    A toast sent from a dialog callback would be lost in the full-app rerun that follows.
    """
    st.session_state.setdefault("toasts", []).append((body, icon))


def flush_toasts() -> None:
    for body, icon in st.session_state.pop("toasts", []):
        st.toast(body, icon=icon)


def _rerun_app_if_asked() -> None:
    if st.session_state.pop("app_rerun", False):
        st.rerun()


def _sync(key: str, value) -> None:
    """Show the database value in a widget, unless the user already holds that same version.

    A widget keeps what the user typed until the stored value changes (someone
    else edited the ticket), so validation errors and unsent text survive reruns.
    Streamlit deletes a widget's key once a run no longer renders it (the panel
    was closed), so a missing key is seeded again from the database.
    """
    src = st.session_state.setdefault("_src", {})
    if key not in st.session_state or src.get(key) != value:
        st.session_state[key] = value
        src[key] = value


def _saved(tid: int, key: str | None = None, value=None) -> None:
    st.session_state.saved[tid] = time.monotonic()
    redraw_app()  # the list behind the panel (and the panel title) show the new values
    if key:
        st.session_state._src[key] = value
        st.session_state.errors.pop(key, None)


def _save_subject(tid: int, key: str) -> None:
    value = st.session_state[key].strip()
    if not _valid_subject(value):
        st.session_state.errors[key] = SUBJECT_ERROR
        return
    db.update_ticket(tid, me().id, subject=value)
    st.session_state[key] = value
    _saved(tid, key, value)


def _save_email(tid: int, key: str) -> None:
    value = st.session_state[key].strip()
    if not EMAIL_RE.match(value):
        st.session_state.errors[key] = EMAIL_ERROR
        return
    db.update_ticket(tid, me().id, contact_email=value)
    _saved(tid, key, value)


def _save_choice(tid: int, key: str, column: str) -> None:
    value = st.session_state[key]
    if column == "assignee_id":
        db.update_ticket(tid, me().id, assignee_id=value or None)
    else:
        db.update_ticket(tid, me().id, **{column: value})
    _saved(tid, key, value)


def _send_reply(tid: int, key: str) -> None:
    body = (st.session_state.get(key) or "").strip()
    if not body:
        st.toast("Write a reply first", icon=":material/edit:")
        return
    db.add_comment(tid, me().id, body[:2000])
    st.session_state[key] = ""
    _saved(tid)


def _delete(tid: int) -> None:
    snapshot = db.delete_ticket(tid, me())  # raises for agents: the server refuses, not just the UI
    close_panel()
    if snapshot:
        st.session_state.undo = {"snapshot": snapshot, "expires": time.time() + 10}
        notify(f"Ticket #{tid} deleted", ":material/delete:")


def _undo() -> None:
    undo = st.session_state.undo
    st.session_state.undo = None
    if undo:
        db.restore_ticket(undo["snapshot"])
        tid = undo["snapshot"].ticket["id"]
        notify(f"**#{tid}** restored", ":material/undo:")


def _event_value(field: str, raw: str, names: dict[int, str]) -> str:
    if raw == "":
        return "—"
    if field == "assignee_id":
        return names.get(int(raw), raw)
    if field in ("status", "priority"):
        return raw.capitalize()
    return raw


def _panel_body(tid: int, ticket) -> None:
    user = me()
    people = db.users()
    names = {u.id: u.name for u in people}
    k = f"t{tid}_"

    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(fmt.badge("status", ticket["status"]) + " " + fmt.badge("priority", ticket["priority"]),
                    width="content")
        st.caption(f"{ticket['customer']} · {ticket['company']} · opened {fmt.relative(ticket['created_at'])}",
                   help=f"Created {fmt.exact(ticket['created_at'])}", width="content")
        st.space("stretch")
        saved_at = st.session_state.saved.get(tid, -99)
        if time.monotonic() - saved_at < SAVED_FOR:
            st.badge("Saved", color="green")
            st.session_state.saved_until = saved_at + SAVED_FOR  # live_updates() hides it
        st.button("Close panel", icon=":material/close:", type="tertiary", on_click=close_panel)

    _sync(k + "subject", ticket["subject"])
    st.text_input("Subject", key=k + "subject", max_chars=120, on_change=_save_subject,
                  args=(tid, k + "subject"))
    _error(k + "subject")

    _sync(k + "status", ticket["status"])
    _sync(k + "priority", ticket["priority"])
    _sync(k + "assignee", ticket["assignee_id"] or 0)
    with st.container(horizontal=True, gap="small"):
        st.selectbox("Status", db.STATUSES, key=k + "status", format_func=str.capitalize,
                     on_change=_save_choice, args=(tid, k + "status", "status"))
        st.selectbox("Priority", db.PRIORITIES, key=k + "priority", format_func=str.capitalize,
                     on_change=_save_choice, args=(tid, k + "priority", "priority"))
        st.selectbox("Assignee", [0, *names], key=k + "assignee",
                     format_func=lambda uid: names.get(uid, "Unassigned"),
                     on_change=_save_choice, args=(tid, k + "assignee", "assignee_id"))

    _sync(k + "email", ticket["contact_email"])
    st.text_input("Contact email", key=k + "email", on_change=_save_email, args=(tid, k + "email"),
                  icon=":material/mail:")
    _error(k + "email")

    tl = db.timeline(tid)
    if tl.attachments:
        # Plain links to a Starlette route: the browser downloads the BLOB with its
        # original name and type (st.download_button would hold every file in memory).
        links = " ".join(
            f'<a href="/files/attachments/{a["id"]}" download="{html.escape(a["filename"])}" target="_self">'
            f'{html.escape(a["filename"])}</a> <small>({a["size"]:,} bytes)</small>' for a in tl.attachments)
        st.markdown(f":material/attach_file: {links}", unsafe_allow_html=True)

    st.markdown("**Conversation**")
    # The timeline scrolls on its own (newest at the bottom, like a chat), so the
    # fields above and the reply box below stay in view.
    with st.container(height=300, border=True, autoscroll=True):
        items = [(ticket["created_at"], 0, "description", None)]
        items += [(c["created_at"], 1, "comment", c) for c in tl.comments]
        items += [(e["at"], 2, "event", e) for e in tl.events]
        for at, _, kind, item in sorted(items, key=lambda i: (i[0], i[1])):
            if kind == "event":
                field = fmt.FIELD_LABEL.get(item["field"], item["field"])
                st.caption(f":material/history: {item['author']} changed {field} from "
                           f"{_event_value(item['field'], item['old_value'], names)} to "
                           f"{_event_value(item['field'], item['new_value'], names)} · {fmt.relative(at)}",
                           help=fmt.exact(at))
                continue
            author = ticket["customer"] if kind == "description" else item["author"]
            body = ticket["description"] if kind == "description" else item["body"]
            with st.chat_message(author, avatar=fmt.avatar(author, 40)):
                st.caption(f"**{author}**{' · customer' if kind == 'description' else ''} · {fmt.relative(at)}",
                           help=fmt.exact(at))
                st.text(body)

    st.text_area("Reply", key=k + "reply", max_chars=2000, on_change="ignore", height=96,
                 placeholder="Write a reply to the customer…")
    with st.container(horizontal=True, vertical_alignment="center"):
        st.button("Send", type="primary", icon=":material/send:", shortcut="Ctrl+Enter",
                  on_click=_send_reply, args=(tid, k + "reply"))
        st.space("stretch")
        if user.is_admin:
            st.button("Delete ticket", icon=":material/delete:", on_click=_delete, args=(tid,))


def _ticket_panel(tid: int) -> None:
    _rerun_app_if_asked()
    ticket = db.ticket(tid)
    if ticket is None:
        st.warning("Ticket not found", icon=":material/search_off:")
        st.caption("It may have been deleted. Close the panel to go back to the list.")
        st.button("Close panel", icon=":material/close:", on_click=close_panel)
        return
    _panel_body(tid, ticket)


# ── New ticket dialog ────────────────────────────────────────────────────

NEW_KEYS = ("new_subject", "new_description", "new_customer", "new_email", "new_priority", "new_files")


def open_new_ticket() -> None:
    for key in NEW_KEYS:
        st.session_state.pop(key, None)
    st.session_state.errors = {}
    st.session_state.new_ticket_open = True


def close_new_ticket() -> None:
    st.session_state.new_ticket_open = False
    redraw_app()


def _prefill_email() -> None:
    cid = st.session_state.new_customer
    customer = next((c for c in db.customers() if c["id"] == cid), None)
    if customer:
        st.session_state.new_email = customer["email"]
        st.session_state.errors.pop("new_email", None)


def _create_ticket() -> None:
    s = st.session_state
    errors = {}
    subject = (s.get("new_subject") or "").strip()
    email = (s.get("new_email") or "").strip()
    files = s.get("new_files") or []
    if not _valid_subject(subject):
        errors["new_subject"] = SUBJECT_ERROR
    if not EMAIL_RE.match(email):
        errors["new_email"] = EMAIL_ERROR
    if s.get("new_customer") is None:
        errors["new_customer"] = "Choose a customer"
    if any(f.size > MAX_FILE for f in files):
        errors["new_files"] = "File is too large (max 5 MB)"
    s.errors = errors
    if errors:
        return
    tid = db.create_ticket(subject, s.get("new_description") or "", s.new_customer, email,
                           s.get("new_priority") or "normal",
                           [(f.name, f.type or "application/octet-stream", f.getvalue()) for f in files])
    s.new_ticket_open = False
    open_ticket(tid)
    redraw_app()
    notify("Ticket created", ":material/check_circle:")


def _new_ticket_body() -> None:
    _rerun_app_if_asked()
    customers = db.customers()
    by_id = {c["id"]: c for c in customers}
    # Customer and email sit outside the form: choosing a customer pre-fills the
    # email at once, and widgets inside a form cannot have change callbacks.
    with st.container(horizontal=True, gap="small"):
        with st.container():
            st.selectbox("Customer", list(by_id), key="new_customer", index=None, filter_mode="contains",
                         format_func=lambda cid: by_id[cid]["name"], placeholder="Type a name",
                         on_change=_prefill_email)
            _error("new_customer")
        with st.container():
            st.text_input("Contact email", key="new_email", icon=":material/mail:",
                          placeholder="name@company.example")
            _error("new_email")
    # The rest is a form: Enter submits it, and its submit button stays disabled
    # while attachments are still uploading.
    with st.form("new_ticket_form", border=False):
        st.text_input("Subject", key="new_subject", max_chars=120, placeholder="Short summary of the problem")
        _error("new_subject")
        st.text_area("Description", key="new_description", height=110,
                     placeholder="What happened? Who is affected?")
        st.session_state.setdefault("new_priority", "normal")
        st.selectbox("Priority", db.PRIORITIES, key="new_priority", format_func=str.capitalize)
        st.file_uploader("Attachments", accept_multiple_files=True, key="new_files",
                         help="Drag files here or browse. Up to 5 MB each.")
        _error("new_files")
        with st.container(horizontal=True, gap="small"):
            st.form_submit_button("Create ticket", type="primary", icon=":material/add:", on_click=_create_ticket)
            st.form_submit_button("Cancel", on_click=close_new_ticket)


def render_open_dialog() -> None:
    """At most one dialog per run: the New ticket dialog wins over the panel."""
    if st.session_state.new_ticket_open:
        st.dialog("New ticket", width="medium", icon=":material/add_circle:",
                  on_dismiss=close_new_ticket)(_new_ticket_body)()
        return
    raw = st.query_params.get("ticket")
    if raw is None:
        return
    tid = int(raw) if raw.isdigit() else -1
    ticket = db.ticket(tid) if tid > 0 else None
    title = f"#{tid} {ticket['subject']}" if ticket else f"Ticket #{raw}"
    # Escape, the dialog's own close button and a click outside all close the panel.
    st.dialog(title, position="right", width="medium", on_dismiss=close_panel)(_ticket_panel)(tid)


# ── list helpers: bulk status, export, undo ──────────────────────────────

def apply_bulk_status(key: str) -> None:
    status = st.session_state.get(key)
    ids = st.session_state.get("bulk_ids") or []
    if status and ids:
        n = db.bulk_status(ids, status, me().id)
        notify(f"{fmt.plural(n, 'ticket')} updated", ":material/done_all:")
    st.session_state.grid_nonce += 1  # new grid key = empty selection


EXPORTS: dict[str, float] = {}  # session export id -> progress 0..1 (written by the download thread)


def _start_export(export_id: str) -> None:
    EXPORTS.setdefault(export_id, 0.0)  # the download thread may already be reporting
    st.session_state.exporting = {"token": export_id, "started": time.monotonic()}


def export_button(filters: db.Filters, me_id: int) -> None:
    # One progress slot per session: the click reruns the script, which may hand
    # Streamlit a fresh callable before the download thread starts; both report here.
    export_id = st.session_state.setdefault("export_id", uuid.uuid4().hex)

    def build() -> bytes:  # runs on its own thread when the button is clicked
        EXPORTS[export_id] = 0.0
        return db.export_csv(filters, me_id, progress=lambda p: EXPORTS.__setitem__(export_id, p))

    st.download_button("Export CSV", data=build, file_name="tickets.csv", mime="text/csv", key="export_csv",
                       icon=":material/download:", on_click=_start_export, args=(export_id,))


@st.fragment(run_every=0.2)
def _export_progress() -> None:
    job = st.session_state.get("exporting")
    if not job:
        return
    done = EXPORTS.get(job["token"], 0.0)
    if done >= 1.0 or time.monotonic() - job["started"] > 120:
        EXPORTS.pop(job["token"], None)
        st.session_state.exporting = None
        st.rerun()
    st.progress(done, text=f"Exporting… {int(done * 100)}%")


def export_progress() -> None:
    if st.session_state.get("exporting"):
        _export_progress()


def undo_bar() -> None:
    undo = st.session_state.undo
    if not undo or time.time() > undo["expires"]:
        return
    tid = undo["snapshot"].ticket["id"]
    with st.container(horizontal=True, vertical_alignment="center", border=True):
        st.markdown(f":material/delete: Ticket #{tid} deleted", width="content")
        st.space("stretch")
        st.button("Undo", icon=":material/undo:", on_click=_undo, type="primary")


# ── live updates ─────────────────────────────────────────────────────────

@st.fragment(run_every=1)
def live_updates() -> None:
    """Poll SQLite's data_version once a second; redraw the app when another
    session (or process) committed a change. The user's own widgets, filters
    and unsent text are untouched: only data is re-read."""
    s = st.session_state
    if db.data_version() != s.get("seen_version"):
        st.rerun()
    if s.get("saved_until") and time.monotonic() > s.saved_until:
        s.saved_until = None
        st.rerun()
    if time.monotonic() - s.get("last_full_run", 0) > 60:  # keep "5 min ago" honest
        st.rerun()
    undo = s.undo
    if undo and time.time() > undo["expires"]:
        st.session_state.undo = None
        st.rerun()
