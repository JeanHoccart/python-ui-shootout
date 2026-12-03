"""Dashboard: four KPI tiles, two charts and the top customers."""

import altair as alt
import pandas as pd
import streamlit as st

from helpdesk import db, fmt

RANGES = {"7 days": 7, "30 days": 30, "90 days": 90}


def change(now: int, before: int) -> str | None:
    if before == 0:
        return None
    pct = round((now - before) * 100 / before)
    return f"{pct:+d}%"


def keep_one_range() -> None:
    """The range is one choice, drawn as toggle buttons (aria-pressed): the newest click wins."""
    picked = [r for r in st.session_state.range if r != st.session_state.range_last]
    st.session_state.range_last = picked[-1] if picked else st.session_state.range_last
    st.session_state.range = [st.session_state.range_last]


st.subheader("Dashboard", anchor=False)
n = db.dashboard_numbers()
active = "status IN ('open', 'pending')"
created = db.daily_counts("created_at", 14)
still_open = db.daily_counts("created_at", 14, active)
urgent = db.daily_counts("created_at", 14, "priority = 'urgent'")
resolved = db.daily_counts("updated_at", 14, "status = 'resolved'")

tiles = st.columns(4)
tiles[0].metric("Open tickets", f"{n['open']:,}", border=True, height="stretch", icon=":material/inbox:",
                chart_data=still_open, chart_type="area",
                help="Open or pending. Sparkline: of those, how many were created each day (14 days)")
tiles[1].metric("Urgent open", f"{n['urgent']:,}", border=True, height="stretch", icon=":material/local_fire_department:",
                chart_data=urgent, chart_type="line",
                help="Urgent and open or pending. Sparkline: urgent tickets created per day (14 days)")
tiles[2].metric("Created today", f"{n['created_today']:,}", border=True, height="stretch", icon=":material/add_circle:",
                delta=change(n["created_today"], n["created_yesterday"]), delta_description="vs yesterday",
                chart_data=created, chart_type="bar", help="Since midnight UTC. Sparkline: created per day (14 days)")
tiles[3].metric("Resolved this week", f"{n['resolved_week']:,}", border=True, height="stretch", icon=":material/task_alt:",
                delta=change(n["resolved_week"], n["resolved_prev_week"]), delta_description="vs prior week",
                chart_data=resolved, chart_type="area", help="Resolved within the last 7 × 24 hours. Sparkline: resolved per day (14 days)")

left, right = st.columns([2, 3])
with left, st.container(border=True, height="stretch"):
    st.markdown("#### Tickets by status", anchors=False)
    by_status = pd.DataFrame({"Status": [s.capitalize() for s in db.STATUSES],
                              "Tickets": [n["by_status"].get(s, 0) for s in db.STATUSES]})
    bars = alt.Chart(by_status).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("Status:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Tickets:Q", title=None),
        color=alt.Color("Status:N", legend=None, scale=alt.Scale(
            domain=by_status["Status"].tolist(), range=[fmt.HEX[fmt.STATUS_COLOR[s]] for s in db.STATUSES])),
        tooltip=["Status", alt.Tooltip("Tickets:Q", format=",")],
    ).properties(height=260)
    st.altair_chart(bars, alt="Tickets by status: most are resolved or closed")

with right, st.container(border=True):
    st.session_state.setdefault("range", ["30 days"])
    st.session_state.setdefault("range_last", "30 days")
    days = RANGES[st.session_state.range_last]
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown(f"#### Tickets created per day (last {days} days)", anchors=False, width="content")
        st.space("stretch")
        # Single-choice segmented controls are radio groups; the spec asks for toggle
        # buttons (aria-pressed), which is the multi mode plus a "keep one" callback.
        st.segmented_control("Range", list(RANGES), key="range", selection_mode="multi",
                             label_visibility="collapsed", on_change=keep_one_range)
    per_day = pd.DataFrame(db.created_per_day(days), columns=["Day", "Created"])
    per_day["Day"] = pd.to_datetime(per_day["Day"])
    line = alt.Chart(per_day).mark_area(
        line={"color": fmt.HEX["blue"]}, color=alt.Gradient(
            gradient="linear", x1=1, x2=1, y1=1, y2=0,
            stops=[alt.GradientStop(color="rgba(37,99,235,0.02)", offset=0),
                   alt.GradientStop(color="rgba(37,99,235,0.25)", offset=1)]),
        interpolate="monotone",
    ).encode(
        x=alt.X("Day:T", title=None, axis=alt.Axis(format="%b %d")),
        y=alt.Y("Created:Q", title=None),
        tooltip=[alt.Tooltip("Day:T", format="%b %d, %Y"), "Created"],
    ).properties(height=260)
    st.altair_chart(line, alt=f"Tickets created per day over the last {days} days")

with st.container(border=True):
    st.markdown("#### Top customers", anchors=False)
    st.caption("Most open or pending tickets")
    top = db.top_customers()
    st.table(pd.DataFrame({"Customer": [r["name"] for r in top], "Company": [r["company"] for r in top],
                           "Open tickets": [r["n"] for r in top]}),
             hide_index=True, alt="Top 5 customers by open tickets")
