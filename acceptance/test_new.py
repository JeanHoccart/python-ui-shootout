"""The New ticket dialog (SPEC section 7)."""

import re
import uuid

from playwright.sync_api import Page, expect

from conftest import choose, control, labelled, option, panel


def open_dialog(page: Page):
    control(page, "New ticket").click()
    dialog = page.get_by_role("dialog", name="New ticket")
    expect(dialog).to_be_visible()
    return dialog


def attach(dialog, files: list[tuple[str, bytes]]) -> None:
    expect(dialog.get_by_text("Attachments").first).to_be_visible()
    dialog.locator("input[type=file]").first.set_input_files(
        files=[{"name": n, "mimeType": "application/octet-stream", "buffer": b} for n, b in files])


def pick_customer(page: Page, dialog, typed: str, name: str) -> None:
    box = labelled(dialog, "Customer")
    box.click()
    box.press_sequentially(typed, delay=40)
    option(page, name).click()


def test_customer_type_ahead_and_email_prefill(admin: Page, db):
    names = [r[0] for r in db.execute("SELECT name FROM customers ORDER BY name")]
    typed = names[0][:3].lower()
    matches = [n for n in names if typed in n.lower()]
    others = [n for n in names if typed not in n.lower()]
    assert others, f"every customer matches {typed!r}; the test needs a narrower prefix"
    dialog = open_dialog(admin)
    box = labelled(dialog, "Customer")
    box.click()
    box.press_sequentially(typed, delay=40)
    expect(option(admin, matches[0])).to_be_visible()
    expect(option(admin, others[0])).not_to_be_visible()
    option(admin, matches[0]).click()
    email = db.execute("SELECT email FROM customers WHERE name = ?", (matches[0],)).fetchone()[0]
    expect(labelled(dialog, "Contact email")).to_have_value(email)


def test_create_ticket_with_two_attachments(admin: Page, db):
    subject = f"Created by acceptance {uuid.uuid4().hex[:8]}"
    customer = db.execute("SELECT id, name FROM customers ORDER BY name LIMIT 1").fetchone()
    dialog = open_dialog(admin)
    labelled(dialog, "Subject").fill(subject)
    labelled(dialog, "Description").fill("Typed by the acceptance suite.")
    pick_customer(admin, dialog, customer["name"][:3], customer["name"])
    choose(dialog, "Priority", "High")
    attach(dialog, [("notes.txt", b"first file\n"), ("trace.log", b"second file\n")])
    control(dialog, "Create ticket").click()

    expect(admin.get_by_role("dialog", name="New ticket")).not_to_be_visible()
    expect(admin.get_by_text("Ticket created").first).to_be_visible()
    heading = admin.get_by_role("heading", name=re.compile(rf"^#\d+ {re.escape(subject)}$"))
    expect(heading).to_be_visible()
    tid = int(re.match(r"#(\d+)", heading.inner_text().strip()).group(1))

    row = db.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
    assert (row["subject"], row["status"], row["priority"], row["assignee_id"]) == \
        (subject, "open", "high", None)
    assert row["customer_id"] == customer["id"]
    files = {r[0]: r[1] for r in db.execute(
        "SELECT filename, data FROM attachments WHERE ticket_id = ?", (tid,))}
    assert files == {"notes.txt": b"first file\n", "trace.log": b"second file\n"}
    expect(panel(admin).get_by_role("link", name="trace.log")).to_be_visible()


def test_validation(admin: Page, db):
    before = db.execute("SELECT count(*) FROM tickets").fetchone()[0]
    dialog = open_dialog(admin)
    labelled(dialog, "Subject").fill("ab")
    labelled(dialog, "Contact email").fill("nope")
    control(dialog, "Create ticket").click()
    expect(dialog.get_by_text("Subject must be between 3 and 120 characters")).to_be_visible()
    expect(dialog.get_by_text("Enter a valid email address")).to_be_visible()
    assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == before


def test_attachment_too_large(admin: Page, db):
    before = db.execute("SELECT count(*) FROM tickets").fetchone()[0]
    customer = db.execute("SELECT name FROM customers ORDER BY name LIMIT 1").fetchone()[0]
    dialog = open_dialog(admin)
    labelled(dialog, "Subject").fill("Big file test")
    pick_customer(admin, dialog, customer[:3], customer)
    attach(dialog, [("big.bin", b"\0" * (6 * 1024 * 1024))])
    control(dialog, "Create ticket").click()
    expect(admin.get_by_text("File is too large (max 5 MB)").first).to_be_visible()
    admin.wait_for_timeout(500)
    assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == before


def test_escape_cancels(admin: Page, db):
    before = db.execute("SELECT count(*) FROM tickets").fetchone()[0]
    dialog = open_dialog(admin)
    labelled(dialog, "Subject").fill("Never created")
    admin.keyboard.press("Escape")
    expect(admin.get_by_role("dialog", name="New ticket")).not_to_be_visible()
    assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == before
