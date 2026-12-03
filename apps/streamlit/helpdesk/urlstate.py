"""The list's search, filters and sort live in the URL (?q=&status=&priority=&assignee=&sort=).

Why not ``bind="query-params"``: a bound widget updates the URL with
history.replaceState, so Back would skip every filter change, and pills bind
their *label* ("Pending 1,298"), which changes with the counts. Writing
st.query_params from the script pushes a history entry instead, and a Back /
Forward navigation reruns the script with the old URL, which load() applies.
"""

from __future__ import annotations

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

from helpdesk import db

LISTS = ("status", "priority", "assignee")


def _from_url() -> dict:
    qp = st.query_params
    users = {u.id for u in db.users()}
    assignees = []
    for raw in qp.get_all("assignee"):
        if raw.isdigit() and (int(raw) in users or int(raw) == db.UNASSIGNED):
            assignees.append(int(raw))
    return {
        "q": qp.get("q", ""),
        "status": [s for s in qp.get_all("status") if s in db.STATUSES],
        "priority": [p for p in qp.get_all("priority") if p in db.PRIORITIES],
        "assignee": assignees,
        "sort": qp.get("sort") if qp.get("sort") in db.SORTS else "Newest",
    }


def _from_widgets() -> dict:
    s = st.session_state
    return {"q": s.get("q") or "", "status": list(s.get("status") or []),
            "priority": list(s.get("priority") or []), "assignee": list(s.get("assignee") or []),
            "sort": s.get("sort") or "Newest"}


def load() -> None:
    """Before the widgets: show what the URL says, on the first run of the session
    (opened or shared link) and on Back/Forward.

    Other reruns may carry a URL from before our last push (a click that raced
    it), so they never read filters back from it. Streamlit's own
    ``bind="query-params"`` makes the same distinction with the same flag.
    """
    ctx = get_script_run_ctx()
    first = "_url_state" not in st.session_state
    if not (first or (ctx is not None and ctx.is_history_navigation)):
        return
    url = _from_url()
    st.session_state.update(url)
    st.session_state._url_state = url


def save() -> None:
    """After the widgets: push the current filters to the URL (one history entry per change)."""
    state = _from_widgets()
    if state == st.session_state.get("_url_state"):
        return
    st.session_state._url_state = state
    params = {k: v for k, v in st.query_params.to_dict().items() if k not in state}  # e.g. ?ticket=
    for key, value in state.items():
        if value and value != "Newest":
            params[key] = [str(v) for v in value] if key in LISTS else value
    st.query_params.from_dict(params)  # one update, one history entry
