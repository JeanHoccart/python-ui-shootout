# Helpdesk: FastAPI + Jinja2 + htmx

This is the HTML reference implementation with no Python UI framework. The server renders
everything with Jinja templates and partials, htmx swaps the fragments, and the htmx SSE
extension pushes live updates. Bootstrap 5.3 provides the components and theming.

| | |
|---|---|
| Stack | FastAPI 0.159.0, uvicorn 0.54.0, Jinja2 3.1.6, htmx 2.0.11 (vendored) |
| Port | 8606 (`PORT` overrides it) |
| Start | `./run.sh` (production mode: one uvicorn worker, no reload, no debug) |
| Build step | none: every asset is committed under `app/static/vendor/` |
| Database | `$HELPDESK_DB`, default `.data/helpdesk.db` (`python3 ../../data/seed.py .data/helpdesk.db`) |

Acceptance suite on a freshly seeded database: **48 passed, 1 failed**. The one failure,
`test_customer_type_ahead_and_email_prefill`, comes from the test data, not the app: the seed
has no customer matching `emm`. See [TEST-ISSUES.md](TEST-ISSUES.md).

## Structure

```
run.sh                     uv sync --frozen, then uvicorn app.main:app
app/
  main.py                  app, signed-cookie sessions, static files, login redirect, no-store
  db.py                    one sqlite3 connection per request, BEGIN IMMEDIATE writes
  auth.py                  SHA-256 password check, current_user dependency
  tickets.py               all SQL: ListQuery (the URL state), list/board/dashboard queries,
                           writes with one ticket_events row per changed field, delete/restore
  live.py                  PRAGMA data_version watcher -> SSE "changed" event to every browser
  templating.py            Jinja filters: relative time, <mark> highlight, initials, numbers
  routes/
    session.py             /login, /logout, /events (SSE), /partials/nav
    pages.py               /tickets (full page or fragment), infinite scroll, bulk status
    panel.py               ticket panel, inline field saves, replies, delete/undo,
                           attachments, customer type-ahead, New ticket
    board.py               /board, card moves
    dashboard.py           /dashboard, chart geometry for the server-rendered SVG
    export.py              background CSV job + polled progress bar
  templates/
    base.html, shell.html  document, sidebar, top bar, panel slot, toasts, New ticket modal
    tickets.html, board.html, dashboard.html, login.html, macros.html
    partials/              every fragment htmx swaps (rows, list_update, panel, panel_live, ...)
  static/
    css/app.css            the only hand-written CSS
    js/app.js              the only hand-written JS
    vendor/                htmx, htmx-ext-sse, idiomorph, Bootstrap, Bootstrap Icons, Inter
tests/                     pytest unit + HTTP tests (TestClient, no browser): `uv run pytest`
screenshots/               taken with acceptance/screenshots.py
```

## How it works (the htmx patterns used)

- **The URL is the state.** `ListQuery` parses and rebuilds view, search, status, priority,
  assignee and sort. The server, not the client, sets the browser URL with `HX-Push-Url`. It
  builds the new URL from `HX-Current-URL`, so changing a filter keeps the open ticket and
  opening a ticket keeps the filters. `historyCacheSize: 0` makes Back and Forward re-fetch the
  page from the server, so a restored page never shows stale counts.
- **One filter form.** Status toggles (real `<button aria-pressed>` driving hidden checkboxes),
  the Priority and Assignee checkbox dropdowns, and Sort all live in `<form id="filters">`. Its
  `hx-trigger="change"` fetches `/tickets`, which returns the new `<tr>`s for `#rows` and
  updates the status counts, the result count and the filter badges out of band. Search is
  `hx-trigger="input changed delay:250ms"` with `hx-include="#filters"`.
- **Infinite scroll.** The last row is a sentinel `<tr hx-trigger="intersect once" hx-swap="outerHTML">`
  that loads the next 50 rows.
- **Ticket panel.** Subject links have a real `href` (middle-click works) and
  `hx-get="/tickets/{id}/panel"`. Each field posts on `change` (and on Enter for text). The
  server saves only the field named in `HX-Trigger-Name`, but validates every field it receives.
  Invalid input returns 422 (configured to swap), shows the error next to the field and keeps the
  typed value. "Saved" is swapped out of band into a `role="status"` element.
- **Live updates.** One asyncio task polls `PRAGMA data_version` every 250 ms. That value
  changes on any commit by any connection, including another process, so live updates also work
  when another process writes to the same SQLite file. On a change, every browser receives an SSE
  `changed` event. Each live region declares `hx-trigger="sse:changed"` and re-fetches itself:
  the sidebar counts, the list rows (as many as the user has scrolled to, with their checked
  boxes), the status counts, the open panel, the board and the dashboard. Swaps use the
  **idiomorph** extension (`morph:innerHTML`) with `ignoreActiveValue`. Scroll position,
  focus and a half-typed value survive the refresh. The reply box is outside the refreshed
  region, so unsent text is never touched.
- **New ticket.** A Bootstrap modal holds a multipart htmx form. Errors come back as
  out-of-band swaps into the error slots, so typed values and chosen files stay. On success the
  response swaps the new ticket's panel in out of band, adds a toast and sends
  `HX-Trigger: ticket-created`, which closes the modal. The customer combobox is the htmx
  "active search" pattern (`hx-get="/customers" hx-trigger="input changed delay:150ms"`),
  plus about 40 lines of JS for keyboard selection and e-mail prefill.
- **Export.** `POST /export` starts an asyncio job (500-row chunks, 100 ms sleep after each,
  database reads in a worker thread, so nobody else waits). It returns the htmx "progress bar"
  pattern, polled with `hx-trigger="load delay:200ms"`. When the job is done, the response
  restores the button and sends `HX-Trigger: helpdesk:download`. JS then navigates to the
  `Content-Disposition: attachment` URL.
- **Delete / Undo.** The ticket and its events, comments and attachments are copied into an
  in-memory undo store (10 min) and deleted from SQLite. Undo re-inserts every row with its
  original id.
- **Charts.** These are plain SVG generated by Jinja from geometry computed in
  `routes/dashboard.py`, with no chart library. They follow the theme through CSS variables
  and are re-rendered by the same live refresh.

## Libraries added and why

All files are vendored under `app/static/vendor/` with the version in the file name. Nothing
loads from a CDN.

| Library | Version | Why |
|---|---|---|
| htmx | 2.0.11 | required |
| htmx-ext-sse | 2.2.4 | live updates (`sse-connect`, `hx-trigger="sse:changed"`) |
| idiomorph (htmx extension) | 0.7.4 | morph swaps, so live refreshes keep focus, typed values and scroll |
| Bootstrap (CSS + bundle JS) | 5.3.8 | components (dropdowns, modal, offcanvas sidebar, toasts, forms, tables), built-in dark mode via `data-bs-theme` |
| Bootstrap Icons (webfont) | 1.13.1 | icons for views and actions |
| Inter (variable, latin subset) | 5.3.0 (@fontsource-variable) | a UI font that looks the same on every OS (OFL licence included) |

Python: `fastapi`, `uvicorn`, `jinja2` (pinned by the brief), `itsdangerous` 2.2.0 (Starlette's
signed session cookie) and `python-multipart` 0.0.32 (form and file uploads). Dev only:
`pytest`, `httpx`.

I did not use Alpine.js or SortableJS. The behaviour that needs JS is small and specific, and
native HTML5 drag-and-drop between four columns takes about 20 lines.

## Custom CSS and JS (hand-written)

| File | Lines (non-blank, non-comment) | What |
|---|---|---|
| `app/static/css/app.css` | **401** | Bootstrap variable overrides (palette, dark theme), app frame (sidebar, top bar, panel split), pills and avatars, list table and its two-line narrow layout (a container query), panel, board, dashboard tiles and SVG chart styling, mobile tweaks |
| `app/static/js/app.js` | **208** | theme switcher (light/dark/system, `localStorage`), Ctrl/⌘+K, Escape closes the panel, status toggle buttons → hidden checkboxes, selection + bulk bar, live character counters, Bootstrap toast init, modal open/close/reset, customer combobox keyboard + choose, drop zone + 5 MB check, board drag-and-drop |
| `templates/base.html` inline | 6 | apply the remembered theme before first paint |
| `hx-on` attributes | 3 | `preventDefault` on the search form, reset the reply after sending |

Everything else is htmx attributes in the templates: 782 lines of Jinja across 22 templates.

## Deviations

- **No functional deviation.**
- Undo snapshots and export jobs live in process memory. `run.sh` starts one worker, which
  is what the spec asks for. Several workers would need a shared store, for example a side
  table or Redis. Live updates already work across processes, because they watch the SQLite
  file itself.
- When the dashboard is open, search does not filter it (the dashboard has nothing to filter).
  Pressing Enter in the search box there opens the ticket list with that search. On the list
  and on the board, search applies as you type.
- `test_customer_type_ahead_and_email_prefill` fails on the provided seed. This is a data issue
  (no customer name contains `emm`), described in TEST-ISSUES.md. The same test logic passes
  with `ali`.

## Notes for a reviewer from the htmx / FastAPI community

- **Hypermedia first:** links have real `href`s, the login and sign-out forms are plain HTML
  forms, and the server owns URLs (`HX-Push-Url`) and history (`historyCacheSize: 0`,
  `historyRestoreAsHxRequest: false`, so Back gets a full page from the server).
  `disableInheritance: true` keeps every htmx attribute local to its element. Out-of-band
  fragments are wrapped in `<template>` so they parse next to `<tr>` content.
- **No template-fragment library.** Each fragment is a partial template `include`d by its
  full page, so a page and its fragments cannot drift apart. `jinja2-fragments` would have
  been the other common choice.
- **FastAPI idioms:** sync endpoints run in the threadpool for SQLite work. An async
  dependency (`form_data`) reads repeated form keys. `LoginRequired` turns into a 303, or into
  `HX-Redirect` for htmx requests. A middleware sets `Cache-Control: no-store` and
  `Vary: HX-Request`, because one URL can return either a full page or a fragment.
- **Accessibility:** the list is a real `<table>`. It carries explicit ARIA table roles so it
  keeps its semantics when a container query restyles it into two-line rows (on phones, or
  beside the open panel). Other details: a `role="group"` of `aria-pressed` buttons for status,
  labelled controls everywhere, `aria-current` in the sidebar, the combobox/listbox pattern
  with `aria-activedescendant`, a skip link and visible focus rings.
- **Security:** the session cookie is signed by itsdangerous and HttpOnly, with SameSite=Lax as
  the CSRF defence for this same-site app. Jinja autoescapes, and search highlighting escapes
  before inserting `<mark>`. The server refuses delete for agents (403). Downloads are
  checked against the ticket id.
- Run the unit and HTTP tests with `uv run pytest` (they seed their own database under `.scratch/`).
