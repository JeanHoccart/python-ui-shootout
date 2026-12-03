"""Shared fixtures and helpers for the Helpdesk V2 acceptance suite.

The suite drives a running implementation through a real browser and checks
the database behind it. It only relies on what a user (or a screen reader)
perceives: roles, accessible names, labels and visible text.

    HELPDESK_URL=http://127.0.0.1:8000 HELPDESK_DB=/abs/helpdesk.db uv run pytest

Seed a fresh database (data/seed.py) before a full run: tests change data.
Expected values are always read from the database, never hard-coded.
"""

from __future__ import annotations

import os
import re
import sqlite3
import time
from collections.abc import Callable, Iterator

import pytest
from playwright.sync_api import Browser, Locator, Page, expect

BASE_URL = os.environ.get("HELPDESK_URL", "http://127.0.0.1:8000").rstrip("/")
DB_PATH = os.environ.get("HELPDESK_DB", "helpdesk.db")
LIVE_MS = 3_000  # SPEC section 11 says 2 s; one more for the test's own actions

expect.set_options(timeout=10_000)

STATUS = ["Open", "Pending", "Resolved", "Closed"]
COUNT_TEXT = re.compile(r"^\s*([\d,]+)\s+tickets?\s*$")


# ── fixtures ──────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def base_url() -> str:
    return BASE_URL


@pytest.fixture
def db() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    yield conn
    conn.close()


def login(page: Page, username: str, password: str | None = None) -> None:
    page.goto(f"{BASE_URL}/login")
    page.get_by_label("Username").fill(username)
    page.get_by_label("Password").fill(password if password is not None else username)
    page.get_by_role("button", name="Sign in").click()


@pytest.fixture
def admin(page: Page) -> Page:
    page.set_viewport_size({"width": 1440, "height": 900})
    login(page, "admin")
    wait_list(page)
    return page


@pytest.fixture
def agent_page(browser: Browser) -> Iterator[Page]:
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    login(page, "agent")
    wait_list(page)
    yield page
    context.close()


# ── generic helpers ───────────────────────────────────────────────────────

def eventually(check: Callable[[], bool], timeout_ms: int = LIVE_MS, step_ms: int = 100) -> bool:
    deadline = time.monotonic() + timeout_ms / 1000
    while True:
        try:
            if check():
                return True
        except Exception:
            pass
        if time.monotonic() >= deadline:
            return False
        time.sleep(step_ms / 1000)


def control(scope: Page | Locator, name: str | re.Pattern) -> Locator:
    """A button or link with this name (frameworks pick either)."""
    exact = isinstance(name, str)
    return scope.get_by_role("button", name=name, exact=exact).or_(
        scope.get_by_role("link", name=name, exact=exact)).first


def page_of(scope: Page | Locator) -> Page:
    return scope if isinstance(scope, Page) else scope.page


def option(page: Page, name: str) -> Locator:
    return page.get_by_role("option", name=name, exact=True).or_(
        page.get_by_role("menuitemcheckbox", name=name, exact=True)).or_(
        page.get_by_role("menuitemradio", name=name, exact=True)).or_(
        page.get_by_role("menuitem", name=name, exact=True)).or_(
        page.get_by_role("checkbox", name=name, exact=True)).or_(
        page.get_by_role("radio", name=name, exact=True)).first


def labelled(scope: Page | Locator, label: str) -> Locator:
    return scope.get_by_label(label, exact=True).first


def choose(scope: Page | Locator, label: str, value: str) -> None:
    """Pick one value in a labelled single-choice control, native or custom."""
    ctrl = labelled(scope, label)
    expect(ctrl).to_be_visible()
    if ctrl.evaluate("el => el.tagName.toLowerCase()") == "select":
        ctrl.select_option(label=value)
        return
    ctrl.click()
    option(page_of(scope), value).click()


def choose_many(scope: Page | Locator, label: str, values: list[str]) -> None:
    """Pick several values in a labelled multi-select, native or custom."""
    ctrl = labelled(scope, label)
    expect(ctrl).to_be_visible()
    if ctrl.evaluate("el => el.tagName.toLowerCase()") == "select":
        ctrl.select_option(label=values)
        return
    page = page_of(scope)
    for value in values:
        if not option(page, value).is_visible():
            ctrl.click()
        option(page, value).click()
    page.keyboard.press("Escape")


def number(text: str) -> int:
    return int(text.replace(",", ""))


# ── list helpers ──────────────────────────────────────────────────────────

def result_count_locator(page: Page) -> Locator:
    return page.get_by_text(COUNT_TEXT).first


def wait_list(page: Page) -> None:
    expect(result_count_locator(page)).to_be_visible()


def result_count(page: Page) -> int:
    wait_list(page)
    return number(COUNT_TEXT.match(result_count_locator(page).inner_text()).group(1))


def expect_count(page: Page, expected: int) -> None:
    label = f"{expected:,} ticket" + ("" if expected == 1 else "s")
    expect(page.get_by_text(re.compile(rf"^\s*{re.escape(label)}\s*$")).first).to_be_visible()


def search(page: Page, text: str) -> None:
    box = labelled(page, "Search")
    box.fill(text)  # no Enter: the spec applies the search as the user types


def ticket_table(page: Page) -> Locator:
    table = page.get_by_role("table").or_(page.get_by_role("grid")).first
    expect(table).to_be_visible()
    return table


def body_rows(page: Page) -> Locator:
    return ticket_table(page).get_by_role("row").filter(has=page.get_by_role("cell").or_(
        page.get_by_role("gridcell")))


def row_values(page: Page, index: int = 0) -> dict[str, str]:
    table = ticket_table(page)
    headers = [h.strip() for h in table.get_by_role("columnheader").all_inner_texts()]
    headers = [h for h in headers if h]  # the selection column has no header text
    row = body_rows(page).nth(index)
    expect(row).to_be_visible()
    cells = [c.strip() for c in row.get_by_role("cell").or_(row.get_by_role("gridcell")).all_inner_texts()]
    cells = [c for c in cells if c]
    return dict(zip(headers, cells[-len(headers):]))


def row_id(page: Page, index: int = 0) -> int:
    return int(row_values(page, index)["ID"].lstrip("#").replace(",", ""))


def status_toggle(page: Page, status: str) -> Locator:
    # A toolbar is an ARIA group too (st.pills renders one).
    group = page.get_by_role("group", name="Status", exact=True).or_(
        page.get_by_role("toolbar", name="Status", exact=True)).first
    return group.get_by_role("button", name=re.compile(rf"^{status}\b"))


def view_link(page: Page, label: str) -> Locator:
    nav = page.get_by_role("navigation").filter(has=page.get_by_role("link", name=re.compile(r"^All tickets")))
    return nav.first.get_by_role("link", name=re.compile(rf"^{re.escape(label)}\s+[\d,]+$"))


def view_count(page: Page, label: str) -> int:
    link = view_link(page, label)
    expect(link).to_be_visible()
    return number(re.search(r"([\d,]+)\s*$", link.inner_text().strip()).group(1))


# ── panel helpers ─────────────────────────────────────────────────────────

TICKET_HEADING = re.compile(r"^#\d+ ")


def panel(page: Page) -> Locator:
    """The innermost container holding the ticket heading."""
    heading = page.get_by_role("heading", name=TICKET_HEADING)
    expect(heading.first).to_be_visible()
    return page.locator(
        "aside, section, [role=region], [role=complementary], [role=dialog]"
    ).filter(has=heading).last


def open_row(page: Page, index: int = 0) -> int:
    """Open the ticket of a list row in the panel; return its id."""
    tid = row_id(page, index)
    body_rows(page).nth(index).get_by_role("link").first.click()
    expect(page.get_by_role("heading", name=re.compile(rf"^#{tid} "))).to_be_visible()
    return tid


def ticket_url(page: Page, current_id: int, new_id: int) -> str:
    """The URL showing another ticket, built from the current ticket's URL."""
    url = page.url
    assert str(current_id) in url, f"ticket id {current_id} not in URL {url}"
    return re.sub(rf"(?<!\d){current_id}(?!\d)", str(new_id), url)


def goto_ticket(page: Page, tid: int) -> None:
    current = open_row(page)
    page.goto(ticket_url(page, current, tid))
    expect(page.get_by_role("heading", name=re.compile(rf"^#{tid} "))).to_be_visible()


def saved(scope: Page | Locator) -> Locator:
    return scope.get_by_text("Saved", exact=True).first


# ── dashboard helpers ─────────────────────────────────────────────────────

PLAIN_NUMBER = re.compile(r"(?<![+\-−\d.,])\d[\d,]*(?![\d,]*\s*%)")


def tile_number(page: Page, title: str) -> int:
    """The single plain number of the dashboard tile titled `title`."""
    label = page.get_by_text(title, exact=True).first
    expect(label).to_be_visible()
    tile = label.locator(
        "xpath=ancestor::*[contains(translate(normalize-space(.),'0123456789','##########'),'#')][1]")
    numbers = PLAIN_NUMBER.findall(tile.inner_text())
    assert len(numbers) == 1, f"tile {title!r} should show one plain number, got {numbers}"
    return number(numbers[0])


def open_dashboard(page: Page) -> None:
    page.get_by_role("link", name="Dashboard", exact=True).first.click()
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()


def open_board(page: Page) -> None:
    page.get_by_role("link", name="Board", exact=True).first.click()
    expect(page.get_by_role("region", name=re.compile(r"^Open\b")).first).to_be_visible()


def db_count(db: sqlite3.Connection, where: str = "1=1", params: tuple = ()) -> int:
    sql = ("SELECT count(*) FROM tickets t JOIN customers c ON c.id = t.customer_id "
           f"LEFT JOIN users u ON u.id = t.assignee_id WHERE {where}")
    return db.execute(sql, params).fetchone()[0]
