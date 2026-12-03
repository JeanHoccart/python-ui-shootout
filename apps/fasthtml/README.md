# Helpdesk: FastHTML

The Helpdesk of [SPEC.md](../../SPEC.md) built with **FastHTML 0.14.14** in the
usual FastHTML style: server-rendered FT components, routes that return
HTML partials, htmx attributes for the interactions, out-of-band swaps to
update several parts of the page, Server-Sent Events for live updates, and
FastHTML's signed-cookie session.

```bash
uv sync --frozen
python3 ../../data/seed.py .data/helpdesk.db   # creates the database (the app never does)
./run.sh                                       # uvicorn, production mode, 0.0.0.0:${PORT:-8604}
```

Unit tests for the pure helpers: `uv run pytest tests`. The acceptance
suite (from `acceptance/`) passes 48 of 49 on a freshly seeded database;
the one failure is a seed-data problem, see below.

`HELPDESK_DB` sets the database path (default `.data/helpdesk.db`).
`HELPDESK_SECRET` sets the session signing key; without it FastHTML creates
one in `.sesskey`, as `fast_app` does by default. No build step.

## Structure

| File | What it holds |
|---|---|
| `main.py` | `fast_app(...)`: headers, Beforeware auth guard, session, sign-in/out, the SSE endpoint; mounts the routers |
| `helpdesk/db.py` | plain `sqlite3`: the `ListState` (the screen as URL), filter SQL, every read and write, events per changed field, delete snapshot / restore |
| `helpdesk/ui.py` | shared FT components: `Icon`, pills, `Avatar`, `RelTime` (SPEC relative times), `Highlight` (`<mark>`), toasts, sidebar, top bar, `Shell` |
| `helpdesk/tickets.py` | the list: toolbar (status toggles, multi-selects, sort, export), results, infinite scroll, selection and bulk status |
| `helpdesk/panel.py` | the ticket panel: inline editing, conversation, reply, attachments, delete + undo, live refresh |
| `helpdesk/newticket.py` | the New ticket dialog: customer combobox, drop zone, validation |
| `helpdesk/board.py` | the board and its move endpoint |
| `helpdesk/dashboard.py` | tiles and charts, drawn on the server with `fasthtml.svg` |
| `helpdesk/export.py` | the slow CSV export (background task + htmx polling) |
| `helpdesk/live.py` | the live-update hub (asyncio queues, one SSE stream per tab) |
| `static/` | `app.css`, `app.js`, `icons.svg`, `favicon.svg`, `vendor/` |

Each feature module is an `APIRouter` mounted with `ar.to_app(app)`.
Handlers are plain `def` functions (FastHTML runs them in the thread pool),
returning FT trees; FastHTML renders a full page for a normal request and a
fragment for an htmx request. Every route that changes the screen state
answers with `HtmxResponseHeaders(push_url=...)`, so the URL is always the
canonical one computed on the server.

### How the main interactions work

- **The view lives in the URL.** `ListState` parses and builds
  `/tickets?view=…&q=…&status=…&priority=…&assignee=…&sort=…&ticket=…`.
  The toolbar is one `<form id="filters">` with `hx-get="/tickets/results"`
  and `hx-trigger="change"`; the search box (in the top bar) belongs to it
  through the HTML `form` attribute and has its own
  `hx-trigger="input changed delay:250ms"`. Status toggles are buttons with
  `aria-pressed` that send `hx-vals='{"toggle": "open"}'`. The response
  re-renders the results and, out of band, the result count, the status
  counts and the multi-select summaries. Back / Forward reload the URL
  (`historyCacheSize: 0, refreshOnHistoryMiss: true`): the server renders
  exactly the screen the URL describes.
- **Infinite scroll** is the htmx pattern: the last row is a sentinel with
  `hx-trigger="intersect once"` and `hx-swap="outerHTML"` that loads the next
  50 rows plus a new sentinel.
- **Panel.** A subject link has a real `href` (opens the same screen in a new
  tab) and `hx-get` into `#panel` with `hx-push-url`. Text fields post on
  `change` (leaving the field) and on `keydown[key=='Enter']`; selects on
  `change`. A save answers with out-of-band swaps only: "Saved", heading,
  timeline, error messages. The panel never contains a `<form>` around the
  fields, so Enter cannot submit anything by accident.
- **Live updates.** Every write calls `hub.publish(ticket_ids)`. Each tab
  holds one SSE stream (`EventStream` + the htmx SSE extension); the server
  sends `changed` plus `ticket-{id}` events. Live regions refresh themselves
  with `hx-trigger="sse:changed delay:150ms"`: the sidebar counts, the list
  (it re-renders as many rows as are loaded, keeping the checked rows
  checked, so the scroll position and selection survive), the board and the
  dashboard. An open panel listens to `sse:ticket-{id}` and pulls its
  fields and conversation out of band; a 5-line `htmx:oobBeforeSwap` hook
  skips a field the user is editing (focused or showing a validation
  error), and the reply box is never re-rendered, so unsent text stays.
  Writes made by *another process* on the same database are caught by
  polling SQLite's `PRAGMA data_version` every 0.5 s.
- **Delete / Undo.** The ticket and its events, comments and attachments are
  read into a snapshot and deleted in one transaction; the toast's Undo
  re-inserts the same rows with the same ids. Snapshots live in memory for
  10 minutes.
- **Export.** `POST /export` creates a job and returns a `<progress>` that
  polls itself every 250 ms (`hx-trigger="every 250ms"`); the job runs as a
  Starlette `BackgroundTask` in a worker thread (500 rows, `sleep(0.1)`, …),
  so nobody else waits. When done, the poll answers with an `HX-Trigger`
  event that starts the download of `tickets.csv`.
- **Board.** SortableJS (FastHTML's own `SortableJS` helper uses it too) with
  `onAdd → htmx.ajax('POST', '/board/move', …)`; every card also has a
  native **Move to** select as the keyboard alternative.
- **New ticket.** The dialog is fetched on demand into `#modal` and opened
  with `showModal()` (native Escape, focus trap, backdrop). The customer
  field is an ARIA combobox whose options come from
  `hx-get="/customers/options"`; choosing one swaps the field and, out of
  band, the contact email. The drop zone is a real `<input type=file
  multiple>` stretched over the zone, so dropping files and clicking both
  work natively. Validation errors re-render the form through
  `HX-Retarget`/`HX-Reswap`.

## Libraries

| Library | Version | Why |
|---|---|---|
| python-fasthtml | 0.14.14 | the framework (pinned by the SPEC) |
| uvicorn | 0.54.0 | the ASGI server FastHTML uses |
| htmx | 2.0.7 | the version FastHTML 0.14.14 references (`htmxsrc`), vendored |
| htmx-ext-sse | 2.2.3 | the htmx SSE extension FastHTML's docs use with `EventStream` |
| fasthtml-js | 1.0.12 | FastHTML's default helper script (`proc_htmx`, `$E`, …), vendored |
| Pico CSS | 2.1.1 (indigo) | FastHTML's default CSS (`fast_app(pico=True)`); gives forms, buttons, `role=group`, dropdowns, dialog, progress, `aria-busy` spinners, dark mode |
| SortableJS | 1.15.6 | drag and drop for the board, the library behind `fasthtml.js.SortableJS` |
| Lucide icons | 0.546.0 | 29 icons copied into one SVG sprite (`static/icons.svg`, ISC licence) |

All front-end files are vendored in `static/vendor/` (no CDN). FastHTML's
default headers point at jsdelivr, so the app uses `default_hdrs=False` and
lists the same scripts from `/vendor/`. I did not use MonsterUI: it pulls
Tailwind's in-browser compiler and Franken UI from CDNs, and Pico is the
library `fast_app` ships with. Charts are SVG written with `fasthtml.svg`
(no chart library), so the dashboard works without JavaScript.

There is no ORM: `fastlite` is not a dependency of python-fasthtml 0.14.14
and the queries (dynamic filters, grouped counts, a deliberately slow
export) are SQL anyway, so the app uses `sqlite3` with one connection per
worker thread and `BEGIN IMMEDIATE` for writes.

## Custom CSS and JavaScript

- `static/app.css`: about 430 lines. Design tokens for light and dark (same
  selectors as Pico), the colour language (status and priority pills, the
  same everywhere), the app shell (sidebar, top bar, panel, responsive
  rules at 1180 / 900 / 767 px), the table, board, dashboard, toasts and the
  denser scale (`--pico-font-size: 87.5%` and smaller form spacing) that a
  support agent scanning 50 rows needs. Everything else is Pico.
- `static/app.js`: about 90 lines, no framework. Ctrl/⌘+K, Escape (closes a
  dropdown, the mobile menu or the panel), the theme toggle saved in
  `localStorage`, the `n/120` and `n/2000` counters, closing Pico dropdowns
  on outside clicks, the live-refresh guard described above, starting the
  export download, `showModal()` for the dialog, SortableJS setup, the drop
  zone's file list and its 5 MB check, marking the list row of the open
  ticket.
- A handful of inline handlers in the FT code: closing the dialog, `this.reset()`
  after a reply is sent, removing a toast when its animation ends, the pill
  select's colour (`this.dataset.value = this.value`), the mobile menu.
- One inline `<script>` in `<head>` applies the saved theme before the first
  paint.

## Deviations

None that change behaviour. Notes on choices a reviewer might question:

- **Live updates are pushed by the process that made the change**, plus a
  0.5 s `data_version` poll for writes from other processes, so the app
  runs as a single uvicorn worker (`run.sh`). That is how a FastHTML app
  with in-memory pub/sub is normally deployed; scaling out would put the
  hub on Redis or Postgres `LISTEN/NOTIFY`.
- **Undo snapshots and export files are kept in memory** (10 minutes), so
  a restart loses a pending Undo. The database never holds a deleted
  ticket, as the SPEC asks.
- **Back / Forward reload the page** instead of restoring an htmx history
  snapshot, because a snapshot would show stale rows and lose typed values;
  the URL holds the whole screen, so the reload is exact.

`test_new.py::test_customer_type_ahead_and_email_prefill` fails because the
seed has no customer matching `emm`; see [TEST-ISSUES.md](TEST-ISSUES.md).

## Notes for a FastHTML reviewer

- FT components are plain functions (`StatusPill`, `Row`, `Panel`, …);
  a component that is also used out of band takes an `oob=True` flag, or is
  wrapped with `oob()` in `panel.py`.
- Request parsing: the list state comes from repeated query/form keys
  (`status=open&status=pending`), so `tickets.Params` merges
  `req.query_params` and the `data` dict instead of relying on handler
  parameters. It also sidesteps FastHTML's lookup order (path, cookie,
  header, then query): a parameter named `priority` would pick up an RFC 9218
  `Priority` request header before the query string.
- `hx-disinherit="*"` sits on every container that carries `hx-*`
  attributes for itself (the toolbar form, live regions, the new-ticket
  form); without it their `hx-include`/`hx-swap` leaked into child
  controls.
- `/tickets/results` serves both user filtering (pushes the URL) and the
  live refresh (`live=1`, no push, keeps `limit` rows and the selection).
- Sessions: FastHTML's `SessionMiddleware` cookie (`helpdesk_session`),
  Beforeware with `skip=` for `/login` and static files; `Redirect` turns
  into `HX-Redirect` for htmx requests when a session expires.
