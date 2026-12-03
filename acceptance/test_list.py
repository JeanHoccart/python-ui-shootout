"""The ticket list (SPEC section 5)."""

import re

from playwright.sync_api import Page, expect

from conftest import (body_rows, choose, choose_many, control, db_count, eventually, expect_count,
                      result_count, row_id, row_values, search, status_toggle, ticket_table)

NEWEST = "SELECT id FROM tickets ORDER BY created_at DESC, id DESC"


def test_newest_first_with_all_columns(admin: Page, db):
    expect_count(admin, db_count(db))
    headers = [h.strip() for h in ticket_table(admin).get_by_role("columnheader").all_inner_texts()]
    for name in ("ID", "Subject", "Customer", "Status", "Priority", "Assignee", "Updated"):
        assert name in headers, f"missing column {name!r} in {headers}"
    newest = [r[0] for r in db.execute(NEWEST + " LIMIT 3")]
    assert [row_id(admin, i) for i in range(3)] == newest
    assert re.fullmatch(r"#\d+", row_values(admin)["ID"])


def test_infinite_scroll_reaches_further_rows(admin: Page, db):
    target = db.execute(NEWEST + " LIMIT 1 OFFSET 119").fetchone()[0]
    cell = admin.get_by_text(f"#{target}", exact=True)

    def scrolled_into_view() -> bool:
        if cell.count() and cell.first.is_visible():
            return True
        ticket_table(admin).hover()
        admin.mouse.wheel(0, 2500)
        admin.keyboard.press("End")
        return False

    assert eventually(scrolled_into_view, timeout_ms=30_000, step_ms=300), \
        f"ticket #{target} (row 120) never became reachable by scrolling"
    assert control(admin, re.compile(r"^(Next|Previous)$")).count() == 0


def test_search_as_you_type_with_highlight(admin: Page, db):
    expected = db_count(db, "lower(t.subject) LIKE '%printer%' OR lower(c.name) LIKE '%printer%'")
    search(admin, "printer")
    expect_count(admin, expected)
    expect(admin.locator("mark").filter(has_text=re.compile("printer", re.I)).first).to_be_visible()


def test_status_toggles_with_counts(admin: Page, db):
    for status in ("Open", "Pending", "Resolved", "Closed"):
        expected = db_count(db, "t.status = ?", (status.lower(),))
        expect(status_toggle(admin, status)).to_have_accessible_name(
            re.compile(rf"^{status}\s+{expected:,}$"))
    status_toggle(admin, "Pending").click()
    expect(status_toggle(admin, "Pending")).to_have_attribute("aria-pressed", "true")
    expect_count(admin, db_count(db, "t.status = 'pending'"))
    status_toggle(admin, "Open").click()
    expect_count(admin, db_count(db, "t.status IN ('open', 'pending')"))


def test_status_counts_follow_search(admin: Page, db):
    search(admin, "vpn")
    expected = db_count(db, "(lower(t.subject) LIKE '%vpn%' OR lower(c.name) LIKE '%vpn%') "
                            "AND t.status = 'open'")
    expect(status_toggle(admin, "Open")).to_have_accessible_name(re.compile(rf"^Open\s+{expected:,}$"))


def test_priority_and_assignee_multi_select(admin: Page, db):
    choose_many(admin, "Priority", ["High", "Urgent"])
    expect_count(admin, db_count(db, "t.priority IN ('high', 'urgent')"))
    choose_many(admin, "Assignee", ["Unassigned", "Carol Diaz"])
    expect_count(admin, db_count(db, "t.priority IN ('high', 'urgent') "
                                     "AND (t.assignee_id IS NULL OR t.assignee_id = 3)"))


def test_sort_by_priority(admin: Page):
    choose(admin, "Sort", "Priority")
    expect(body_rows(admin).first).to_contain_text("Urgent")
    assert row_values(admin)["Priority"] == "Urgent"


def test_the_view_lives_in_the_url(admin: Page, db):
    pending = db_count(db, "t.status = 'pending'")
    pending_vpn = db_count(db, "t.status = 'pending' AND "
                               "(lower(t.subject) LIKE '%vpn%' OR lower(c.name) LIKE '%vpn%')")
    start = admin.url
    status_toggle(admin, "Pending").click()
    expect_count(admin, pending)
    expect(admin).not_to_have_url(start)
    after_status = admin.url
    search(admin, "vpn")
    expect_count(admin, pending_vpn)
    expect(admin).not_to_have_url(after_status)
    shared = admin.url

    other = admin.context.new_page()
    other.goto(shared)
    expect_count(other, pending_vpn)
    other.close()

    admin.go_back()
    expect_count(admin, pending)


def test_empty_state_and_clear_filters(admin: Page, db):
    search(admin, "zz-no-ticket-has-this")
    expect(admin.get_by_text("No tickets match these filters")).to_be_visible()
    control(admin, "Clear filters").click()
    expect_count(admin, db_count(db))
    assert admin.get_by_label("Search", exact=True).first.input_value() == ""


def test_bulk_set_status(admin: Page, db):
    status_toggle(admin, "Open").click()
    expect_count(admin, db_count(db, "t.status = 'open'"))
    ids = [row_id(admin, i) for i in range(3)]
    for tid in ids:
        admin.get_by_role("checkbox", name=f"Select ticket #{tid}").check()
    expect(admin.get_by_text("3 selected")).to_be_visible()
    choose(admin, "Set status", "Closed")
    expect(admin.get_by_text("3 tickets updated").first).to_be_visible()
    marks = ",".join("?" * len(ids))
    assert eventually(lambda: [r[0] for r in db.execute(
        f"SELECT status FROM tickets WHERE id IN ({marks})", ids)] == ["closed"] * 3)
    events = db.execute(f"SELECT count(*) FROM ticket_events WHERE field = 'status' AND "
                        f"new_value = 'closed' AND user_id = 1 AND ticket_id IN ({marks})", ids)
    assert events.fetchone()[0] == 3
    assert result_count(admin) == db_count(db, "t.status = 'open'")


def test_bulk_status_unticks_the_rows_that_stay(admin: Page, db):
    """Without a status filter the updated rows stay on screen: their boxes
    must come back unticked, and the next tick starts a new selection."""
    ids = [row_id(admin, i) for i in range(2)]
    boxes = [admin.get_by_role("checkbox", name=f"Select ticket #{tid}") for tid in ids]
    for box in boxes:
        box.check()
    expect(admin.get_by_text("2 selected")).to_be_visible()
    choose(admin, "Set status", "Pending")
    expect(admin.get_by_text("2 tickets updated").first).to_be_visible()
    expect(admin.get_by_text("2 selected")).to_have_count(0)
    for tid in ids:
        expect(admin.get_by_role("checkbox", name=f"Select ticket #{tid}")).not_to_be_checked()
    third = row_id(admin, 2)
    admin.get_by_role("checkbox", name=f"Select ticket #{third}").check()
    expect(admin.get_by_text("1 selected")).to_be_visible()
