"""The board (SPEC section 8)."""

import re

from playwright.sync_api import Page, expect

from conftest import STATUS, eventually, open_board


def column(page: Page, status: str):
    return page.get_by_role("region", name=re.compile(rf"^{status}\b")).first


def newest_card_id(db, status: str) -> int:
    return db.execute("SELECT id FROM tickets WHERE status = ? ORDER BY updated_at DESC, id DESC"
                      " LIMIT 1", (status,)).fetchone()[0]


def test_columns_and_counts(admin: Page, db):
    open_board(admin)
    for status in STATUS:
        total = db.execute("SELECT count(*) FROM tickets WHERE status = ?",
                           (status.lower(),)).fetchone()[0]
        col = column(admin, status)
        expect(col).to_be_visible()
        expect(col.get_by_text(f"{total:,}", exact=True).first).to_be_visible()
        expect(col.get_by_text(f"#{newest_card_id(db, status.lower())}", exact=True)).to_be_visible()
        more = total - 20
        if more > 0:
            expect(col.get_by_text(re.compile(rf"\+\s*{more:,}\s+more"))).to_be_visible()


def test_drag_card_to_another_column(admin: Page, db):
    open_board(admin)
    tid = newest_card_id(db, "open")
    card_label = column(admin, "Open").get_by_text(f"#{tid}", exact=True)
    card_label.drag_to(column(admin, "Resolved"))
    assert eventually(lambda: db.execute("SELECT status FROM tickets WHERE id = ?",
                                         (tid,)).fetchone()[0] == "resolved")
    expect(column(admin, "Resolved").get_by_text(f"#{tid}", exact=True)).to_be_visible()
    assert db.execute("SELECT count(*) FROM ticket_events WHERE ticket_id = ? AND field = 'status'"
                      " AND new_value = 'resolved' AND user_id = 1", (tid,)).fetchone()[0] == 1


def test_card_opens_the_panel(admin: Page, db):
    open_board(admin)
    tid = newest_card_id(db, "pending")
    subject = db.execute("SELECT subject FROM tickets WHERE id = ?", (tid,)).fetchone()[0]
    column(admin, "Pending").get_by_role("link", name=subject).first.click()
    expect(admin.get_by_role("heading", name=f"#{tid} {subject}")).to_be_visible()
