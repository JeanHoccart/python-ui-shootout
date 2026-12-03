"""CSV export (SPEC section 9)."""

import csv
import re

from playwright.sync_api import Page, expect

from conftest import choose_many, control, db_count, expect_count

HEADER = ["id", "subject", "customer", "status", "priority", "assignee", "created_at", "updated_at"]


def read_csv(download) -> list[list[str]]:
    with open(download.value.path(), newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def test_export_everything_with_progress(admin: Page, db):
    total = db_count(db)
    expect_count(admin, total)
    progress = admin.get_by_role("progressbar").or_(
        admin.get_by_text(re.compile(r"Exporting…?\s*\d+\s*%"))).first
    with admin.expect_download(timeout=60_000) as download:
        control(admin, "Export CSV").click()
        expect(progress).to_be_visible()
    assert download.value.suggested_filename == "tickets.csv"
    rows = read_csv(download)
    assert rows[0] == HEADER
    newest = [r[0] for r in db.execute("SELECT id FROM tickets ORDER BY created_at DESC, id DESC")]
    assert [int(r[0]) for r in rows[1:]] == newest


def test_export_follows_filters(admin: Page, db):
    choose_many(admin, "Priority", ["Urgent"])
    expected = db_count(db, "t.priority = 'urgent'")
    expect_count(admin, expected)
    with admin.expect_download(timeout=60_000) as download:
        control(admin, "Export CSV").click()
    rows = read_csv(download)
    assert len(rows) - 1 == expected
    assert {r[4] for r in rows[1:]} == {"urgent"}
