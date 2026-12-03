# Helpdesk — Reflex 0.10.0

The shared Helpdesk spec (`SPEC.md`), built with **Reflex 0.10.0**: Python state
classes on the server, a React (React Router 8 + Vite) frontend compiled from Python,
Radix Themes components, all on **one port (8603)**.

```bash
./build.sh            # once: uv sync, compile the app, build the frontend bundle
./run.sh              # production server on 0.0.0.0:${PORT:-8603}
```

`HELPDESK_DB` points at the SQLite file (default `.data/helpdesk.db`, created with
`python3 ../../data/seed.py .data/helpdesk.db`). Build and run with the same `PORT`:
the port is compiled into the frontend's `env.json`.

**Acceptance suite on a freshly seeded database: 48 passed, 1 failed.** The failure is
`test_customer_type_ahead_and_email_prefill`, which stops at its own first assertion
because no seeded customer contains `emm` (see [TEST-ISSUES.md](TEST-ISSUES.md)).
`uv run pytest` here runs 6 unit tests of the display rules and the SQL.

## Structure

```
rxconfig.py            Radix Themes plugin (indigo / slate), sitemap plugin off, telemetry off
helpdesk/
  helpdesk.py          rx.App, the 5 routes and their on_load handlers, /files/{id} (Starlette)
  state.py             all state: AppState → ListState, PanelState, NewTicketState,
                       BoardState, DashboardState; typed dataclass rows
  db.py                every SQL query and write (plain sqlite3, one transaction per write)
  live.py              change notifications for live updates
  fmt.py               display rules: relative times, highlighting, colours, initials
  ui.py                pills, avatars, times + 3 tiny custom components (see below)
  shell.py             sidebar, top bar, theme and user menus, mobile drawer
  tickets.py           the list page          panel.py      the ticket panel
  new_ticket.py        the New ticket dialog  board.py      the board
  dashboard.py         the dashboard          login.py      sign-in
assets/app.css         9 lines of CSS (below)
assets/favicon.svg
tests/test_rules.py    unit tests (pytest), run against a temporary seeded database
```

### How the Reflex pieces are used

- **State.** `AppState(rx.State)` holds the signed-in user (from an `rx.Cookie`
  carrying an HMAC-signed user id), the sidebar counts, the top-bar search and the
  live-update watcher. Each screen is a substate, so it reads the user and search
  directly. Computed vars (`@rx.var`) derive the labels: result count, counters,
  summaries, chart title. Rows sent to the browser are typed `dataclasses` (`Row`,
  `Card`, `Entry`…), so `rx.foreach` and attribute access are typed end to end.
- **The URL is the source of truth.** Filters, search, sort, view and the open
  ticket are query parameters (`/tickets?view=mine&status=open,pending&q=vpn&ticket=42`).
  An event handler applies a change and returns `rx.redirect(url)`. The page's
  `on_load` reads `self.router.url.query_parameters` back, and only re-queries what
  changed. Reflex fires `on_load` on every location change, so Back/Forward, a shared
  link and a reload all restore the same screen. Subjects are plain `rx.link`s to
  `…&ticket=42`, so opening a ticket is ordinary client-side navigation, and the
  list's DOM (and so its scroll position) stays untouched.
- **Components.** Radix Themes throughout: `rx.table` (a real `<table>` with sticky
  headers), `rx.badge` pills, `rx.select` styled as soft, rounded pills in the panel,
  `rx.popover` + `rx.checkbox` for the Priority/Assignee multi-selects, `rx.dialog`,
  `rx.menu`, `rx.card`, `rx.progress`, `rx.skeleton`, `rx.spinner`, `rx.callout`,
  `rx.avatar`, `rx.tooltip`. `rx.toast` (sonner) shows notifications, including the
  **Undo** action (`action={"label": "Undo", "on_click": PanelState.undo_delete(id)}`).
  `rx.recharts` draws the bar and area charts, `rx.icon` (lucide, bundled) the icons,
  and `rx.color_mode` plus `set_color_mode` the Light/Dark/System menu. The theme
  follows the system by default and Reflex remembers the choice in `localStorage`.
- **Inputs.** Controlled `rx.input`/`rx.text_area` become Reflex's `DebounceInput`.
  The search uses 250 ms (`rx.debounce_input(..., debounce_timeout=250)`), the
  customer combobox 0 ms. Enter in the panel's Subject submits an `rx.form`.
  Leaving a field saves through `on_blur`.
- **Uploads.** `rx.upload` (react-dropzone) with `max_size=5 MB`. Files stay in the
  browser until **Create ticket**, whose click chains
  `[NewTicketState.start_creating, NewTicketState.create(rx.upload_files("new-ticket"))]`.
  The create handler receives the fields from state and the files as
  `list[rx.UploadFile]`, and checks the size again on the server.
- **Background tasks.** `@rx.event(background=True)` runs the CSV export (chunks of
  500 rows, `await asyncio.sleep(0.1)` each, progress pushed with `async with self:`,
  then `rx.download(data=…, filename="tickets.csv")`). It also runs the per-tab
  live-update watcher. Neither blocks other users.
- **API route.** Attachments are served by a small Starlette app passed as
  `api_transformer` (`/files/{id}`, checks the session cookie, sends the original
  name and content type). The panel links to it with `rx.link(..., reload_document=True)`
  so React Router does not intercept the download.

### Live updates (SPEC section 11)

Reflex offers three tools here: shared state, background tasks and polling. This
app uses **background tasks woken by an in-process signal**:

1. Every write calls `live.bump()`, which increments a revision and sets an
   `asyncio.Event`.
2. When the app shell mounts, each tab starts `AppState.watch_changes`, a background
   task that waits on that event (no polling, no traffic while nothing changes).
   When it fires, the task takes the state lock (`async with self:`) and refreshes
   whatever this tab shows: sidebar counts, then the list (as many rows as are
   loaded, so the scroll position holds), the board or the dashboard, and the open
   panel. Drafts the user is typing are kept, and so is the selection. Reflex sends
   the resulting delta over the tab's websocket.
3. A lifespan task polls SQLite's `PRAGMA data_version` every second, so writes made
   by *another process* on the same database also reach every tab, within about
   1 s.
4. A watcher ends when its tab's websocket is gone
   (`app.event_namespace.token_to_sid`) or a newer watcher replaces it.

I chose this over `rx.SharedState` because every user sees a *different* projection
(their own view, filters, scroll depth). A shared var would still need each tab to
re-query its own data. The in-process event assumes one backend worker, which is
what Reflex runs without Redis. With Redis and several workers, each worker's
`data_version` poll would still catch the other workers' writes within a second.
The Undo snapshots (below), however, live in one process's memory.

## Libraries

Only `reflex==0.10.0` (with its own component packages: Radix Themes, recharts,
sonner, lucide, react-dropzone) and `pytest` for the unit tests. No other Python or
JS dependency was added. The JS dependencies are pinned by Reflex's lock file
(`reflex.lock/`). `granian` is the ASGI server Reflex itself uses in production.

## Custom CSS and JS (all of it)

- **CSS, `assets/app.css`, 9 lines.** Tabular numbers (`.tabular`), ellipsis
  (`.truncate`), the `<mark>` highlight colour (a Radix amber token), the
  `table-layout: fixed` of the ticket table, and three column-visibility classes
  (hide columns below 768 px / 1200 px and beside the open panel). Everything else
  is Radix Themes props and Reflex style props (including two
  `@media (max-width: 767px)` style dicts for the mobile drawer and panel).
- **JS, 3 snippets, about 20 lines in all, written from Python:**
  - `ui.KeyboardShortcuts`: a component whose `add_hooks` registers one `keydown`
    listener. **Ctrl+K / ⌘K** focuses the search, and **Escape** clicks
    *Close panel* when no dialog or menu is open. It runs in the browser, so
    keystrokes never travel to the server, as they would with
    `rx.window_event_listener`.
  - `ui.CTRL_ENTER_SUBMITS`: a one-line `onKeyDown` on the Reply text area
    (`requestSubmit()` on Ctrl/⌘+Enter). Reflex's `enter_key_submit` sends on plain
    Enter, which a reply box should not do.
  - Event-trigger specs for DOM events Reflex declares without useful arguments:
    `on_scroll`/`on_scroll_end` report `scrollTop`/`scrollHeight`/`clientHeight`
    (infinite scroll), and `on_drag_start`/`on_drag_over`/`on_drop` exist for the
    board's HTML drag and drop. These are Python declarations (`ui.ScrollBox`,
    `ui.DragItem`, `ui.DropZone`), not handwritten JS.

## Production mode and build size

- `build.sh` runs `uv sync --frozen` and then `reflex export --frontend-only --no-zip
  --env prod`. That compiles the Python components to JSX and runs the React Router
  / Vite production build into `.web/build/client`. It takes about 11 s once the
  tooling is cached. Reflex's own tooling (bun) goes to `./.reflex` (`REFLEX_DIR`),
  not to the home directory.
- `run.sh` starts **Granian with one worker, serving the backend (websocket, uploads,
  `/files`) and the built frontend on the single port**. This is what
  `reflex run --env prod --single-port` does internally, but that command recompiles
  and rebuilds the frontend on every start (8 s here). `run.sh` therefore sets the
  two environment variables Reflex sets for its own worker (`__REFLEX_SKIP_COMPILE`,
  `__REFLEX_MOUNT_FRONTEND_COMPILED_APP`) and starts Granian directly. Startup takes
  under 2 s. Running `reflex run --env prod --single-port --frontend-port 8603` also
  works if you prefer the official command.
- **Built frontend size:**
  - **`.web/build/client` is 3.2 MB of files** (2.4 MB JS, 0.7 MB CSS, 0.9 MB
    precompressed `.gz`). It is 16 MB on disk because the build emits one tiny chunk
    per lucide icon (1,775 files, 3,280 with their `.gz` copies), and each file
    takes at least one disk block.
  - **What a browser downloads:** sign-in plus the ticket list is **392 KB** over the
    wire (60 files). Visiting every page brings it to **570 KB**. The largest pieces
    are the Radix Themes stylesheet (83 KB gzipped) and the dashboard chunk with
    recharts (168 KB gzipped, loaded only on `/dashboard`).

## Deviations

- **Port and process model.** Single port as asked. `run.sh` launches Granian
  directly, using two Reflex-internal environment variables, instead of
  `reflex run --env prod --single-port` (see above). Those variables are internal
  to Reflex and could change in a later version.
- **"Next.js export".** Reflex 0.10 no longer uses Next.js. Its frontend is React
  Router 8 + Vite, and `reflex export --frontend-only` is the current equivalent.
- **Attachment validation before Create.** A file over 5 MB is refused by the drop
  zone (the error appears at once) and again by the server. While the error shows,
  **Create ticket** refuses to create (the spec: "nothing is created"). Dismissing
  the error lets the user go on without that file.
- **Customer required.** The dialog also says **Choose a customer** when none is
  picked. The schema requires a customer and the spec gives no message for it.
- No test is skipped or worked around. The one failing test is a seed-data problem
  (see `TEST-ISSUES.md`).

## Notes for a Reflex reviewer

- **Per-tab state size.** Infinite scroll appends to `ListState.rows`. Reflex sends a
  changed list var whole, so each extra page re-sends the rows already loaded. That
  is fine for the few hundred rows people scroll through. For someone who scrolls
  through all 10,000, a virtualised grid (AG Grid via a custom component, or
  `rx.data_editor`) with server-side paging would be the next step.
- **Checkboxes** in rows are *uncontrolled* (`default_checked` + a `key` that
  changes when the selection is cleared). With a controlled `checked`, the browser
  would wait a server round trip before the box toggles, and Playwright's `check()`
  verifies the state right after its click.
- **Dropzone rejections** send only `rejected.length()` to the server: the raw
  rejection records contain the `File`, which Socket.IO would ship as a binary
  attachment. Here that meant 6 MB, over its 1 MB limit, and the socket dropped.
- **CSV download** uses `rx.download(data=…)`, a data URL sent over the websocket
  (about 1.2 MB for 10,000 rows). For much larger exports, a streaming API route
  would be better.
- **Relative times** ("5 min ago") are computed by the server when data is (re)loaded.
  They do not tick on their own between changes.
- **Sessions** are an HMAC-signed user id in an `rx.Cookie` (the key comes from
  `HELPDESK_SECRET`, or else is generated into `.data/session.key`). The server
  re-reads the role from the database before a delete, so an agent cannot delete
  even by calling the event directly.
- **Undo.** A deleted ticket (with its events, comments and attachment BLOBs) is held
  in memory, not in the database, for 10 minutes. New tickets never reuse the id of a
  ticket that is waiting for Undo.
- `reflex init` writes an `AGENTS.md`/`CLAUDE.md`. They were removed: they only ask
  coding agents to install Reflex's agent plugin.
