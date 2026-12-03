# Suspected test issues

Each entry: the test, why it fails for reasons other than the behaviour it
targets, and what it could check instead. The behaviour itself was verified
with scratch copies of these tests that change only the point described
(kept out of the repository; see "How the behaviour was checked" below).

## 1. `test_new.py::test_customer_type_ahead_and_email_prefill` — no customer matches "emm"

The test starts with `assert matches, "seed data should contain a customer matching 'emm'"`.
`data/seed.py` (deterministic, `random.Random(42)`) never produces a customer
named Emma: the 50 names are Alice Blanc … Victor Roux. The assertion fails
before the app is touched, for every implementation.

**Instead:** type a fragment that exists in the seed (for example `ali`,
which matches Alice Blanc / Alice Dubois / Alice Michel but not Ava Muller), or
derive the fragment from the first customer name in the database.

## 2. `test_list.py` status toggles — `role="group"` only, while ARIA `toolbar` is a group

Affects `test_status_toggles_with_counts`, `test_status_counts_follow_search`,
`test_the_view_lives_in_the_url`, `test_bulk_set_status` (the last two only use
the Status toggles to set up their scenario).

`conftest.status_toggle()` looks for `get_by_role("group", name="Status")`.
Streamlit's `st.pills(..., selection_mode="multi")` renders exactly what the
spec describes — four `<button aria-pressed>` toggles named `Open 2,110` … —
inside a container with `role="toolbar"` and `aria-label="Status"`. In WAI-ARIA,
`toolbar` is a subclass role of `group` (its superclass), so it *is* a group
named Status; Playwright's `get_by_role` simply does not match subclass roles.

**Instead:** accept either role, e.g.
`page.get_by_role("group", name="Status").or_(page.get_by_role("toolbar", name="Status"))`.

## 3. `test_shell.py::test_ctrl_k_focuses_search` — clicks `<body>`, which has no box in Streamlit

The test first clicks `locator("body")` at (5, 5) to put focus "anywhere". A
Streamlit page lays its app out in a positioned root, so `<body>` has a height
of 0 and Playwright waits forever for it to become visible ("element is not
visible"). The Ctrl+K shortcut itself works.

**Instead:** `page.mouse.click(5, 5)` (clicks whatever is there), or click a
visible heading, or skip the click (focus is already in the page after load).

## 4. `test_shell.py::test_theme_control_exists` — expects the control in the DOM while its menu is closed

Streamlit's theme switch (System / Light / Dark, remembered in the browser,
default follows the OS) lives in the app's main menu (the "⋮" button named
**Main menu**), where it is a `role="group"` named **Theme**. Menus are only
rendered while open, so `to_be_attached()` on a closed page finds nothing.
This is also listed as a deviation in the README.

**Instead:** if no theme control is attached, open a button whose name matches
`/menu/i` and look again.

## How the behaviour was checked

With the app running, copies of `test_list.py` (status toggle located by
`role="toolbar"`) and `test_shell.py::test_ctrl_k_focuses_search` (clicking a
heading instead of `<body>`) were run against the unchanged `conftest.py`:
all 11 tests passed, twice in a row.
