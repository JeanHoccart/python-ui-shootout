"""Sign-in and the app shell (SPEC sections 3 and 4)."""

import re

from playwright.sync_api import Page, expect

from conftest import (BASE_URL, db_count, expect_count, labelled, login, view_count, view_link,
                      wait_list)


def test_anonymous_is_sent_to_login(page: Page):
    page.goto(f"{BASE_URL}/tickets")
    expect(page.get_by_label("Username")).to_be_visible()


def test_wrong_password_is_refused(page: Page):
    login(page, "admin", "not-the-password")
    expect(page.get_by_text("Invalid username or password")).to_be_visible()
    expect(page.get_by_label("Username")).to_be_visible()


def test_session_survives_reload(admin: Page):
    admin.reload()
    wait_list(admin)


def test_sign_out_from_user_menu(admin: Page):
    admin.get_by_role("button", name="Alice Martin").first.click()
    admin.get_by_role("menuitem", name="Sign out").or_(
        admin.get_by_role("button", name="Sign out")).or_(
        admin.get_by_role("link", name="Sign out")).first.click()
    expect(admin.get_by_label("Username")).to_be_visible()
    admin.goto(f"{BASE_URL}/dashboard")
    expect(admin.get_by_label("Username")).to_be_visible()


def test_view_counts(admin: Page, db):
    active = "t.status IN ('open', 'pending')"
    assert view_count(admin, "All tickets") == db_count(db)
    assert view_count(admin, "My tickets") == db_count(db, f"t.assignee_id = 1 AND {active}")
    assert view_count(admin, "Unassigned") == db_count(db, f"t.assignee_id IS NULL AND {active}")
    assert view_count(admin, "Urgent") == db_count(db, f"t.priority = 'urgent' AND {active}")


def test_view_link_filters_the_list(admin: Page, db):
    expected = db_count(db, "t.assignee_id IS NULL AND t.status IN ('open', 'pending')")
    view_link(admin, "Unassigned").click()
    expect_count(admin, expected)


def test_ctrl_k_focuses_search(admin: Page):
    admin.evaluate("document.activeElement && document.activeElement.blur()")
    admin.keyboard.press("Control+k")
    expect(labelled(admin, "Search")).to_be_focused()


def test_theme_control_exists(admin: Page):
    theme = admin.get_by_role("button", name=re.compile("theme", re.I)).or_(
        admin.get_by_role("switch", name=re.compile("theme", re.I))).or_(
        admin.get_by_label(re.compile("theme", re.I)))
    expect(theme.first).to_be_attached()


def test_narrow_screen(admin: Page):
    admin.set_viewport_size({"width": 390, "height": 844})
    admin.reload()
    wait_list(admin)
    expect(admin.get_by_role("button", name="Menu").first).to_be_visible()
    overflow = admin.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    assert overflow <= 1, f"the page scrolls horizontally by {overflow}px at 390px"
    admin.get_by_role("button", name="Menu").first.click()
    expect(view_link(admin, "All tickets")).to_be_visible()
