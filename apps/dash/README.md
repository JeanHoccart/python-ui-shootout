# Helpdesk — Dash implementation

Dash **4.4.1** + Dash Mantine Components **2.8.0** + Dash AG Grid **35.3.0**, served by
gunicorn. Port **8605**.

```bash
uv sync --frozen
python3 ../../data/seed.py .data/helpdesk.db      # once (the app never creates the schema)
./run.sh                                           # PORT=8605, HELPDESK_DB=.data/helpdesk.db by default
uv run pytest                                      # the app's own unit tests (tests/)
```

No build step: every asset ships in the Python packages or in `helpdesk/assets/`.

## Structure

```
run.sh, gunicorn.conf.py     production server (gthread workers, per-worker warm-up hook)
helpdesk/
  app.py                     Dash(use_pages=True), MantineProvider theme, root layout
  auth.py                    Flask-Login, request guard, /logout, /attachments/<id>
  shell.py                   AppShell: header, sidebar with live counts, polling, search <-> URL
  panel.py                   ticket panel (lives in the shell, shared by list and board)
  new_ticket.py              New ticket Modal (dcc.Upload drop zone)
  pages/                     dash.register_page: login, tickets (/tickets/<view>), board, dashboard, 404
  db.py                      every SQL query and write; change fingerprint for live updates
  urlstate.py                the list state <-> query string
  fmt.py, ui.py              display rules (relative times, colours) and small shared components
  assets/                    CSS, AG Grid renderers/theme, keyboard shortcuts, board drag & drop, icons
tests/                       unit tests for fmt / urlstate
```

### How it works, in Dash terms

- **Pages and URL.** `dash.register_page` with a path variable for the view
  (`/tickets/<view>`). Everything else lives in the query string
  (`?q=&status=&priority=&assignee=&sort=&ticket=`), so a link or **Back** restores the
  screen. The router receives the key of the page on screen through
  `routing_callback_inputs`; a page layout returns `no_update` when only the query string
  changed, and callbacks apply it. The grid therefore keeps its scroll position when a
  ticket opens, and open dropdowns are not torn down.
- **Two-way URL binding without cycles.** Filter controls and the URL are synced by *one*
  callback that has the page's `dcc.Location.search` as both Input and Output (the
  documented "synchronised components" pattern). Each page has its own `dcc.Location`,
  so its callbacks never reference components missing from other pages.
- **Ticket list.** `dash_ag_grid` with `rowModelType="infinite"`: blocks of 50 rows are
  fetched by a `getRowsRequest` → `getRowsResponse` callback. Cells use custom React
  renderers that reuse DMC `Badge`/`Avatar` (pills, avatars, `<mark>` highlights, per-row
  checkbox named `Select ticket #id`). A subject click calls `setData` →
  `cellRendererData` → a clientside callback adds `?ticket=` to the URL.
- **Panel.** Built once in the shell; callbacks only change values. A live refresh only
  overwrites a field that someone else changed (compared with a `dcc.Store` snapshot),
  so nobody loses what they are typing. Saving uses DMC `n_submit` / `n_blur`.
- **Live updates.** A `dcc.Interval` (1 s) asks the server for a data fingerprint
  (`db.fingerprint()`; `PRAGMA data_version` keeps it nearly free when nothing changed).
  Every screen listens to that `version` store; mutations also write the new fingerprint
  so the author's screen refreshes immediately. Works across gunicorn workers and
  processes sharing the database.
- **Board.** Each column is an AG Grid used as a list, with a `BoardCard` renderer.
  Drag and drop is native HTML5 (`assets/board.js`) and reports the move to Dash with
  `dash_clientside.set_props`; each card also has a native **Move to** select (keyboard
  alternative).
- **CSV export.** A background callback (`background=True`, `DiskcacheManager`) with
  `progress=` (DMC Progress + "Exporting… 45%") and `running=` outputs, ending in
  `dcc.Download`. The slow loop runs in a separate process, so workers stay free.
- **Auth.** Flask-Login. The sign-in form is a Dash page whose callback calls
  `login_user` (the Flask session cookie travels in the callback response). A
  `before_request` guard redirects anonymous page loads to `/login` and only lets anonymous
  callbacks touch `login-*` outputs and the page router. Delete is refused server-side for
  agents and the button is not rendered for them.
- **Delete / Undo.** The ticket and its events, comments and attachments are snapshotted
  to `.data/undo/` (a file, not memory, so Undo can reach another worker), deleted, and
  re-inserted with the same ids on Undo.

## Libraries added (all pinned in `pyproject.toml` / `uv.lock`)

| Library | Why |
|---|---|
| dash-mantine-components 2.8.0 | Component kit and theming (AppShell, inputs, Modal, Menu, Badge, notifications, ColorSchemeToggle, `pre_render_color_scheme`). |
| dash-ag-grid 35.3.0 | Infinite row model for 10,000 tickets; also the board columns. |
| plotly 7.1.0 | Charts (`dcc.Graph`). |
| flask-login 0.6.3 | Sessions. |
| gunicorn 26.2.0 | Production WSGI server. |
| diskcache 5.6.3, multiprocess 0.70.19, psutil 7.2.2 | Dash's `DiskcacheManager` for the background export callback. |
| flask-compress 1.25 | `Dash(compress=True)`: brotli/gzip for the JS bundles. |

Icons: 32 [Tabler](https://tabler.io/icons) SVGs (MIT, licence in `assets/icons/`),
drawn with a CSS mask so they take the text colour. `dash-iconify` was not used: it
fetches icons from the Iconify API at runtime, which the spec forbids.

## Custom CSS and JavaScript

| File | Lines | What |
|---|---|---|
| `assets/app.css` | ~220 | Layout glue (workspace/panel split, board columns, grid sizing), status dots, pill selects, message bubbles, drop zone, narrow-screen rules, a styled row checkbox. Colours are Mantine CSS variables, so dark mode is automatic. |
| `assets/dashAgGridComponentFunctions.js` | ~130 | Grid cell renderers (checkbox, ID, subject link with `<mark>`, pills, assignee, relative time) and the board card. The documented dash-ag-grid extension point. |
| `assets/dashAgGridFunctions.js` | ~40 | AG Grid Quartz theme fed with Mantine CSS variables (one theme for light and dark). |
| `assets/board.js` | ~45 | HTML5 drag and drop and the Move to select → `set_props`. |
| `assets/keyboard.js` | ~30 | Ctrl/⌘+K focuses search, Escape closes the panel, Ctrl+Enter sends the reply. |

## Deviations

None that affect the acceptance suite: **49/49 pass** on a freshly seeded database.
Choices a Dash reviewer may want to know about:

- **Live updates poll** (`dcc.Interval`, 1 s) instead of pushing. Dash has no built-in
  push channel; `dash-extensions`' WebSocket needs a separate async server. One poll
  costs one cached `PRAGMA data_version` when nothing changed.
- **DiskcacheManager in production.** Dash recommends Celery + Redis for background
  callbacks in production; this deployment has no Redis, and diskcache works across
  gunicorn workers on one machine. Swapping in `CeleryManager` is a one-line change.
- **The board uses AG Grid for its columns.** The first version rendered each card as a
  dozen Dash components (Menu, MenuItems, Tooltip…). With ~1,000 mounted components,
  Dash 4's renderer spent 3–5 s of main-thread time on every live refresh (the
  live-board test failed because of it). Rendering cards as AG Grid rows cut a
  refresh to ~0.4 s. The keyboard "Move to" is therefore a native `<select>` inside the
  card, not a DMC Menu.

## Notes for a Dash reviewer

- **gunicorn warm-up hook.** With more than one worker, a fresh worker answers `500` to
  `/_dash-component-suites/...` until it has rendered the index once (Dash registers the
  component bundles lazily). `gunicorn.conf.py` renders `/login` in `post_worker_init`.
  Without it the first page load after a restart can hang on a missing bundle.
- **`getRowId` must be a plain expression.** `"String(params.data.id)"` silently evaluates
  to `undefined` in dash-ag-grid's safe evaluator, so every row gets the same id and
  multi-selection collapses to one row. Rows carry a string `rid` instead.
- **`dmc.Notification` is not a visual component** in DMC 2.x: rendering one *shows a
  toast*. The Undo toast is a `dmc.Paper`; other toasts use `NotificationContainer`.
- **`withAsterisk`** adds " *" to the label text, which breaks exact label lookups
  (`get_by_label("Subject", exact=True)`), so required fields are not starred.
- Charts use a neutral grey Plotly layout instead of switching `mantine_light`/`mantine_dark`
  templates, so they need no callback on theme change.
- The top-bar search also filters the board (spec section 8); the Status/Priority/Assignee
  filters belong to the list only.
- Multi-worker safety: no state lives in process memory except a per-process cache of the
  fingerprint and the user list.
