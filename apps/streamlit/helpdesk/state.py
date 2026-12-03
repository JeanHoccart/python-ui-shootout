"""Session State helpers shared by the entry point and the pages."""

from __future__ import annotations

import time

import streamlit as st

from helpdesk import auth, db


def ensure_state() -> None:
    st.session_state.setdefault("new_ticket_open", False)
    st.session_state.setdefault("undo", None)  # {"snapshot", "expires"} after a delete
    st.session_state.setdefault("grid_nonce", 0)  # bumped to clear the list selection
    st.session_state.setdefault("saved", {})  # ticket id -> monotonic time of last save
    st.session_state.setdefault("errors", {})  # widget key -> validation message


def sid() -> str | None:
    return st.context.cookies.get(auth.COOKIE)


def me_or_none() -> db.User | None:
    uid = auth.user_id(sid())
    if uid is None:
        st.session_state.pop("me", None)
        return None
    me = st.session_state.get("me")
    if me is None or me.id != uid:
        me = st.session_state.me = db.user(uid)
    return me


def me() -> db.User:
    return st.session_state.me


def refresh_seen_version() -> None:
    """Remember the database version this run renders; live_updates() compares against it."""
    st.session_state.seen_version = db.data_version()
    st.session_state.last_full_run = time.monotonic()
