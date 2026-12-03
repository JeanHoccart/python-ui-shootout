# Helpdesk — FastAPI + React

The "no Python UI framework" reference: a **FastAPI** JSON API and a **React** single-page app,
built the way a typical 2026 product team would. At runtime one uvicorn process serves the API,
the live-update stream and the pre-built static files on one port. Node is only used by
`build.sh`.

```bash
./build.sh                                   # uv sync + npm ci + vite build (Node ≥ 22.12, see below)
HELPDESK_DB=/abs/path/helpdesk.db ./run.sh   # production: uvicorn, 1 worker, no reload, port $PORT (8608)
uv run pytest                                # API tests (seeds a throwaway DB in .scratch/)
```

## Structure

```
helpdesk/                 FastAPI (≈ 900 lines)
  main.py                 app, session middleware, static files, SPA fallback (anonymous → /login)
  auth.py                 login/logout/me, signed HttpOnly cookie, CurrentUser / AdminUser dependencies
  db.py                   sqlite3 connection per request, BEGIN IMMEDIATE write transactions
  schemas.py              Pydantic models = the JSON contract (+ shared validation rules)
  tickets.py              list/facets/detail, PATCH with events, bulk status, replies, create
                          (multipart), delete + undo, attachments, slow streamed CSV export
  insights.py             reference data, sidebar counts, board, dashboard aggregates
  live.py                 Server-Sent Events: one task watches PRAGMA data_version, fans out
frontend/                 React SPA (≈ 2,700 lines of TypeScript)
  src/router.tsx          react-router data router: auth loader, lazy board/dashboard routes
  src/api/                typed fetch client, TanStack Query keys/hooks, types mirroring schemas.py
  src/hooks/              URL-backed filters (useOptimistic), SSE subscription, shared clock
  src/components/         AppLayout (AppShell), TopBar, Sidebar, TicketPanel, NewTicketModal, …
  src/pages/              LoginPage, TicketsPage, BoardPage, DashboardPage
  src/app.css             the only hand-written CSS (see below)
tests/test_api.py         API tests for the write rules (events, validation, delete/undo, export)
```

How the pieces talk:

- **State lives in two places only.** Server data in TanStack Query; screen state (view, search,
  filters, sort, open ticket, dashboard range) in the URL. That is what makes shared links,
  Back and "users keep their own view" work for free.
- **Live updates:** `GET /api/events` is an SSE stream (FastAPI's built-in
  `EventSourceResponse`). A single background task polls SQLite's `PRAGMA data_version` every
  200 ms, which changes on any commit from any connection or process. Each change becomes one
  `change` event; the browser debounces them (80 ms) and invalidates the ticket queries.
  TanStack Query refetches only what is on screen, and component state (scroll position,
  unsent reply, a subject being typed) is untouched.
- **Inline edits** are `PATCH /api/tickets/{id}` with only the changed fields; the server
  writes one `ticket_events` row per field that really changed, inside `BEGIN IMMEDIATE`.
- **Delete/undo:** the delete removes the ticket and its rows in one transaction and keeps a
  snapshot in memory behind an undo token (1 h); restore re-inserts everything with the same ids.
- **Export** streams the CSV in 500-row chunks with `await asyncio.sleep(0.1)` between them,
  so nothing else is blocked; the client reads the stream to show `Exporting… n%` (rows
  received vs `X-Total-Count`), then saves `tickets.csv`.
- **Sessions:** Starlette `SessionMiddleware` (itsdangerous-signed, HttpOnly, SameSite=Lax).
  The key comes from `HELPDESK_SECRET` or is generated once into `.data/session.key`.

## Libraries and why

Python (`pyproject.toml` + `uv.lock`):

| Package | Version | Why |
|---|---|---|
| fastapi | 0.159.0 | fixed by the spec; also provides the SSE response used for live updates |
| uvicorn | 0.54.0 | fixed by the spec |
| itsdangerous | 2.2.0 | required by Starlette's SessionMiddleware (signed cookie) |
| python-multipart | 0.0.32 | multipart form parsing for New ticket with attachments |
| pytest, httpx2 (dev) | 9.1.1, 2.16.0 | `tests/` with FastAPI's TestClient |

JavaScript (`frontend/package.json` + `package-lock.json`, every version exact, installed
with `npm ci`):

| Package | Version | Why |
|---|---|---|
| react, react-dom | 19.3.1 | fixed by the spec |
| react-router | 8.5.0 | fixed by the spec; data router with loaders and lazy routes |
| vite, @vitejs/plugin-react, typescript | 8.3.5, 6.1.2, 7.0.2 | build (TypeScript checks with `tsc --noEmit` before bundling) |
| @mantine/core, hooks, form, notifications, dropzone, charts | 9.7.3 | the component library: AppShell, Table, Select/MultiSelect (combobox with type-ahead), Modal, Menu, Toggle, Badge, EmptyState, ActionBar, Dropzone, notifications with actions; colour scheme handling with "auto" + localStorage built in. Chosen over MUI for density and its hooks (hotkeys, debounce, disclosure), and over shadcn/ui because it is a versioned dependency instead of copied source, which keeps the custom code count honest |
| recharts | 3.10.1 | peer dependency of @mantine/charts (bar and area charts) |
| @tanstack/react-query | 5.104.5 | server state: caching, infinite list, invalidation on live events, optimistic board moves |
| @dnd-kit/core | 6.3.1 | drag and drop on the board (pointer + keyboard-accessible alternative via a Move menu) |
| @tabler/icons-react | 3.49.0 | icons, tree-shaken into the bundle (no icon font, no CDN) |
| postcss-preset-mantine, postcss-simple-vars | 1.18.0, 7.0.1 | Mantine's documented PostCSS setup (`light-dark()`, breakpoints) |

Why pin exactly: the comparison must be reproducible months later, and `npm ci` with a
lockfile is what a team's CI does. Ranges (`^`) would let a minor release of Mantine or
Recharts change the screenshots.

### Build size

`vite build` output (production, minified):

| Chunk | Raw | gzip | Loaded |
|---|---|---|---|
| `index-*.js` | 791 kB | 242 kB | always (React, router, Query, Mantine, icons, list + panel) |
| `index-*.css` | 256 kB | 38 kB | always (Mantine's full stylesheet + app.css) |
| `BoardPage-*.js` | 48 kB | 16 kB | on first visit to /board (dnd-kit) |
| `DashboardPage-*.js` + `.css` | 436 kB + 14 kB | 124 kB + 2.5 kB | on first visit to /dashboard (Recharts) |
| **Total** | **1.55 MB** | **≈ 420 kB** | |

So the list screen costs ≈ 280 kB gzipped on first load, then is cached forever
(`/assets/*` are content-hashed and served `immutable`). Mantine's stylesheet is imported
whole; importing per-component CSS would cut it but is not what most teams do.

### Node version

The spec says Node 22. Vite 8 (Rolldown) needs Node ≥ 22.12. When the system Node 22 is older
(this machine has 22.11.0), `build.sh` runs the same `npm ci && npm run build` under Node
22.23.3 via `npx -p node@22.23.3`. That is still Node 22, at build time only.

## Custom CSS and JavaScript

- **CSS:** `frontend/src/app.css`, ≈ 300 lines / 6 kB. Layout glue Mantine has no component
  for: the full-height list/panel split, the side panel (beside the list, overlay below
  1200 px, full width on phones), the sticky table that drops columns via container queries,
  one-line subjects with ellipsis, the pill-shaped Select inputs in the panel, the board grid
  and drop highlight, status dots, the route progress bar. Colours always come from Mantine
  variables (`--mantine-color-*`, `light-dark()`), so dark mode needs no extra rules.
  About 15 `style={{…}}` props remain inline (flex sizing).
- **JavaScript:** none outside React. Everything is typed React code using Mantine components;
  the only browser APIs used directly are `EventSource` (live updates),
  `IntersectionObserver` (infinite scroll) and a streamed `fetch` + `Blob` download (export).

## Deviations

None in behaviour. Notes:

- `test_new.py::test_customer_type_ahead_and_email_prefill` fails on the shipped seed: the
  test asserts that a customer name contains "emm", and none does (see TEST-ISSUES.md). The
  same behaviour verified by hand with "oux" (Roux): only matching customers are offered,
  and picking one pre-fills Contact email.
- The undo snapshot lives in the server's memory, which is fine for the required single
  `uvicorn` process (`--workers 1`). Several workers would need a trash table or a shared store.
- The search box, like every filter, lives in the URL; on the board it narrows the cards.

## Notes for a React reviewer

- **URL as state + `useOptimistic`.** React Router commits navigations asynchronously, so a
  controlled MultiSelect bound directly to the URL loses a second quick click: it computes its
  new value from the not-yet-updated prop. `useTicketFilters` shows the requested filters
  optimistically (`useOptimistic` inside an async transition that awaits `navigate`), while the
  list, counts and export read the committed URL (`useUrlFilters`).
- **Drag and drop under load.** dnd-kit applies pointer moves in a scheduled render, and
  `over` comes from the last such render. On a busy main thread (reproduced with 4× CPU
  throttling: 12 out of 12 automated drags lost), the pointer can be released before that
  render, so `over` is still the starting column and the drop does nothing. The board
  remembers the release point (a capture `pointerup` listener) and drops the card on the
  column under it (`document.elementsFromPoint`), with `over` as the fallback. Columns and
  card contents are also memoised, so a drag start only re-renders the thin `useDraggable`
  wrappers, not 80 Mantine cards.
- **Dashboard loader.** `/dashboard` prefetches its data in a route loader
  (`ensureQueryData`), so the page opens with its numbers. The shell shows a progress bar
  during route loads. The range toggle doesn't re-run the loader (`shouldRevalidate`); it swaps
  chart data in place with `keepPreviousData`.
- **Live updates are coarse on purpose.** An event says "something changed", not what. The
  invalidation refetches a 50-row page, a facet count and the sidebar counts (a few ms on
  SQLite), which is simpler and more robust than patching caches from diffs.
- Accessibility: real `<table>`, `nav` landmark, `aria-pressed` toggles, `role="status"` save
  indicator, labelled controls, Escape closes the panel unless a dropdown or dialog has it,
  Ctrl/⌘+K focuses search, every card has a keyboard "Move ticket" menu.
