# Dash — final report

**Suite on a freshly seeded database: 49 passed, 0 failed, 0 errors** (three runs in a
row, about 2 min 15 s each). The app's own unit tests (`uv run pytest`) pass.

**Stack:** Dash 4.4.1, dash-mantine-components 2.8.0, dash-ag-grid 35.3.0 (infinite row
model), Plotly, Flask-Login, gunicorn (gthread). Custom code: ~220 lines of CSS and
~250 lines of JS (grid renderers, shortcuts, board drag and drop).

**Deviations:** none affecting the suite. Documented choices:
- Live updates poll every 1 s (`dcc.Interval` + a cheap DB fingerprint), because Dash
  has no built-in push.
- The export's background callback uses DiskcacheManager instead of Celery + Redis.
- Board columns are AG Grids with a card renderer, and "Move to" is a native `<select>`.

**Suspected test bugs:** only one: the type-ahead test needed an "emm" customer that
the seed doesn't have. It was fixed upstream during the build (commit 4a76935).

**Surprises:**
- **Dash 4's renderer slows down as more components are mounted.** With about 1,000
  components on the board, each live refresh blocked the browser for 3–5 s and broke the
  2-second live test. Moving the cards into AG Grid rows brought that down to about 0.4 s.
- **Dash pages re-render on any query-string change.** Keeping the grid's scroll
  position when a ticket opens took `routing_callback_inputs` plus layouts that return
  `no_update`.
- **Multi-worker gunicorn returns 500 for component bundles** until each worker has
  rendered the index once. A `post_worker_init` warm-up hook fixes it.
- `getRowId="String(...)"` silently evaluates to `undefined`, and `dmc.Notification`
  fires a toast instead of rendering one.
- `dash-iconify` calls an online API, so icons are vendored Tabler SVGs.
- On the plus side, Dash's documented features covered almost all of the spec: pages,
  pattern-matching callbacks, background callbacks with progress, and Mantine theming
  with dark mode.
