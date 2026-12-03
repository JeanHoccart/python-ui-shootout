"""The ticket panel: inline editing, conversation, delete and undo (SPEC section 6)."""

import re
import uuid

from playwright.sync_api import Page, expect

from conftest import (choose, control, eventually, goto_ticket, labelled, open_row, panel,
                      result_count_locator, saved, ticket_url)


def test_panel_opens_beside_the_list_and_lives_in_the_url(admin: Page):
    start = admin.url
    tid = open_row(admin)
    expect(result_count_locator(admin)).to_be_visible()  # the list is still there
    expect(admin).not_to_have_url(start)
    url = admin.url
    other = admin.context.new_page()
    other.goto(url)
    expect(other.get_by_role("heading", name=re.compile(rf"^#{tid} "))).to_be_visible()
    other.close()
    admin.keyboard.press("Escape")
    expect(admin.get_by_role("heading", name=re.compile(rf"^#{tid} "))).not_to_be_visible()


def test_close_button(admin: Page):
    tid = open_row(admin)
    control(panel(admin), "Close panel").click()
    expect(admin.get_by_role("heading", name=re.compile(rf"^#{tid} "))).not_to_be_visible()


def test_live_subject_counter(admin: Page):
    open_row(admin)
    subject = labelled(panel(admin), "Subject")
    subject.fill("")
    subject.press_sequentially("Hello world", delay=50)
    expect(panel(admin).get_by_text("11/120")).to_be_visible()


def test_subject_saves_on_enter(admin: Page, db):
    tid = open_row(admin)
    subject = f"Edited inline {uuid.uuid4().hex[:8]}"
    box = labelled(panel(admin), "Subject")
    box.fill(subject)
    box.press("Enter")
    expect(saved(panel(admin))).to_be_visible()
    assert eventually(lambda: db.execute("SELECT subject FROM tickets WHERE id = ?",
                                         (tid,)).fetchone()[0] == subject)
    assert db.execute("SELECT count(*) FROM ticket_events WHERE ticket_id = ? AND field = 'subject'"
                      " AND new_value = ?", (tid, subject)).fetchone()[0] == 1
    expect(admin.get_by_role("heading", name=f"#{tid} {subject}")).to_be_visible()


def test_status_pill_saves_at_once(admin: Page, db):
    tid = open_row(admin)
    old = db.execute("SELECT status FROM tickets WHERE id = ?", (tid,)).fetchone()[0]
    new = "pending" if old != "pending" else "open"
    choose(panel(admin), "Status", new.capitalize())
    expect(saved(panel(admin))).to_be_visible()
    assert eventually(lambda: db.execute("SELECT status FROM tickets WHERE id = ?",
                                         (tid,)).fetchone()[0] == new)
    expect(panel(admin).get_by_text(
        re.compile(rf"Alice Martin changed status from {old.capitalize()} to {new.capitalize()}"))
    ).to_be_visible()


def test_assignee_saves_at_once(admin: Page, db):
    tid = open_row(admin)
    choose(panel(admin), "Assignee", "Dave Okafor")
    assert eventually(lambda: db.execute("SELECT assignee_id FROM tickets WHERE id = ?",
                                         (tid,)).fetchone()[0] == 4)


def test_validation_blocks_saving(admin: Page, db):
    tid = open_row(admin)
    before = tuple(db.execute("SELECT subject, contact_email FROM tickets WHERE id = ?",
                              (tid,)).fetchone())
    p = panel(admin)
    email = labelled(p, "Contact email")
    email.fill("not-an-email")
    email.press("Tab")
    expect(p.get_by_text("Enter a valid email address")).to_be_visible()
    subject = labelled(p, "Subject")
    subject.fill("ab")
    subject.press("Enter")
    expect(p.get_by_text("Subject must be between 3 and 120 characters")).to_be_visible()
    admin.wait_for_timeout(500)
    assert tuple(db.execute("SELECT subject, contact_email FROM tickets WHERE id = ?",
                            (tid,)).fetchone()) == before


def test_conversation_shows_description_and_comments(admin: Page, db):
    row = db.execute("SELECT t.id, t.description, c.body FROM tickets t JOIN comments c "
                     "ON c.ticket_id = t.id ORDER BY t.id DESC LIMIT 1").fetchone()
    goto_ticket(admin, row["id"])
    p = panel(admin)
    expect(p.get_by_text(row["description"]).first).to_be_visible()
    expect(p.get_by_text(row["body"]).first).to_be_visible()


def test_reply_with_ctrl_enter(admin: Page, db):
    tid = open_row(admin)
    text = f"Reply from the acceptance suite {uuid.uuid4().hex[:8]}"
    reply = labelled(panel(admin), "Reply")
    reply.fill("")
    reply.press_sequentially("Hi", delay=30)
    expect(panel(admin).get_by_text("2/2000")).to_be_visible()
    reply.fill(text)
    reply.press("Control+Enter")
    expect(panel(admin).get_by_text(text).first).to_be_visible()
    assert eventually(lambda: db.execute("SELECT count(*) FROM comments WHERE ticket_id = ? AND body = ?"
                                         " AND user_id = 1", (tid, text)).fetchone()[0] == 1)


def test_attachment_download(admin: Page, db):
    att = db.execute("SELECT ticket_id, filename, data FROM attachments ORDER BY ticket_id DESC"
                     " LIMIT 1").fetchone()
    goto_ticket(admin, att["ticket_id"])
    with admin.expect_download() as download:
        panel(admin).get_by_role("link", name=att["filename"]).first.click()
    assert download.value.suggested_filename == att["filename"]
    with open(download.value.path(), "rb") as f:
        assert f.read() == att["data"]


def test_unknown_ticket(admin: Page):
    tid = open_row(admin)
    admin.goto(ticket_url(admin, tid, 99_999_999))
    expect(admin.get_by_text("Ticket not found")).to_be_visible()


def test_agent_cannot_delete(agent_page: Page):
    open_row(agent_page)
    expect(control(panel(agent_page), "Delete ticket")).to_have_count(0)


def test_delete_then_undo(admin: Page, db):
    tid = open_row(admin)
    before = db.execute("SELECT subject, status FROM tickets WHERE id = ?", (tid,)).fetchone()
    comments = db.execute("SELECT count(*) FROM comments WHERE ticket_id = ?", (tid,)).fetchone()[0]
    events = db.execute("SELECT count(*) FROM ticket_events WHERE ticket_id = ?", (tid,)).fetchone()[0]

    control(panel(admin), "Delete ticket").click()
    toast = admin.get_by_text(f"Ticket #{tid} deleted").first
    expect(toast).to_be_visible()
    expect(admin.get_by_role("heading", name=re.compile(rf"^#{tid} "))).not_to_be_visible()
    assert eventually(lambda: db.execute("SELECT count(*) FROM tickets WHERE id = ?",
                                         (tid,)).fetchone()[0] == 0)

    control(admin, "Undo").click()
    assert eventually(lambda: db.execute("SELECT count(*) FROM tickets WHERE id = ?",
                                         (tid,)).fetchone()[0] == 1)
    after = db.execute("SELECT subject, status FROM tickets WHERE id = ?", (tid,)).fetchone()
    assert tuple(after) == tuple(before)
    assert db.execute("SELECT count(*) FROM comments WHERE ticket_id = ?", (tid,)).fetchone()[0] == comments
    assert db.execute("SELECT count(*) FROM ticket_events WHERE ticket_id = ?",
                      (tid,)).fetchone()[0] >= events
    expect(admin.get_by_text(f"#{tid}", exact=True).first).to_be_visible()
