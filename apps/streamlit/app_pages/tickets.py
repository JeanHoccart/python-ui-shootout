"""The ticket list: one page script shared by the four views (All, Mine, Unassigned, Urgent)."""

import streamlit as st

from helpdesk import components, db, dialogs, fmt, urlstate
from helpdesk.state import me

PAGE = 50

user = me()
view = st.session_state.view or "all"
names = {u.id: u.name for u in db.users()}


def clear_filters() -> None:
    st.session_state.q = ""
    st.session_state.status = []
    st.session_state.priority = []
    st.session_state.assignee = []


def current_filters() -> db.Filters:
    s = st.session_state
    return db.Filters(view=view, search=s.get("q") or "", statuses=tuple(s.get("status") or ()),
                      priorities=tuple(s.get("priority") or ()), assignees=tuple(s.get("assignee") or ()),
                      sort=s.get("sort") or "Newest")


def show_more() -> None:
    st.session_state.list_limit += PAGE


# ── header: view name, result count, secondary action ────────────────────
header = st.container(horizontal=True, vertical_alignment="center", gap="small")

# ── filters: status toggles (with counts), priority, assignee, sort ──────
with st.container(horizontal=True, vertical_alignment="bottom", gap="small", key="filters"):
    status_slot = st.container(width="content")
    st.multiselect("Priority", db.PRIORITIES, key="priority",
                   format_func=str.capitalize, placeholder="Any priority", width=230)
    st.multiselect("Assignee", [db.UNASSIGNED, *names], key="assignee",
                   format_func=lambda uid: names.get(uid, "Unassigned"), placeholder="Anyone", width=260)
    st.selectbox("Sort", db.SORTS, key="sort", width=130)

# Status counts ignore the status filter itself, so they are computed before drawing the pills.
counts = db.status_counts(current_filters(), user.id)
with status_slot:
    st.pills("Status", db.STATUSES, selection_mode="multi", key="status",
             format_func=lambda s: f"{s.capitalize()} {counts[s]:,}")

urlstate.save()
filters = current_filters()
# Infinite scroll: 50 rows, 50 more each time the table reaches its end; any filter change starts over.
if st.session_state.get("list_sig") != filters:
    st.session_state.list_sig = filters
    st.session_state.list_limit = PAGE
total = db.count_tickets(filters, user.id)
rows = db.list_tickets(filters, user.id, limit=st.session_state.list_limit)

with header:
    st.subheader(db.VIEWS[view], anchor=False, width="content")
    st.markdown(f"**{fmt.plural(total, 'ticket')}**", width="content")
    st.space("stretch")
    dialogs.export_button(filters, user.id)
dialogs.export_progress()

if not rows:
    with st.container(border=True, horizontal_alignment="center", gap="small"):
        st.markdown(":material/search_off: **No tickets match these filters**", text_alignment="center")
        st.caption("Try another search, or clear the filters to see every ticket in this view.",
                   text_alignment="center")
        st.button("Clear filters", icon=":material/filter_alt_off:", on_click=clear_filters)
    st.stop()

# ── bulk action bar (only while rows are selected) ───────────────────────
bulk_slot = st.container()

table_key = f"tickets-{st.session_state.grid_nonce}"
result = components.ticket_table(
    [{"id": r["id"], "subject": r["subject"], "customer": r["customer"], "status": r["status"],
      "priority": r["priority"], **fmt.person(r["assignee"]), "updated": fmt.relative(r["updated_at"]),
      "updated_at": r["updated_at"], "updated_exact": fmt.exact(r["updated_at"])} for r in rows],
    total, filters.search, key=table_key,
    on_open=lambda: dialogs.open_ticket(st.session_state[table_key]["open"]),
    on_more=show_more,
    on_select=lambda: None,
)

selected = list(result.get("selected") or [])
st.session_state.bulk_ids = selected
if selected:
    with bulk_slot, st.container(horizontal=True, vertical_alignment="center", border=True, gap="medium",
                                 key="bulkbar"):
        st.markdown(f":material/check_box: **{len(selected):,} selected**", width="content")
        bulk_key = f"bulk-{st.session_state.grid_nonce}"
        st.selectbox("Set status", db.STATUSES, index=None, format_func=str.capitalize,
                     placeholder="Set status…", key=bulk_key, label_visibility="collapsed",
                     on_change=dialogs.apply_bulk_status, args=(bulk_key,), width=200)
