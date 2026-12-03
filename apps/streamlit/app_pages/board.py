"""Board: one lane per status with the 20 most recently updated tickets."""

import streamlit as st

from helpdesk import components, db, dialogs, fmt
from helpdesk.state import me

KEY = "kanban"


def move() -> None:
    event = st.session_state[KEY]["move"]
    if event and event.get("status") in db.STATUSES:
        db.update_ticket(int(event["id"]), me().id, status=event["status"])
        dialogs.notify(f"#{event['id']} moved to {event['status'].capitalize()}", ":material/move_item:")


def open_card() -> None:
    dialogs.open_ticket(st.session_state[KEY]["open"])


search = st.session_state.get("q") or ""
with st.container(horizontal=True, vertical_alignment="center", gap="small"):
    st.subheader("Board", anchor=False, width="content")
    hint = "Drag a card to another lane, or use its **Move to** menu."
    st.caption((f"Matching “{search}” · " if search else "") + hint, width="content")

lanes = []
for status in db.STATUSES:
    total, rows = db.board_column(status, search)
    lanes.append({"status": status, "label": status.capitalize(), "total": total, "cards": [
        {"id": r["id"], "subject": r["subject"], "customer": r["customer"], "priority": r["priority"],
         **fmt.person(r["assignee"])} for r in rows]})
components.kanban(lanes, key=KEY, on_move=move, on_open=open_card)
