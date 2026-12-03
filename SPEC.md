# Helpdesk — the reference application (V2)

Every implementation in this repository builds this exact application: a
modern internal helpdesk, the kind of tool a support team keeps open all day.
The shared acceptance suite in `acceptance/` is the referee: an
implementation is done when the suite passes against it, unmodified, except
for the tests its README lists under "Deviations", each with the reason.

The suite only checks behaviour. **How it looks and feels is half of the
comparison**: section 12 sets the quality bar every implementation must aim
for, and reviewers will judge it from screenshots and by hand.

Where a framework cannot do something as written, use the closest idiomatic
alternative and record it under "Deviations". A deviation is not a failure;
a hidden one is. Never ship a hack no developer of that framework would ship.

## 1. Runtime contract

- Python **3.12**. Dependencies pinned (`pyproject.toml` + `uv.lock`),
  installed with `uv sync`. Framework versions are fixed (section 13).
- The app starts with `./run.sh` from its directory, in **production mode**
  (no auto-reload, no debug, no dev server), on `0.0.0.0:$PORT`.
- SQLite path from `$HELPDESK_DB`. The app never creates or migrates the
  schema; `data/seed.py` does. Several processes may use the same database.
- Served at the root path `/` of its own host.
- A one-time build step, if needed, goes in `./build.sh` (run once before
  `./run.sh`), never at request time.
- No network access at runtime from the browser or the server (no CDN, no
  icon API): every asset ships with the app or is produced by `build.sh`.

## 2. Data

Schema in `data/seed.py` (do not change it): `users`, `customers` (50),
`tickets` (10,000), `ticket_events` (field changes), `comments`
(conversation replies by users), `attachments` (BLOBs).

- Accounts `admin` (Alice Martin, role admin), `agent` (Bob Nguyen),
  `carol` (Carol Diaz), `dave` (Dave Okafor); password = username, checked
  by SHA-256 against `password_sha256`.
- `status` ∈ `open`, `pending`, `resolved`, `closed`;
  `priority` ∈ `low`, `normal`, `high`, `urgent`; displayed capitalised.
- Timestamps are ISO 8601 UTC strings. Display rule (relative times):
  under 1 minute `just now`; under 1 hour `{n} min ago`; under 24 hours
  `{n} h ago`; previous UTC day `yesterday`; otherwise `Oct 3` (and
  `Oct 3, 2025` for another year). The exact UTC timestamp is available on
  hover (a `title` attribute or a tooltip).
- Writing rules, for every change: update `updated_at`; append one
  `ticket_events` row per changed field (`field` = column name, raw values,
  assignee as user id or empty string).

## 3. Sign-in

- `/login`: fields **Username**, **Password** (masked), button **Sign in**.
  Wrong credentials: **Invalid username or password**. Anonymous requests to
  any other page end up on the sign-in page.
- After signing in, the user lands on the ticket list. The session survives
  a reload.

## 4. App shell

Every signed-in page has the same frame:

- **Sidebar** (a `nav` landmark) with the views, each showing a live count:
  - **All tickets** — every ticket.
  - **My tickets** — assigned to me, status `open` or `pending`.
  - **Unassigned** — no assignee, status `open` or `pending`.
  - **Urgent** — priority `urgent`, status `open` or `pending`.
  then **Board** and **Dashboard**. A link's accessible name is its label
  followed by its count when it has one, e.g. `My tickets 667`. The current
  view is visibly selected.
- **Top bar**: the search box (section 5), a **New ticket** button, and a
  user menu: a button named with the user's display name that opens a menu
  containing **Sign out**.
- **Narrow screens** (below 768 px wide): the sidebar collapses behind a
  button named **Menu**; nothing scrolls horizontally at 390 px.
- A **Theme** control switches light and dark; the default follows the
  system, the choice is remembered in the browser.

## 5. Ticket list — `/tickets` (the views)

The list is the main screen. A view (section 4) is a preset; the filters
below narrow it further.

- **Search** (labelled text box in the top bar), applied **as the user
  types** (debounced, at most 300 ms after the last keystroke, no Enter
  needed). Case-insensitive substring of the subject **or** the customer
  name. Matching text in the Subject and Customer cells is highlighted with
  a `<mark>` element. **Ctrl+K** (and **⌘K** on macOS) focuses the search
  box from anywhere.
- **Status filter**: a group named **Status** of four toggle buttons
  (`aria-pressed`), each named with the status and its count among the
  tickets matching the current view, search and the other filters, e.g.
  `Open 2,277`. Several may be pressed; none pressed means all statuses.
- **Priority** and **Assignee**: labelled multi-select controls. Opening
  one shows its choices as options (`option`, `menuitemcheckbox` or
  `checkbox` roles) named by their display value; Assignee offers
  **Unassigned** then each user's display name. None selected means any.
- **Sort**: labelled select, `Newest` (default, `created_at` desc),
  `Oldest`, `Priority` (urgent → low, then newest). Ties by `id`.
- **Result count**: the text `{n} tickets` (thousands comma), e.g.
  `671 tickets`; `1 ticket` for one.
- **The table**: a real table or grid with column headers **ID**,
  **Subject**, **Customer**, **Status**, **Priority**, **Assignee**,
  **Updated**. ID reads `#9995`. Status and priority are coloured pills,
  the assignee shows an avatar (initials) and name, Updated is relative.
  The subject is a link that opens the ticket panel.
- **Infinite scroll**: the first 50 rows render at once; reaching the end
  loads the next 50, until all matching tickets are reachable. No page
  buttons. (A virtualised grid is fine.)
- **Selection and bulk action**: each row has a checkbox named
  `Select ticket #{id}`. When at least one is checked, a bar shows
  `{n} selected` and a labelled select **Set status**; choosing a status
  applies it to every selected ticket at once (with events), clears the
  selection and shows the notification `{n} tickets updated`.
- **Empty result**: **No tickets match these filters** with a button
  **Clear filters** that resets search and filters.
- **The view lives in the URL**: view, search, filters, sort and the open
  ticket. Opening that URL elsewhere restores the same screen; **Back**
  returns to the previous state.
- **Export CSV** button: section 9.

## 6. Ticket panel

Clicking a subject opens the ticket **in a panel beside the list** (a
region with the heading `#{id} {subject}`), without leaving the list: the
list keeps its filters and scroll position, and the URL gains the ticket.
**Escape** or the button **Close panel** closes it. On narrow screens the
panel may cover the list.

- **Inline editing, saved automatically** (no Save button):
  - **Subject**: labelled text box, with a live counter `{n}/120` (trimmed
    length) updating **as the user types**. Saved when the user leaves the
    field or presses Enter.
  - **Status**, **Priority**, **Assignee**: labelled controls styled as
    pills; a choice is saved at once.
  - **Contact email**: labelled text box, saved when the user leaves it.
  - After each successful save a status text **Saved** appears in the
    panel (`role="status"` or `aria-live`).
  - Validation, shown next to the field, nothing saved while invalid:
    **Subject must be between 3 and 120 characters** (trimmed);
    **Enter a valid email address** (`something@something.tld`).
- **Conversation**: one timeline, oldest first, mixing:
  - the ticket description, as the first message from the customer;
  - comments (author name, avatar, relative time, body);
  - events, as quiet lines: `{name} changed {field} from {old} to {new}`
    (display values; empty shown as `—`).
- **Reply**: a labelled text area **Reply** with a live counter
  `{n}/2000`, sent with the button **Send** or **Ctrl+Enter**. Empty
  replies are not sent. The comment appears in the timeline at once.
- **Attachments**: each file name downloads the file (original name and
  content type).
- **Delete** (admins only; agents never see it and the server refuses it):
  button **Delete ticket**. No confirmation dialog: the ticket disappears,
  the panel closes, and a notification `Ticket #{id} deleted` offers an
  **Undo** button for at least 5 seconds. Undo restores the ticket exactly,
  same id, with its events, comments and attachments. The database must not
  contain the ticket while it is deleted.
- Unknown id: the panel shows **Ticket not found**.

## 7. New ticket

The **New ticket** button opens a dialog (`role="dialog"`, named
**New ticket**) over the current screen.

- **Subject** (with the live counter), **Description**,
  **Customer**: a combobox with type-ahead over the 50 customers (typing
  `emm` narrows to matching names); choosing a customer pre-fills
  **Contact email** with the customer's email (still editable).
- **Priority** (default `Normal`).
- **Attachments**: a drop zone (drag and drop **and** a file picker),
  several files allowed, each at most 5 MB; a larger file shows
  **File is too large (max 5 MB)** and nothing is created.
- Same validation messages as the panel.
- **Create ticket**: the ticket is created (`open`, no assignee), the
  dialog closes, the new ticket opens in the panel, and the notification
  **Ticket created** appears. **Cancel** or Escape closes without creating.

## 8. Board — `/board`

- Four columns, each a region named by its status (**Open**, **Pending**,
  **Resolved**, **Closed**) with its total count in its header.
- Each column shows the 20 most recently updated tickets of that status that
  match the current search, as cards: `#{id}`, subject, customer, priority
  pill, assignee avatar. Below them, `+{n} more` if there are more.
- **Drag a card to another column** to change its status (saved with an
  event, the card moves at once). Offer a keyboard alternative too, for
  example a **Move to** menu on each card.
- Clicking a card's subject opens the same ticket panel.

## 9. Export

- **Export CSV** exports **every** ticket matching the current view, search
  and filters, in the current sort order.
- Deliberately slow, to simulate real work: chunks of 500 rows with a
  **100 ms sleep after each chunk** (about 2 s for 10,000). Other users must
  not be blocked meanwhile.
- While it runs: a progress bar (`role="progressbar"` or `<progress>`) or
  the text `Exporting… 45%`.
- Then the browser downloads `tickets.csv`: UTF-8, header
  `id,subject,customer,status,priority,assignee,created_at,updated_at`, raw
  values, assignee as username (empty if none), customer as name.

## 10. Dashboard — `/dashboard`

- Heading **Dashboard**.
- Four tiles: **Open tickets** (`open` or `pending`), **Urgent open**,
  **Created today** (current UTC date), **Resolved this week** (`resolved`,
  `updated_at` within the last 7 × 24 h). Each tile shows its title and one
  number (thousands comma), plus a small trend against the previous period
  if you like (it must not add another plain number to the tile; use a
  sparkline or a `+12%` style badge).
- **Tickets by status**: bar chart.
- **Tickets created per day**: line chart with a range toggle group of
  **7 days**, **30 days** (default), **90 days** (`aria-pressed`); the chart
  title reads `Tickets created per day (last 30 days)` and follows the
  choice.
- **Top customers**: table of the 5 customers with the most `open` or
  `pending` tickets (name, company, count).

## 11. Live updates

Every change made by one user (edit, bulk status, reply, create, delete,
undo, board move) reaches **every other open browser within 2 seconds,
without a reload**: list rows and the result count, the view counts in the
sidebar, the status filter counts, the open ticket panel (fields and
conversation), the board, and the dashboard. Users keep their own view,
filters, scroll position and unsent text.

## 12. Quality bar (reviewed by people, not by the suite)

- **Use the framework's own components and theming first.** Custom CSS and
  JavaScript are allowed where the framework expects them, but they count:
  keep them small and list them in the README.
- Clear hierarchy: one primary action per screen, consistent spacing,
  aligned columns, readable density (a support agent scans 50 rows).
- Colour carries meaning, the same everywhere: Open blue, Pending amber,
  Resolved green, Closed grey; Urgent red, High orange, Normal and Low
  neutral.
- Icons where they help (views, actions), from a set bundled with the app.
- Every wait longer than ~300 ms shows something (skeleton, spinner,
  progress); every empty state says what to do next.
- Keyboard: visible focus, Escape closes panels and dialogs, Enter submits.
- Works in light and dark mode, and at 390 px wide.

## 13. Versions

| Implementation | Pinned versions |
|---|---|
| `streamlit` | streamlit 1.66.1 |
| `nicegui` | nicegui 3.18.0 |
| `reflex` | reflex 0.10.0 |
| `fasthtml` | python-fasthtml 0.14.14 |
| `dash` | dash 4.4.1 (Dash Mantine Components or Dash Bootstrap Components allowed) |
| `bretzel` | bretzel 0.1.0a2 (from PyPI) |
| `fastapi-htmx` | fastapi 0.159.0, uvicorn 0.54.0, jinja2 3.1.6, htmx.org 2.0.11 (vendored) |
| `fastapi-react` | fastapi 0.159.0, uvicorn 0.54.0; react 19.3.1, react-router 8.5.0, vite 8.3.5, TypeScript; Node 22 at build time only |

Other libraries are your choice (component kits, chart libraries, CSS
frameworks): pin them and list them in the README with the reason.

## 14. What each implementation folder contains

- `run.sh` (and `build.sh` if needed), `pyproject.toml`, `uv.lock`, the code.
- `README.md`: structure, added libraries and why, custom CSS/JS (what and
  how much), **Deviations**, notes for a reviewer from that framework's
  community.
- `screenshots/`: list, ticket panel, new ticket dialog, board, dashboard,
  each in light and dark, plus the list at 390 px (taken with Playwright at
  1440 × 900, see `acceptance/screenshots.py`).
- Optional: `TEST-ISSUES.md` for suspected test bugs, the framework's own
  unit tests in `tests/`.
