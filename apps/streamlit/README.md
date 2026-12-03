# Helpdesk — Streamlit 1.66.1

The Helpdesk of `SPEC.md`, built as a Streamlit multipage app: `st.navigation`
pages, widgets with keys in `st.session_state`, `st.dialog` for the ticket panel
and the New ticket form, fragments with `run_every` for live updates and export
progress, Altair charts and `st.metric` tiles on the dashboard, and theming in
`.streamlit/config.toml`. Three small Components v2 elements cover what
Streamlit's own widgets cannot express (ticket table, board, Ctrl+K).

```
./run.sh                    # production mode on 0.0.0.0:$PORT (default 8601), DB from $HELPDESK_DB
```

No build step. `run.sh` runs `uv run --frozen streamlit run asgi_app.py`
headless, without file watcher or run-on-save, `developmentMode=false`.

## Structure

| Path | What |
|---|---|
| `asgi_app.py` | `st.App` (Streamlit's ASGI entry point): the Streamlit script plus three Starlette routes — `/login`, `/logout`, `/files/attachments/{id}` — and a middleware sending anonymous page loads to `/login`. |
| `streamlit_app.py` | App frame: `st.navigation` (four views with live counts, Board, Dashboard), top bar (search, **New ticket**, user menu), undo bar, then the page, the dialogs and the live-update fragment. |
| `app_pages/tickets.py` | One script for the four views: status pills with counts, Priority/Assignee multiselects, Sort, result count, Export CSV, bulk bar, ticket table. |
| `app_pages/board.py` | Board lanes (data from SQLite, drawn by the `kanban` component). |
| `app_pages/dashboard.py` | `st.metric` tiles with sparklines/deltas, Altair bar + area charts, `st.table` of top customers. |
| `helpdesk/db.py` | All SQL (plain `sqlite3`, short-lived connections, `BEGIN IMMEDIATE` writes with one `ticket_events` row per changed field), CSV export, delete snapshot/undo, `PRAGMA data_version` change detection. |
| `helpdesk/dialogs.py` | Ticket panel (`st.dialog(position="right")`), New ticket dialog (`st.form` inside `st.dialog`), export button + progress fragment, undo bar, toasts, live-update fragment. |
| `helpdesk/urlstate.py` | Search/filters/sort ↔ `st.query_params`, with real browser history (see notes). |
| `helpdesk/components.py`, `helpdesk/web/` | The three Components v2 elements and their HTML/CSS/JS. |
| `helpdesk/fmt.py` | Relative times (SPEC §2), badges, avatars, colours. |
| `helpdesk/auth.py`, `helpdesk/login.html` | Server-side sessions keyed by an HttpOnly cookie; the sign-in page. |
| `.streamlit/config.toml` | Light and dark themes (colours per status/priority), toolbar mode, static serving. |

## Libraries

| Library | Why |
|---|---|
| `streamlit==1.66.1` | The framework (pinned by the spec). |
| `altair==6.3.0` | Dashboard charts via `st.altair_chart`, so bars use the status colours and the line chart gets a gradient area; Streamlit already depends on it. |
| `pandas==3.0.6` | DataFrames for the charts and `st.table`; also already a Streamlit dependency, pinned because the app imports it directly. |

No community component: the ones usually reached for here
(`streamlit-aggrid`, `streamlit-sortables`) are, in the versions I know,
Components v1 rendered in an iframe — a separate document for screen readers
and for the referee — and Components v2 now covers the same need inline.
Icons are Streamlit's bundled Material Symbols (`:material/...:`); no CDN at runtime.

## Custom CSS / JS (what and how much)

All of it lives in `helpdesk/web/` and is loaded through the official
**Components v2** API (`st.components.v2.component`), which mounts inline (no
iframe, styles isolated in a shadow root) and themes itself from Streamlit's
`--st-*` CSS variables, so light/dark follow `config.toml`.

| File | Lines | Why |
|---|---|---|
| `table.js` + `table.css` | 139 + 54 | The ticket list. `st.dataframe` paints a canvas: no subject links, no per-row checkbox named `Select ticket #id`, no `<mark>` highlight. This renders a real `<table>`, reports `selected` as component state and `open` / `more` (infinite scroll, 50 rows at a time) as triggers; Python does all the querying. |
| `board.js` + `board.css` | 104 + 38 | Board lanes (`<section aria-label="Open">`…) with HTML5 drag and drop and a keyboard alternative (a **Move to** select on each card). Streamlit has no drag and drop. |
| `hotkeys.js` | 18 | Ctrl+K / ⌘K focuses the search box. Streamlit's `shortcut=` only exists on buttons. This is the one place where component JS looks outside its own element (it finds the input by its label `Search`). |
| `common.css` | 38 | Pills and avatars shared by table and board. |
| `login.html` | 47 (≈20 of CSS) | The sign-in page (see Deviations). |

Everything else is Streamlit widgets and theme configuration; no CSS is
injected into Streamlit's own DOM.

## Deviations

| Spec | What this app does | Tests |
|---|---|---|
| §5 Status filter is "a group named Status" | `st.pills` (multi) renders `aria-pressed` toggle buttons inside `role="toolbar"` named Status. ARIA `toolbar` is a subclass of `group`; the suite only matches `group`. See TEST-ISSUES.md #2. | `test_status_toggles_with_counts`, `test_status_counts_follow_search`, `test_the_view_lives_in_the_url`, `test_bulk_set_status` (behaviour verified with the role accepted) |
| §4 Theme control | Streamlit's own theme switch (System / Light / Dark, follows the OS by default, remembered in the browser) in the **Main menu** (⋮). It is only in the DOM while that menu is open. See TEST-ISSUES.md #4. | `test_theme_control_exists` |
| §4 Narrow screens: sidebar behind a button named **Menu** | Streamlit collapses the sidebar below 768 px behind its own button named **Expand sidebar** (»); it cannot be renamed. `test_narrow_screen` passes, but only because the name "Main menu" contains "Menu". Nothing scrolls horizontally at 390 px (the table hides secondary columns with a container query). | `test_narrow_screen` (passes, see note) |
| §6 Panel "beside the list" | The panel is Streamlit's right-side drawer (`st.dialog(position="right", width="medium")`, user-resizable). The list stays on screen with its filters and scroll position, but the drawer is modal: clicking outside, Escape, ✕ or **Close panel** closes it. | — |
| §6 Status / Priority / Assignee "styled as pills" | Labelled `st.selectbox`es (choices save at once); the coloured pills are shown above them. A pill-styled dropdown is not a Streamlit widget. | — |
| §6 Subject counter uses the trimmed length | The counter is Streamlit's built-in `max_chars` counter, which counts raw characters; validation uses the trimmed length. | — |
| §6 "Saved" with `role="status"`/`aria-live` | `st.badge("Saved")` in the panel header for 6 s; Streamlit badges carry no live-region role. | — |
| §6 Delete notification "offers an Undo button" | `st.toast` cannot hold a button, so the toast is paired with an inline bar ("Ticket #id deleted · Undo") at the top of the page for 10 s. | — |
| §7 Attachments drop zone | `st.file_uploader` (drag and drop + browse, several files). Its built-in hint shows the server's upload limit ("200MB per file"); the 5 MB rule is checked by the app on **Create ticket** ("File is too large (max 5 MB)"), because a per-widget `max_upload_size` would reject the file with Streamlit's own message instead. | — |
| §7 Field order | Customer and Contact email come first, outside the `st.form`: choosing a customer must pre-fill the email at once, and widgets inside a form cannot have callbacks. The rest is a form so Enter submits and **Create ticket** waits for uploads still in flight. | — |
| §3 Sign-in page | `/login` is a small HTML form served by a Starlette route on `st.App`. A Streamlit script cannot set a cookie or answer with a redirect, `st.login` only speaks OIDC, and `st.text_input(type="password")` adds a "Show password" button that also matches the label "Password". The session is an HttpOnly cookie read with `st.context.cookies`; sessions live in process memory (a restart signs everyone out). | — |
| §11 Live updates "pushed" | Streamlit has no server push to other sessions. Each session runs a `st.fragment(run_every=1)` that reads SQLite's `PRAGMA data_version` (cheap, sees commits from any session or process) and reruns the app when it changed: other browsers update within about a second. Unsent text and widget values survive the rerun. | — |

Spec items also worth knowing: the New ticket dialog's suite test for
type-ahead cannot pass in any implementation (TEST-ISSUES.md #1), and Ctrl+K
works but its test clicks a zero-height `<body>` first (TEST-ISSUES.md #3).

## Notes for a Streamlit reviewer

- **Dialogs are fragments.** A widget inside `st.dialog` reruns only the
  dialog, and `st.rerun()` is a no-op inside callbacks. Callbacks that change
  something outside the dialog (save, close, create, delete) set a flag; the
  dialog body calls `st.rerun()` first thing when it sees it
  (`redraw_app()` / `_rerun_app_if_asked()`). Toasts raised in those callbacks
  are queued and shown in the next full run, otherwise the app rerun drops them.
- **The panel is driven by `?ticket=`.** Opening a ticket sets
  `st.query_params["ticket"]`, `render_open_dialog()` opens the drawer when the
  parameter is there; dismissing it (`on_dismiss`) removes it.
- **Why not `bind="query-params"`.** Bound widgets update the URL with
  `history.replaceState`, so Back would skip every filter change, and `st.pills`
  binds its formatted label ("Pending 1,298"), which changes with the counts.
  `urlstate.py` writes `st.query_params.from_dict(...)` once per change (a
  `pushState`) and reads the URL back only on the first run of a session or on
  Back/Forward. For the latter it reads `ScriptRunContext.is_history_navigation`
  (the flag Streamlit's own binding uses) via
  `streamlit.runtime.scriptrunner.get_script_run_ctx()` — the only non-`st.*`
  API in the app. Comparing URLs is not enough: a rerun can carry the URL from
  before the previous push.
- **Single-choice toggle buttons.** `st.segmented_control` in single mode is a
  `radiogroup`; the spec wants `aria-pressed` buttons for 7/30/90 days, so the
  range uses multi mode with an `on_change` that keeps the newest click.
- **Export** uses `st.download_button(data=callable)`: the CSV is generated on
  Streamlit's download thread (chunks of 500, 100 ms sleep), so the session and
  other users stay responsive, and a `run_every=0.2` fragment shows
  `st.progress` ("Exporting… 45%") from a progress dict the thread writes.
- **Widget values vs. database.** `_sync()` writes the database value into a
  widget's session key only when the stored value changed since this session
  last saw it, so another user's edit shows up live while a validation error
  or half-typed text of your own is kept.
- **Conversation** is a fixed-height `st.container(autoscroll=True)` so the
  drawer fits the viewport (fields on top, reply box always visible). Without
  it, a long conversation made the drawer scroll as a select opened, and the
  select's menu closed again.
- **Attachments** download from a Starlette route (`/files/attachments/{id}`,
  session-checked) with the original name and type, instead of
  `st.download_button`, which would keep every BLOB of the open ticket in
  session memory.

## Bug fixes

- **Second status change on the same ticket was lost** (found by the
  measurement bench: 7 of 12 lost). Closing the panel stops rendering its
  widgets, and Streamlit then deletes their keys (`t{id}_status`, …) from
  `st.session_state`; but `_sync()`'s memo of the last database value
  (`_src`) survived. On reopen `_sync()` saw "already synced" and did not
  seed the keys, so every field showed its default (Status: *Open*, Subject:
  empty) instead of the ticket's values. Choosing *Open* then changed
  nothing, so `on_change` never fired and nothing was saved. Fix: `_sync()`
  also seeds a widget whose key is missing from `st.session_state` (the usual
  `if key not in st.session_state` initialisation). Checked by changing one
  ticket's status 4 times in a row, reopening the panel each time.

## Screenshots

`screenshots/`: list, panel, new ticket, board, dashboard in light and dark,
and the list at 390 px, taken with `acceptance/screenshots.py`.
