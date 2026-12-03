# Bretzel 0.1.0a4 — notes for the framework author

Candid feedback from building the Helpdesk (SPEC.md) with Bretzel 0.1.0a4 from
PyPI, using only the public docs, the gallery, the GitHub examples and the
installed package. Each entry: what I tried, what happened, what I did.
Severity is my own guess: **bug** (wrong behaviour), **gap** (missing
feature I had to work around), **doc** (confusing or missing docs),
**rough** (works, but costs time).

Overall: the server-driven model (typed `PageState`, `@refreshable(deps=…,
broadcast=…)`, addressable state) carried most of the app with very little
code. Live updates across browsers took one `AppState` counter and a
`broadcast=[Rev]` on each zone — that is the best part of the framework. The
error messages for invalid theme steps (`variant='outline' is not in the
theme's table. Known values: soft, solid`) are excellent and saved real time.

## Bugs

1. **Sidebar item: the badge is not part of the link's accessible name.**
   `ui.sidebar_item("My tickets", badge="666")` renders
   `aria-label="My tickets"` on the `<a>` (for the collapsed rail tooltip), so
   screen readers (and Playwright's `get_by_role("link", name=…)`) never hear
   the count. Workaround: `attrs={"aria-label": "My tickets 666"}`, which the
   component lets win. Suggest: include a scalar badge in the label, or only
   set `aria-label` in rail mode.

2. **Sidebar item: active highlight is a path *prefix* match.** An item with
   `href="/tickets"` is lit on `/tickets/mine` too (`current_path.startsWith(
   "/tickets/")`), so "All tickets" and "My tickets" are both active.
   Workaround: `active=ClientExpression("current_path === '/tickets'")`.
   Suggest an `exact=True` (or match exact when sibling items share the prefix).
   Query strings are not considered at all, which is why I gave each view its
   own path (`/tickets/mine`) instead of `?view=mine`.

3. **Checkbox: the drawn box intercepts clicks aimed at the real input.** The
   theme hides the `<input>` with `sr-only` and draws a `<div>` over it, so
   Playwright's `checkbox.check()` fails with "`<div class="block rounded-
   selector …">` intercepts pointer events" (the same for any tool that clicks
   the input's coordinates). Workaround in `core/theme.py`: re-theme the
   `input` slot to `absolute inset-0 opacity-0 z-10` so the real input sits on
   top. Suggest shipping that as the default; it is the common pattern.

4. **`@download` passes no path parameters.** `@download("/attachments/{aid}")`
   mounts the route, but `_serve()` calls the function with no arguments:
   `TypeError: attachment_file() missing 1 required positional argument: 'aid'`
   at click time (500, and the browser downloads the error page as `100.html`).
   Workaround: a plain FastAPI `APIRouter` on `app.fastapi` (the login
   middleware still guards it). The same limitation pushed the CSV export to a
   raw route too.

5. **`bretzel.render.vendor` ignores its arguments.** `python -m
   bretzel.render.vendor --help` starts downloading instead of printing help,
   and prints a `RuntimeWarning: 'bretzel.render.vendor' found in sys.modules
   after import of package 'bretzel.render'`. Harmless, but it looks broken
   in a build log.

6. **`bretzel check`: `hand-written-transport` false positive.** I set
   `attrs={"hx-trigger": "intersect, click"}` on a `ui.button(on_click=
   load_more)` (infinite scroll). The button still carries Bretzel's signed
   `hx-post`; only the trigger changes, and it works. The rule says the request
   "will go out WITHOUT the HMAC signature", which is not the case here.

## Gaps (worked around)

7. **No infinite scroll / "on visible" event.** Nothing fires a handler when an
   element scrolls into view (`ui.show_more` is a client-side button over
   already-rendered items; `ui.datatable` paginates with page buttons, which
   the spec forbids). Workaround: a "Load 50 more" button whose `on_click` is
   the server action, plus `attrs={"hx-trigger": "intersect, click"}` so htmx
   also fires it when it appears. Suggest `on_visible=` (or `ui.infinite_each`).

8. **`ui.notification` has no action button.** "Ticket #42 deleted — Undo" is a
   very common toast. Workaround: a small `@refreshable` zone fixed bottom-right
   with an Undo button and a `ui.interval` that dismisses it after 10 s.
   Suggest `ui.notification(..., action=("Undo", handler))`.

9. **No global keyboard shortcuts.** Ctrl+K to focus search and Escape to close
   a non-modal side panel need `window` listeners. Workaround: one guarded
   `window.addEventListener('keydown', …)` in a `bz-init` attribute on the
   search box (`features/shell.py`, ~10 lines of JS). Suggest
   `ui.shortcut("mod+k", on_press=…)` or a `hotkey=` on buttons/inputs.

10. **No way to compose inline rich text.** `ui.text` and `ui.button` are
    leaves, so highlighting a search match with `<mark>` inside a link or a
    cell is impossible with components. Workaround: build escaped HTML myself
    and pass it to `ui.html` (and the `non-literal-html` check then fires, with
    no way to acknowledge it except a comment). Suggest `ui.text` accepting
    children, or a `ui.highlight(text, query)` helper.

11. **`ui.link` has no `on_click`; `ui.button` has no `variant="link"`.** A
    subject that is a real link (middle-click opens it in a new tab) but whose
    click is a server action (open the side panel without navigating) needs
    `ui.button(..., tag="a", attrs={"href": …}, on_click=open_ticket)` plus
    classes to undo the button padding. `href=` and `on_click=` together are
    refused on purpose ("two jobs on one target"), but "link with progressive
    enhancement" is a legitimate, very common job.

12. **`file_upload` validation messages are hard-coded English and not
    configurable.** With `max_size_mb=5`, a 6 MB file shows
    `big.bin — exceeds 5 MB` (built in `08_file_upload.js`, not in `texts`).
    Reading that file, a rejected file is simply not added to the list synced
    to the form's `<input>`, so submitting the form would create the ticket
    without it. The spec wants "File is too large (max
    5 MB)" and nothing created. Workaround: no `max_size_mb`; the server checks
    sizes in the submit handler and shows the error under the field.

13. **`ClientBinding` has no string methods.** A live `{n}/120` counter of the
    *trimmed* length needs `.trim()`. Workaround: `ClientExpression(f"(({path})
    || '').trim().length")` — works, but it is raw JS.

14. **Two-way props refuse expressions, so a checkbox cannot bind to "is this
    id in a client list".** I wanted the row selection client-side (zero round
    trips), but `checked=state.ids.contains(id)` is rejected (two-way prop) and
    there is no `remove` mutator on list bindings. I kept the selection
    server-side (`PageState`) with `State.lock()` — see 16.

15. **No exact-width layout helper for "fill the screen under the top bar".**
    `ui.pane` sets `[&>*]:shrink-0` on its children, so a page that wants a
    board filling the remaining height cannot use `flex-1 min-h-0` through
    `<main>`; I used `h-[calc(100dvh-3.5rem)]` with a fixed-height top bar.

## Docs and rough edges

16. **Concurrent actions on one `PageState` lose updates — documented, but easy
    to hit.** Ticking three checkboxes quickly sends three requests that each
    read `Selection.ids` and write it back; one tick was lost and the suite
    failed intermittently. `with Selection.lock() as sel:` fixed it. The
    "What concurrency breaks" section only shows `AppState`; worth saying it
    applies to a single user's `PageState` too.

17. **Multi-select value format is undocumented.** `ui.select(multiple=True,
    name="priority", on_change=set_priority)` posts `priority=["high","urgent"]`
    as a JSON *string*, and that is what the handler's `priority` parameter
    receives. I parse it with `json.loads`. The docs never say what a multi-select
    sends.

18. **Table `render=` must *return* the component.** Building components inside
    the callback without returning them renders an empty cell, silently (the
    callback runs outside any parent `with`). The docstring says "returns", but
    the rest of the API teaches "components attach themselves to the current
    parent", so this is a surprise; a warning when the callback creates
    components and returns `None` would help.

19. **Positional vs keyword labels are inconsistent.** `ui.sidebar_item("Board")`
    and `ui.button("Save")` take the label positionally;
    `ui.dropdown_item("Sign out")` raises `TypeError: MenuItem.__init__() takes 1
    positional argument but 2 …` — naming an internal class the user never wrote.

20. **The layout is not re-rendered on partial navigation**, which is great for
    speed, but it means a control in the layout (my top-bar search box) keeps
    the previous page's server value. I moved the box's value to a
    `ClientState` and re-seed it from each page. A sentence in "App structure"
    about what lives in a layout would have saved a debugging round.

21. **`ui.sidebar_trigger` / the rail toggle are named by `texts["sidebar.toggle"]`
    only** ("Toggle sidebar" by default). Renaming it "Menu" for the phone also
    renames the desktop rail toggle. Fine for me, but a per-instance label would
    be more flexible.

22. **Sidebar badge colour is fixed to `error` for scalar badges** (red "unread"
    idiom). Neutral counts need `badge=ui.badge(..., color="gray")`. The
    comment in the source explains it well; the catalogue does not.

23. **`bretzel check --deep helpdesk.main:app` cannot import the app** unless
    `PYTHONPATH=.` is set (a uv "virtual" project is not installed), and then
    only says the app has no `Feature`s. The plain `bretzel check helpdesk` was
    useful.

24. **Prod CSS cache key includes the whole working directory.** Correct (the
    compiler scans it), but every code edit triggers a few-seconds recompile at
    the next start; I added a `build.sh` step that runs the app's lifespan once
    to pre-compile. A `bretzel build` command would be the obvious home for it.

25. **What worked first time and deserves praise:** `PageState` with
    `URL = {…}` (shareable views and a working Back button with zero code),
    `broadcast=[Rev]` for multi-user updates, `ui.dialog(open=ClientState…)`,
    `ui.combobox` type-ahead, drag and drop between `ui.dropzone`s (Playwright's
    `drag_to` just worked), `ui.interval` for the export progress, the charts
    (server SVG, dark mode included), and the automatic busy indicators.
