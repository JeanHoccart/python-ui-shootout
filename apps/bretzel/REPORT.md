# Report — Helpdesk on Bretzel 0.1.0a4 (port 8607)

**Suite on a freshly seeded database: 50 passed, 0 failed, 0 errors**
(73.9 s). It was green on three consecutive fresh-seed runs.

**Deviations:** none; no test is excluded. Documented choices (README): views
are paths (`/tickets/mine`) with search/filters/sort/ticket as query
parameters; with the panel open the list drops its Customer and Assignee
columns (shown in the panel); the 5 MB limit is enforced server-side; Undo
snapshots live in process memory.

**Suspected test bugs:** none, so no TEST-ISSUES.md.

**Surprises about the framework:**

- The good: typed `PageState` with `URL = {…}` gave shareable views and a
  working Back button with no code; one `AppState` counter plus
  `broadcast=[Rev]` on each zone gave every live update in section 11;
  drag and drop, combobox, dialog, charts and the export progress
  (`@background` + `ui.interval`) worked first time. Error messages for
  invalid theme values are excellent.
- The rough: several gaps needed escape hatches — no infinite-scroll/"on
  visible" event (htmx `intersect` trigger via `attrs`), no action button on
  `ui.notification` (custom Undo toast), no global shortcuts (one `window`
  listener for Ctrl+K/Escape), no inline rich text for `<mark>` (escaped
  `ui.html`).
- Bugs found: the sidebar badge is excluded from the link's accessible name;
  sidebar highlight is a path-prefix match; the checkbox's drawn box
  intercepts clicks on the real input (Playwright `check()` fails until
  re-themed); `@download` ignores path parameters (attachments and the CSV
  went through a FastAPI router); `file_upload` size errors are hard-coded
  English and drop the file silently.
- Concurrency: three quick checkbox ticks raced on one `PageState`;
  `State.lock()` fixed it.

Custom code: no stylesheet, ~15 lines of inline JS. Everything is detailed
in FRAMEWORK-NOTES.md (25 entries).
