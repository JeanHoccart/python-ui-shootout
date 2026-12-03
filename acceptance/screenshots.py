"""Take the standard screenshots of an implementation (SPEC section 14).

    uv run python screenshots.py http://127.0.0.1:8601 ../apps/streamlit/screenshots

Light and dark come from the browser's colour-scheme preference, which every
implementation must follow by default.
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

from conftest import body_rows, control, login, wait_list


def shoot(page: Page, out: Path, suffix: str) -> None:
    login(page, "admin")
    wait_list(page)
    page.wait_for_timeout(800)
    page.screenshot(path=out / f"list-{suffix}.png")
    body_rows(page).first.get_by_role("link").first.click()
    page.wait_for_timeout(800)
    page.screenshot(path=out / f"panel-{suffix}.png")
    page.keyboard.press("Escape")
    control(page, "New ticket").click()
    page.wait_for_timeout(600)
    page.screenshot(path=out / f"new-ticket-{suffix}.png")
    page.keyboard.press("Escape")
    page.get_by_role("link", name="Board", exact=True).first.click()
    page.wait_for_timeout(1200)
    page.screenshot(path=out / f"board-{suffix}.png")
    page.get_by_role("link", name="Dashboard", exact=True).first.click()
    page.wait_for_timeout(1200)
    page.screenshot(path=out / f"dashboard-{suffix}.png", full_page=True)


def main() -> None:
    base, out = sys.argv[1].rstrip("/"), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    import conftest
    conftest.BASE_URL = base
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for scheme in ("light", "dark"):
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme=scheme)
            shoot(ctx.new_page(), out, scheme)
            ctx.close()
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, color_scheme="light")
        page = ctx.new_page()
        login(page, "admin")
        wait_list(page)
        page.wait_for_timeout(800)
        page.screenshot(path=out / "list-mobile.png")
        browser.close()
    print(f"screenshots written to {out}")


if __name__ == "__main__":
    main()
