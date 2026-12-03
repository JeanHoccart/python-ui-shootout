# Streamlit 1.66.1 — final report

**Suite on a freshly seeded database: 42 passed, 7 failed, 0 errors** (same result in three consecutive full runs).

Failing tests:

- `test_status_toggles_with_counts`, `test_status_counts_follow_search`, `test_the_view_lives_in_the_url`, `test_bulk_set_status`: `st.pills` renders the `aria-pressed` toggles in `role="toolbar"` (an ARIA subclass of `group`). The suite only matches `group`. With the role accepted, all four pass.
- `test_theme_control_exists`: Streamlit's System/Light/Dark switch lives in the Main menu and is only in the DOM while the menu is open.
- `test_ctrl_k_focuses_search`: the test first clicks `<body>`, which has zero height in a Streamlit page. Ctrl+K itself works.
- `test_customer_type_ahead_and_email_prefill`: the seed has no customer matching "emm", so it fails for every implementation.

**Deviations** (README): status group role; theme switch in the main menu; sidebar toggle named "Expand sidebar" (`test_narrow_screen` passes only because "Main menu" contains "Menu"); the panel is a modal right-side drawer (`st.dialog(position="right")`); panel choices are selectboxes, not pill dropdowns; subject counter counts untrimmed characters; "Saved" badge has no live region; Undo sits in an inline bar next to the toast; sign-in is a Starlette route on `st.App`; live updates come from a 1 s `data_version` poll rather than a push.

**Suspected test bugs** (TEST-ISSUES.md): the missing "emm" customer, group vs toolbar, the zero-height `<body>` click, and a theme control that only exists while its menu is open.

**Surprises:**

- Components v2 mounts inline (no iframe) with `--st-*` theme variables: a real accessible table and a drag-and-drop board took about 260 lines of JS.
- `bind="query-params"` uses `replaceState` (Back skips filter changes) and pills bind their label, so the URL is synced by hand.
- Widgets inside a dialog rerun only the dialog, so closing it after a save needs a flag and `st.rerun()`.
- A single-select segmented control is a radiogroup.
- `st.form` disables submit while uploads are in flight, which fixed an upload race.
