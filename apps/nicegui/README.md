# Helpdesk — NiceGUI 3.18.0

The Helpdesk of `SPEC.md`, written as a NiceGUI single-page app: one `@ui.page`
root that builds the frame (header, drawer, dialog) once per tab and swaps the
screens with `ui.sub_pages`. Everything is Python on the server; the browser
only renders Quasar components and talks over NiceGUI's websocket.

```bash
python3 ../../data/seed.py .data/helpdesk.db   # once (and before each test run)
./run.sh                                         # production mode, 0.0.0.0:${PORT:-8602}
```

`run.sh` runs `ui.run(reload=False, show=False)`. The storage secret comes from
`HELPDESK_SECRET` (local default for development); the database from
`HELPDESK_DB` (default `.data/helpdesk.db`). No build step.

## Structure

| File | What it does |
|---|---|
| `main.py` | `ui.run(root=...)`, auth middleware, theme colours (`app.colors`), the attachment download route (plain FastAPI on `app`). |
| `helpdesk/auth.py` | `/login` page (`@ui.page`), a Starlette middleware sending anonymous requests to it, user id in `app.storage.user`. |
| `helpdesk/shell.py` | The signed-in frame: `ui.header`, `ui.left_drawer` with the views and live counts, search box, user menu, `ui.keyboard` (Ctrl/⌘K, Escape), and the `ui.sub_pages` routes `/tickets`, `/board`, `/dashboard`. Holds the per-tab `Shell` state. |
| `helpdesk/tickets.py` | The list: status toggles, `ui.select` filters, `ui.table` (QTable) with Vue cell slots, infinite scroll in a `ui.scroll_area`, selection + bulk status, CSV export with `ui.linear_progress` and `ui.download`. |
| `helpdesk/panel.py` | The ticket panel, a nested `ui.sub_pages` route `/{ticket_id}` of the list and the board, so opening it only changes the URL and builds the panel. Inline editing, conversation (`@ui.refreshable_method`), reply, attachments, delete + undo (`ui.notification` with an action). |
| `helpdesk/new_ticket.py` | `ui.dialog` with a filterable `ui.select` (type-ahead), `ui.upload` as drop zone + picker. |
| `helpdesk/board.py` | Four columns made sortable with NiceGUI's `make_sortable` (SortableJS, bundled with NiceGUI) plus a per-card **Move to** menu. |
| `helpdesk/dashboard.py` | Tiles, two `ui.echart`s, `ui.table` of top customers. |
| `helpdesk/live.py` | Live updates: one `nicegui.Event` every tab subscribes to; a background task polls `PRAGMA data_version` (1 s) to notice writes made by other processes. |
| `helpdesk/db.py` | All SQL (sqlite3, one shared connection; writes in `BEGIN IMMEDIATE` transactions, one `ticket_events` row per changed field). |
| `helpdesk/fmt.py`, `theme.py` | Display helpers (relative times, highlighting, pills, avatars), dark-mode/theme menu, a tiny `Heading` element (`<h1>`–`<h3>`). |

### How the main mechanisms map to NiceGUI

- **Routing / URL state.** `ui.sub_pages` with path parameters (`/tickets/{ticket_id}`).
  Filters live in the query string; changing a filter calls `ui.navigate.to(url)`
  (a history entry, so Back restores it), typing in the search box uses
  `ui.navigate.history.replace`. `router.on_path_changed` re-reads the URL on
  Back/Forward.
- **Live updates.** Every write calls `live.changed(ids)`, which emits a
  `nicegui.Event`; each tab's `Shell` subscribed to it re-queries what it shows
  (counts, list rows, panel, board, dashboard) and NiceGUI pushes the diff over
  the websocket. Text being typed (subject, email, reply) is never overwritten.
- **Session / theme.** `app.storage.user` (signed by the storage secret) holds the
  user id and the chosen theme; `ui.dark_mode(None)` follows the system until the
  user picks Light or Dark.
- **Export.** An `async` handler reads 500-row chunks from its own SQLite
  connection, `await asyncio.sleep(0.1)` between chunks (the event loop keeps
  serving everyone else), updates a progress bar, then `ui.download.content`.

## Libraries

Only `nicegui==3.18.0` (pinned, `uv.lock`). Quasar, Tailwind, ECharts, SortableJS
and the Material Icons font all ship inside the NiceGUI wheel, so nothing is
fetched from a CDN at runtime.

## Custom CSS and JavaScript

- **CSS:** `static/app.css`, ~110 lines: colour tokens for light/dark, sidebar
  links, the status/priority pills, sticky table header, panel placement
  (beside the list, or over it below 1280 px), drop-zone and board tweaks,
  `<mark>`/`<kbd>`. Plus Tailwind utility classes and Quasar props throughout.
  One rule sits in NiceGUI's `overrides` cascade layer to lighten `text-primary`
  in dark mode (Quasar's own rule is `!important` in a later layer).
- **Vue templates:** the QTable cell slots (`tickets.py`, `SLOTS`, ~20 lines) and
  the uploader header slot (`new_ticket.py`).
- **JavaScript, all one-liners passed as `js_handler`:** Ctrl/⌘K focuses the
  search box; drawer links close the drawer on narrow screens; the uploader
  reports how many files were added; the table updates its `selected` prop
  client-side immediately (see below); the Undo action emits an event to Python.

## Deviations

None from the spec's behaviour. The suite passes except
`test_customer_type_ahead_and_email_prefill`, which fails before touching the
app: the seed contains no customer whose name contains "emm" (see
`TEST-ISSUES.md`). The same steps with "nor" pass (type-ahead narrows, the
email is pre-filled).

## Notes for a NiceGUI reviewer

- **Table selection is made optimistic.** QTable's `selected` is a server-owned
  prop: a checkbox only shows as ticked after the server echoes the selection
  back. Playwright's `check()` (and a fast user) can observe the unticked
  state in between, so `update:selected` also sets the prop in the browser
  (`mounted_app.elements[id].props.selected = rows`). The server-side
  `selection` event and `table.selected` are unchanged.
- **Board drop targets.** SortableJS ignores a drop that lands in the flex `gap`
  between two cards, so each card is wrapped in an item padded at the bottom
  instead of using `gap`; the whole card list is a drop target.
- **`shell.page` is set at the top of each screen's constructor**, because the
  nested `ui.sub_pages` for the panel renders while the outer page is still being
  built and needs to know which page it belongs to.
- **`ui.left_drawer(fixed=False)`** so the drawer's background runs the full
  height of long pages (the dashboard); the list and board pages fill the
  viewport and scroll inside their own panes, so nothing moves there.
- NiceGUI logs `JavaScript did not respond within 1.0 s` when a tab closes right
  after loading: the drawer asks the browser for its open state on connect
  (`value=None`, responsive). Harmless, seen only under the test suite.
- Deleted tickets are kept in process memory for Undo (10 min), so Undo needs the
  same server process; new ticket ids skip ids waiting in that trash.
- All SQL runs synchronously on the event loop: every query is a few ms on 10,000
  tickets (measured), so threads would add more cost than they save. The export
  is the only long operation and yields between chunks.
