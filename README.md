# One helpdesk, eight Python UI stacks

The same internal tool, a helpdesk with 10,000 tickets, built eight times by an
AI agent from the same brief, then measured: Streamlit, NiceGUI, Reflex, Dash,
FastHTML, Bretzel, FastAPI + HTMX and FastAPI + React.

**Disclosure:** this comparison is made by the author of Bretzel, one of the
eight. Everything is here so that it can be checked, re-run and corrected. The
write-up, with where Bretzel loses and what is not perfectly even, is at
https://bretzel-py.dev/shootout/.

## Results at a glance

| | Tests passed | Lines (Python / JS / CSS / templates) | Files | Packages | Installed size | Build step | Start-up | Memory idle | Memory, 20 users |
|---|---|---|---|---|---|---|---|---|---|
| Bretzel | 50/50 | 1,536 (1,536 / 0 / 0 / 0) | 20 | 26 | 158 MB | yes | 1.2 s | 69 MB | 138 MB |
| FastHTML | 50/50 | 1,778 (1,301 / 68 / 409 / 0) | 13 | 31 | 36 MB | no | 0.5 s | 42 MB | 74 MB |
| FastAPI + HTMX | 50/50 | 2,398 (1,033 / 208 / 401 / 756) | 39 | 18 | 11 MB | no | 0.8 s | 51 MB | 75 MB |
| FastAPI + React | 50/50 | 3,442 (677 / 2,515 / 236 / 14) | 33 | 24 | 207 MB | yes | 0.6 s | 51 MB | 60 MB |
| NiceGUI | 50/50 | 1,671 (1,586 / 0 / 85 / 0) | 14 | 49 | 81 MB | no | 1.0 s | 73 MB | 110 MB |
| Reflex | 50/50 | 2,420 (2,413 / 0 / 7 / 0) | 16 | 44 | 291 MB | yes | 0.7 s | 92 MB | 110 MB |
| Dash | 50/50 | 2,352 (1,947 / 216 / 189 / 0) | 21 | 43 | 142 MB | no | 1.0 s | 179 MB | 225 MB |
| Streamlit | 48/50 | 1,506 (1,105 / 226 / 128 / 47) | 20 | 34 | 379 MB | no | 1.6 s | 162 MB | 205 MB |

All the timings, on four network profiles, are in
[results/tables-2026-12-03.md](results/tables-2026-12-03.md).

## What is here

- `SPEC.md`, `BUILD-BRIEF.md`, `harness/prompts/`: what each agent was given
- `apps/`: the eight apps
- `acceptance/`: the 50 Playwright tests that judged them
- `data/`: the seed, the same data for everyone
- `harness/`, `results/`: the measurements and their raw numbers

## Run it

Each app needs [uv](https://docs.astral.sh/uv/). Bretzel, Reflex and
FastAPI + React also have a `build.sh` to run once.

```bash
python3 data/seed.py /tmp/helpdesk.db

# one app, in a first terminal
cd apps/fasthtml
HELPDESK_DB=/tmp/helpdesk.db PORT=8914 ./run.sh

# the 50 tests, in a second one
cd acceptance
HELPDESK_URL=http://127.0.0.1:8914 HELPDESK_DB=/tmp/helpdesk.db uv run pytest -q

# the measurements (it starts the app itself), then the tables
SHOOTOUT_REPEAT=5 uv run --with psutil python ../harness/measure.py fasthtml
cd .. && python3 harness/report_tables.py
```

Is your framework's app not idiomatic? A pull request is the fastest way to
change these numbers.

## License

MIT. The libraries vendored in `apps/*/static/vendor` keep their own licenses.
