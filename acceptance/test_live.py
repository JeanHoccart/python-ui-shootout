"""Live updates between two signed-in users (SPEC section 11)."""

import re
import uuid

from playwright.sync_api import Page, expect

from conftest import (LIVE_MS, choose, eventually, labelled, open_board, open_dashboard, open_row,
                      panel, row_id, saved, tile_number, view_count)


def test_list_and_view_counts_follow(admin: Page, agent_page: Page, db):
    newest = row_id(agent_page)
    before = view_count(agent_page, "Unassigned")

    tid = open_row(admin)
    assert tid == newest
    status, assignee = db.execute("SELECT status, assignee_id FROM tickets WHERE id = ?",
                                  (tid,)).fetchone()
    subject = f"Live edit {uuid.uuid4().hex[:8]}"
    box = labelled(panel(admin), "Subject")
    box.fill(subject)
    box.press("Enter")
    expect(saved(panel(admin))).to_be_visible()
    expect(agent_page.get_by_text(subject).first).to_be_visible(timeout=LIVE_MS)

    if status in ("open", "pending"):
        target = "Dave Okafor" if assignee is None else "Unassigned"
        choose(panel(admin), "Assignee", target)
        after = before - 1 if assignee is None else before + 1
        assert eventually(lambda: view_count(agent_page, "Unassigned") == after)


def test_dashboard_follows(admin: Page, agent_page: Page, db):
    open_dashboard(agent_page)
    before = tile_number(agent_page, "Open tickets")
    tid = open_row(admin)
    status = db.execute("SELECT status FROM tickets WHERE id = ?", (tid,)).fetchone()[0]
    if status in ("open", "pending"):
        choose(panel(admin), "Status", "Resolved")
        after = before - 1
    else:
        choose(panel(admin), "Status", "Open")
        after = before + 1
    assert eventually(lambda: tile_number(agent_page, "Open tickets") == after)


def test_open_panel_follows_a_reply(admin: Page, agent_page: Page):
    tid = open_row(agent_page)
    open_row(admin)
    text = f"Live reply {uuid.uuid4().hex[:8]}"
    reply = labelled(panel(admin), "Reply")
    reply.fill(text)
    reply.press("Control+Enter")
    expect(panel(agent_page).get_by_text(text).first).to_be_visible(timeout=LIVE_MS)
    expect(agent_page.get_by_role("heading", name=re.compile(rf"^#{tid} "))).to_be_visible()


def test_board_follows(admin: Page, agent_page: Page, db):
    open_board(agent_page)
    tid = db.execute("SELECT id FROM tickets WHERE status = 'pending' ORDER BY updated_at DESC, id DESC"
                     " LIMIT 1").fetchone()[0]
    open_board(admin)
    admin.get_by_role("region", name=re.compile(r"^Pending\b")).first.get_by_text(
        f"#{tid}", exact=True).drag_to(admin.get_by_role("region", name=re.compile(r"^Closed\b")).first)
    closed = agent_page.get_by_role("region", name=re.compile(r"^Closed\b")).first
    expect(closed.get_by_text(f"#{tid}", exact=True)).to_be_visible(timeout=LIVE_MS)
