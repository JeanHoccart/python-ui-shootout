# Final report — NiceGUI 3.18.0 (port 8602)

**Suite on a freshly seeded database: 48 passed, 1 failed, 0 errors** (same result on three runs in a row).

- `test_new.py::test_customer_type_ahead_and_email_prefill` fails on its own precondition: no seeded customer name contains "emm". This is a test/seed bug (see `TEST-ISSUES.md`). The same steps with "nor" pass against this app.

**What I did in this session.** The previous builder had left an almost complete app. I kept it and fixed:
- **Board drag and drop failed intermittently** (`test_board_follows`, depending on which cards were on screen). A drop that lands in the flex gap between two cards is ignored by SortableJS. Each card now sits in an item padded at the bottom, so every point of the card list accepts a drop.
- **Row checkboxes failed intermittently** (`test_bulk_set_status`, "Clicking the checkbox did not change its state"). QTable's `selected` is owned by the server, so the tick only appeared after a round trip. A one-line `js_handler` now also sets it in the browser right away.
- **Stale-page bug.** The nested panel route ran while `shell.page` still pointed at the previous, already deleted screen. This caused a NiceGUI warning, and a direct `/tickets/{id}` load did not hide the extra columns.
- **Visual fixes.** The panel's Send button was pushed off screen at 390 px and on the board. Indigo accents had poor contrast in dark mode. Spacing in the New ticket dialog was uneven. The sidebar background stopped short on the dashboard. Bar-chart labels went missing on mobile.
- Wrote the README and `TEST-ISSUES.md`.

**Deviations:** none.

**Surprises about NiceGUI.**
- In Quasar, `!important` utility rules sit in a late cascade layer. Overriding `text-primary` only works from an earlier layer (`@layer overrides`).
- Every QTable selection waits for a server round trip.
- The responsive `left_drawer(value=None)` asks the browser for its state when it connects. It logs a timeout if the tab closes quickly.
- On the plus side: `ui.sub_pages` with nested routes, `nicegui.Event` for pushing changes to every tab, and `make_sortable` covered the hard parts of the spec with very little code. The only added dependency is NiceGUI itself.
