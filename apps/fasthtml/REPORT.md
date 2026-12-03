# FastHTML: final report

**Suite result** (freshly seeded database, `./run.sh` in production mode on
port 8604): **48 passed, 1 failed, 0 errors** (about 55 s). I ran it three
times on fresh seeds and got the same result each time.

- `test_new.py::test_customer_type_ahead_and_email_prefill`: the test
  asserts that the seed has a customer matching `emm`. The seed is
  deterministic (`Random(42)`) and has none, so the test fails before the
  browser does anything, in every implementation. The behaviour works:
  typing `mia` narrows the options to the three Mia customers and fills the
  email. Details in `TEST-ISSUES.md`.

**Deviations:** none that change behaviour. Three choices are documented in
the README:
- Live updates use in-process pub/sub, so the app runs a single uvicorn
  worker. A 0.5 s `PRAGMA data_version` poll also picks up writes from other
  processes.
- Undo snapshots and export files are kept in memory.
- Back and Forward reload the URL instead of restoring htmx history
  snapshots.

**Suspected test bugs:** only the `emm` seed assumption above.

**Stack:** FastHTML 0.14.14 with `fast_app`, APIRouters, FT components and
partials. It uses htmx 2.0.7, the htmx SSE extension and `EventStream` for
live updates, Pico CSS 2.1.1 (FastHTML's default), SortableJS for the board,
`fasthtml.svg` for the server-drawn charts, and a Lucide sprite for icons.
All assets are vendored. Custom code is about 430 lines of CSS and 90 of JS.

**Surprising about the framework:**
- FastHTML's default headers and `htmx_exts` all point to jsdelivr or unpkg,
  so a CDN-free app needs `default_hdrs=False` and vendored copies.
- In 0.14.14 the htmx SSE extension is not in `htmx_exts`, so you add the
  script yourself.
- Handler parameters are looked up in path, cookie, header and only then
  query, so a parameter named like a request header (`priority`, `range`)
  can be filled from the header. Repeated query keys need `list[...]` or the
  request itself.
- The static route `/{path}.{ext}` is registered first, so an app URL ending
  in `.csv` is caught by it.
- The bugs I hit were htmx attribute inheritance: `hx-include` and
  `hx-swap` on containers leaked into child controls until I added
  `hx-disinherit`.
- `Redirect`, `HtmxResponseHeaders`, `BackgroundTask` returned from a
  handler, and fragment-or-page rendering made server-driven URLs and the
  slow export simple to write.
