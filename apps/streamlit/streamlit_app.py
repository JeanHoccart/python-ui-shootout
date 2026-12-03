"""Helpdesk: entry point and app frame (navigation, top bar, live updates)."""

import streamlit as st

from helpdesk import components, db, dialogs, urlstate
from helpdesk.state import ensure_state, me_or_none, refresh_seen_version

st.set_page_config(page_title="Helpdesk", page_icon=":material/support_agent:", layout="wide")
st.logo("static/logo.svg", icon_image="static/logo-icon.svg", size="large")
ensure_state()

home = st.Page("app_pages/home.py", title="Helpdesk", url_path="home", visibility="hidden", default=True)

me = me_or_none()
if me is None:  # the session ended while the tab stayed open (sign-out elsewhere, server restart)
    st.info("Your session has ended.", icon=":material/lock_clock:")
    st.markdown('<a href="/login" target="_self">Sign in again</a>', unsafe_allow_html=True)
    st.stop()

counts = db.view_counts(me.id)
VIEW_PAGES = {
    "all": st.Page("app_pages/tickets.py", title=f"All tickets {counts['all']:,}", url_path="tickets",
                   icon=":material/inbox:"),
    "mine": st.Page("app_pages/tickets.py", title=f"My tickets {counts['mine']:,}", url_path="mine",
                    icon=":material/person:"),
    "unassigned": st.Page("app_pages/tickets.py", title=f"Unassigned {counts['unassigned']:,}",
                          url_path="unassigned", icon=":material/person_off:"),
    "urgent": st.Page("app_pages/tickets.py", title=f"Urgent {counts['urgent']:,}", url_path="urgent",
                      icon=":material/local_fire_department:"),
}
board = st.Page("app_pages/board.py", title="Board", url_path="board", icon=":material/view_kanban:")
dashboard = st.Page("app_pages/dashboard.py", title="Dashboard", url_path="dashboard",
                    icon=":material/monitoring:")

page = st.navigation({"": [home], "Views": list(VIEW_PAGES.values()), "Workspace": [board, dashboard]})
st.session_state.pages = VIEW_PAGES
st.session_state.view = next((k for k, p in VIEW_PAGES.items() if p.url_path == page.url_path), None)
refresh_seen_version()
if st.session_state.view:
    urlstate.load()  # the list's search and filters come from the URL

# ── top bar: search, primary action, user menu ───────────────────────────
with st.container(horizontal=True, vertical_alignment="center", gap="small", key="topbar"):
    # live="250ms": the value is sent while typing, debounced (SPEC: at most 300 ms).
    st.text_input("Search", key="q", type="search", live="250ms", width=520,
                  placeholder="Search subjects and customers  (Ctrl+K)", label_visibility="collapsed")
    st.space("stretch")
    st.button("New ticket", type="primary", icon=":material/add:", on_click=dialogs.open_new_ticket,
              width="content")
    with st.popover(me.name, icon=":material/account_circle:", type="tertiary"):
        st.markdown(f"**{me.name}**  \n{me.role.capitalize()} · @{me.username}")
        # Signing out clears an HttpOnly cookie, so it is a real navigation to the /logout route.
        st.markdown('<a href="/logout" target="_self">Sign out</a>', unsafe_allow_html=True)
    components.hotkeys()

dialogs.flush_toasts()
dialogs.undo_bar()
page.run()

# ── overlays and live updates ────────────────────────────────────────────
dialogs.render_open_dialog()
dialogs.live_updates()
