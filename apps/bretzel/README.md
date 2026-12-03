# Helpdesk — Bretzel

The Helpdesk of [SPEC.md](../../SPEC.md), built with
**[Bretzel](https://docs.bretzel-py.dev) 0.1.0a10** (from PyPI): server-driven
UI in typed Python, its own `ui.*` components and Tailwind theme, live updates
over SSE. No JavaScript build, no npm.

```bash
./build.sh        # once: uv sync, vendor Bretzel's assets, compile the stylesheet
./run.sh          # production server on 0.0.0.0:${PORT:-8607}
```

`run.sh` reads `HELPDESK_DB` (default `.data/helpdesk.db`, created with
`python3 data/seed.py apps/bretzel/.data/helpdesk.db`) and serves
`uvicorn helpdesk.main:app` with Bretzel in `mode="prod"`: compiled CSS,
minified runtime, vendored htmx/idiomorph/iconify and the bundled Lucide icon
set. The browser talks to no other host (checked with Playwright on every
page). `BRETZEL_SECRET_KEY` should be set in a real deployment (a fixed local
key is used otherwise).

**Acceptance suite: 50 passed, 0 failed** on a freshly seeded database (run
three times in a row, all green).

## Structure

```
helpdesk/
  main.py              Bretzel(...) instance, login guard middleware, include()
  prebuild.py          build.sh step: runs the app's lifespan once to compile the CSS
  core/
    db.py              every SQL read and write (events, bulk, delete snapshot/restore)
    domain.py          statuses, priorities, colours, icons, relative dates, validation
    theme.py           Theme (indigo primary, checkbox slot) + texts ("Menu")
  features/
    state.py           Rev (AppState), View (addressable PageState), drafts (ClientState)
    session.py         the signed-in user, from bretzel.auth
    login.py           /login page
    shell.py           @layout: sidebar with live counts, top bar, shortcuts
    tickets.py         /tickets, /tickets/{mine,unassigned,urgent}: filters, table
    tickets_logic.py   the list's handlers (search, filters, sort, selection, bulk)
    panel.py           ticket panel, autosave, conversation, reply, delete/undo, files
    new_ticket.py      New ticket dialog (combobox, file upload, validation)
    board.py           /board: drop zones + "Move to" menus
    dashboard.py       /dashboard: tiles, bar/line charts, top customers
    export.py          CSV export: @background job, progress, file route
    widgets.py         pills, avatars, relative time, <mark> highlighting
```

### How the Bretzel pieces map to the spec

- **State and URL.** `View` is a `PageState` whose `URL = {…}` publishes
  search, filters, sort, the open ticket and the dashboard range: every
  change pushes a history entry, so links share the screen and Back works with
  no code. The view itself is the path (`/tickets/mine`), which lets the
  sidebar highlight it natively.
- **Live updates.** Every write bumps `Rev`, an `AppState` counter
  (`merge="add"`). Every zone that shows data is
  `@refreshable(deps=[View, Rev], broadcast=[Rev])`: it re-renders in the
  author's response and is refetched by every other open tab over SSE. Each
  tab refetches in its own context, so it keeps its view, filters and loaded
  rows; drafts live in `ClientState`, so unsent text survives the morph.
- **Client-side where nothing changes on the server.** The New ticket dialog
  opens and closes from a `ClientState` (no round trip); the subject and reply
  counters are client expressions updated on each keystroke; the theme uses
  Bretzel's `ColorScheme` (system by default, remembered in `localStorage`).
- **Infinite scroll.** The list renders `View.limit` rows (50, then +50); the
  "Load 50 more" button at the end is a normal server action that also fires
  when it scrolls into view (see Custom JS).
- **Autosave.** Subject and contact email save on blur or Enter (a `ui.form`
  whose submit is the save), status/priority/assignee on change. The write is
  one `BEGIN IMMEDIATE` transaction, so a blur and an Enter never log twice.
- **Delete / Undo.** The ticket, its events, comments and attachments are
  deleted from the database and kept in process memory; Undo re-inserts them
  with their ids.
- **Export.** A `@background` coroutine builds the CSV in chunks of 500 rows
  with `asyncio.sleep(0.1)` after each (nobody waits on it); a `ui.interval`
  polls the progress into a `ui.progress` bar and `Exporting… 45%`, then the
  browser is redirected to the finished file.

## Libraries

Only `bretzel[css]==0.1.0a4` (the `css` extra installs `tailwindcss-bin`, the
Tailwind v4 compiler Bretzel uses to build the production stylesheet). No
other UI or chart library: tables, selects, combobox, dialog, file upload,
drag and drop, charts, sparkline, progress and toasts are all `ui.*`.

## Custom CSS and JavaScript

No stylesheet file. Styling is Bretzel's theme plus Tailwind utilities in
`classes=` / `slots=`, the framework's documented escape hatch:

- `core/theme.py`: primary colour (light and dark), and one component
  override — the checkbox's real `<input>` sits on top of the drawn box
  (invisible) so clicks and test drivers reach it (FRAMEWORK-NOTES #3).
- Panel selects drawn as tinted pills (`slots={"trigger": …}` using the same
  `bz-c-<colour>` soft colours as `ui.badge`), inline field labels in the
  toolbar (`slots=` on `ui.form_field`), a few layout utilities (sticky panel,
  board height `calc(100dvh - 3.5rem)`).

JavaScript, all inline client expressions, about 15 lines in total:

- `shell.py` `SHORTCUTS` (~10 lines): one `window` keydown listener — Ctrl+K /
  ⌘K focuses the search box, Escape closes the ticket panel when no dialog,
  listbox or menu is open. Bretzel has no global shortcut helper.
- `panel.py`: Ctrl+Enter in the reply box submits its form (one line).
- `hx-trigger="intersect, click"` on the "Load 50 more" button (infinite
  scroll; the action stays Bretzel's signed `hx-post`).
- Two `ClientExpression`s: the trimmed length for the `n/120` and `n/2000`
  counters, and an exact-path match for the sidebar highlight.
- `ui.html` for search highlighting: the text is HTML-escaped first, then
  matches are wrapped in `<mark>` (`ui.text` cannot contain children).

## Deviations

None: every behaviour in the spec is implemented and all 50 acceptance tests
pass unmodified. Choices a reviewer may want to know about:

- **Views are paths** (`/tickets/mine`), not a `?view=` parameter; search,
  filters, sort and the open ticket are query parameters.
- **With the panel open**, the list hides its Customer and Assignee columns
  (both are in the panel) so the remaining columns stay readable beside it; on
  a phone the list shows ID, Subject and Status, and the panel covers the list.
- **Undo snapshots live in process memory** (10 minutes): if several server
  processes share the database, Undo must be clicked in the process that
  deleted the ticket (the toast always is). Live updates are likewise
  broadcast within one process; the spec runs one.
- **Attachments size limit** is enforced by the server on Create (the client
  component's own limit would drop the file silently and create the ticket;
  FRAMEWORK-NOTES #12).
- **"Created today"** carries a 14-day sparkline and **"Resolved this week"**
  a `+n%` badge against the previous week; no tile shows a second plain number.

## Notes for a Bretzel reviewer

- `bretzel check helpdesk` reports two findings, both deliberate:
  `hand-written-transport` on the infinite-scroll trigger (the request is still
  Bretzel's signed one, only its trigger changes) and `non-literal-html` on the
  search highlight (escaped before it reaches `ui.html`).
- Selection is a server `PageState` updated under `Selection.lock()`: three
  quick ticks are three concurrent actions on one state, and without the lock
  one was lost.
- Attachments and the export file are served by a small FastAPI `APIRouter`
  mounted on `app.fastapi`, because `@download` does not pass path parameters
  (FRAMEWORK-NOTES #4). The login middleware guards them like every page.
- Everything I hit along the way (bugs, gaps, docs) is in
  [FRAMEWORK-NOTES.md](FRAMEWORK-NOTES.md).

## Screenshots

`screenshots/`: list, panel, new ticket dialog, board and dashboard in light
and dark at 1440 × 900, and the list at 390 px, taken with
`acceptance/screenshots.py`.
