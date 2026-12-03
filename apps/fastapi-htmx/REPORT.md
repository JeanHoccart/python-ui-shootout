# Final report: fastapi-htmx (port 8606)

**Suite on a freshly seeded database: 48 passed, 1 failed, 0 errors.** The result was the same
on four consecutive fresh runs, about 60 s each.

- `test_new.py::test_customer_type_ahead_and_email_prefill`: the test's own precondition fails.
  The deterministic seed has no customer matching `emm`. The same test body passes with `ali`.
  Details in TEST-ISSUES.md.

**Deviations:** none in behaviour. Notes:
- Undo snapshots and export jobs are kept in process memory, so the app runs with one worker,
  as `run.sh` does.
- Live updates already work across processes: they watch SQLite's `PRAGMA data_version`.
- On the dashboard, search runs on Enter and opens the filtered list. On the list and the board
  it applies as you type.

**Suspected test bugs:** only the `emm` precondition above.

**Implementation:**
- Jinja full pages and partials. htmx does filtering, infinite scroll, inline saves, the
  type-ahead and the export progress bar.
- The server owns the URL through `HX-Push-Url`, built from `HX-Current-URL`. History is
  re-fetched from the server.
- One SSE `changed` event drives every live region through `hx-trigger="sse:changed"`, with
  idiomorph morph swaps so focus, typed text and scroll position survive.
- Bootstrap 5.3 handles components and dark mode, with Bootstrap Icons and Inter, all vendored.
- Hand-written code: 208 lines of JS and 401 lines of CSS (counted without blank or comment lines).

**Surprises:**
- Bootstrap's modal ignores Escape while it is fading in. Playwright presses Escape right after
  the dialog becomes visible, so I removed the fade.
- An htmx filter like `change[this.value]` silently prevented the request from being sent.
- Out-of-band elements must be wrapped in `<template>` when the main content is `<tr>` rows,
  or the HTML parser drops them.
- The list needs explicit ARIA table roles because CSS turns it into two-line rows when the
  panel is open or on phones.
- Polling `PRAGMA data_version` makes cross-process live updates very cheap.
