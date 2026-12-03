"""The dashboard (SPEC section 10)."""

from datetime import UTC, datetime, timedelta

from playwright.sync_api import Page, expect

from conftest import open_dashboard, tile_number


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_tiles_match_the_database(admin: Page, db):
    now = datetime.now(UTC)
    expected = {
        "Open tickets": "status IN ('open', 'pending')",
        "Urgent open": "priority = 'urgent' AND status IN ('open', 'pending')",
        "Created today": f"created_at >= '{now:%Y-%m-%d}T00:00:00Z'",
        "Resolved this week": f"status = 'resolved' AND updated_at >= '{iso(now - timedelta(days=7))}'",
    }
    open_dashboard(admin)
    for title, where in expected.items():
        count = db.execute(f"SELECT count(*) FROM tickets WHERE {where}").fetchone()[0]
        assert tile_number(admin, title) == count, title


def test_charts_and_range_toggle(admin: Page):
    open_dashboard(admin)
    expect(admin.get_by_text("Tickets by status", exact=True).first).to_be_visible()
    expect(admin.get_by_text("Tickets created per day (last 30 days)").first).to_be_visible()
    seven = admin.get_by_role("button", name="7 days", exact=True)
    seven.click()
    expect(seven).to_have_attribute("aria-pressed", "true")
    expect(admin.get_by_text("Tickets created per day (last 7 days)").first).to_be_visible()
    assert admin.locator("svg, canvas").count() >= 2


def test_top_customers(admin: Page, db):
    top = db.execute(
        "SELECT c.name, count(*) n FROM tickets t JOIN customers c ON c.id = t.customer_id "
        "WHERE t.status IN ('open', 'pending') GROUP BY c.id ORDER BY n DESC, c.name LIMIT 5"
    ).fetchall()
    open_dashboard(admin)
    expect(admin.get_by_text("Top customers").first).to_be_visible()
    table = admin.get_by_role("table").filter(has_text=top[0]["name"]).first
    expect(table).to_be_visible()
    body = table.get_by_role("row").filter(has=admin.get_by_role("cell"))
    expect(body).to_have_count(5)
    expect(body.first).to_contain_text(str(top[0]["n"]))
