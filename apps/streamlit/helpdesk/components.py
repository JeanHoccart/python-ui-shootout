"""Custom elements built with Streamlit's Components v2 API (inline, no iframe).

Only what Streamlit's own widgets cannot express lives here:

* ``ticket_table``: a real HTML table with subject links, row checkboxes named
  "Select ticket #id", <mark> search highlights and infinite scroll
  (st.dataframe paints a canvas, so it has none of these).
* ``kanban``: board lanes with HTML5 drag and drop plus a keyboard "Move to" menu.
* ``hotkeys``: Ctrl+K / ⌘K focuses the search box (no visible DOM).

HTML/CSS/JS sit in ``helpdesk/web/``; colours come from the Streamlit theme
through the ``--st-*`` CSS variables.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import streamlit as st

WEB = Path(__file__).parent / "web"


def _read(*names: str) -> str:
    return "\n".join((WEB / n).read_text() for n in names)


_table = st.components.v2.component("ticket_table", css=_read("common.css", "table.css"), js=_read("table.js"))
_kanban = st.components.v2.component("kanban", css=_read("common.css", "board.css"), js=_read("board.js"))
_hotkeys = st.components.v2.component("hotkeys", js=_read("hotkeys.js"))


def ticket_table(rows: list[dict], total: int, search: str, *, key: str,
                 on_open: Callable[[], None], on_more: Callable[[], None],
                 on_select: Callable[[], None]):
    selected = (st.session_state.get(key) or {}).get("selected") or []
    return _table(
        key=key,
        data={"rows": rows, "total": total, "search": search, "selected": selected},
        default={"selected": []},
        on_open_change=on_open,
        on_more_change=on_more,
        on_selected_change=on_select,
    )


def kanban(lanes: list[dict], *, key: str, on_move: Callable[[], None], on_open: Callable[[], None]):
    return _kanban(key=key, data={"lanes": lanes}, on_move_change=on_move, on_open_change=on_open)


def hotkeys() -> None:
    _hotkeys(key="hotkeys", width=1, height=1)
