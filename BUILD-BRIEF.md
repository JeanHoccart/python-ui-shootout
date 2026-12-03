# Brief for the agent building one implementation

You build **one** implementation of the Helpdesk (SPEC.md) for a public,
side-by-side comparison of Python UI frameworks. Your code will be published,
run live next to the others, and reviewed by that framework's community.
Build it the way an experienced developer of that framework would, with its
own idioms, components and theming. Quality and fairness matter more than
speed.

## Read first

- `SPEC.md`: the contract, including section 12 (quality bar).
- `data/seed.py`: schema and data. Do not modify.
- `acceptance/conftest.py` and the tests: how the referee finds things
  (roles, accessible names, labels, visible text only).

## Rules

- Work only inside `apps/<your folder>/`. Temporary files (probes, debug scripts, scratch DBs) go in `apps/<your folder>/.scratch/` only, never in a shared scratchpad or /tmp: several builders run at once. Do not modify `SPEC.md`, `data/`,
  `acceptance/`, `archive/` or anything else; do not read `archive/`. Do not
  commit to git. Do not touch anything outside the repository.
- Python 3.12 via uv, pinned (`uv add pkg==x.y.z`), `uv.lock` committed to
  the folder. Production mode in `run.sh`.
- Your port is given in your task. Your database:
  `apps/<folder>/.data/helpdesk.db`, created with
  `python3 data/seed.py apps/<folder>/.data/helpdesk.db`. **Reseed before
  every full run**: the tests change data.
- Run the suite from `acceptance/`:
  `HELPDESK_URL=http://127.0.0.1:<port> HELPDESK_DB=<absolute db path> uv run pytest -q`
  (`-x` or `-k name` while iterating; `uv run playwright install chromium`
  if the browser is missing). The machine is shared with other builds: run
  one suite at a time, and stop your servers when you are not testing.
- **Never edit the tests.** If you are convinced a test is wrong or unfair
  to your framework (not just hard), explain it in `TEST-ISSUES.md` (test
  name, why, what it should check instead) and move on.
- Where the framework genuinely cannot do something as written, use the
  closest idiomatic approach and record it in the README under
  **Deviations**, naming the affected tests. No hacks a developer of that
  framework would not ship.
- No CDN or external API at runtime (browser or server).

## Look and feel

The suite checks behaviour; people will judge the look. Aim for an app a
support team would enjoy using all day (SPEC section 12). Use the
framework's own component library and theming first; keep custom CSS/JS
small and list it in the README.

When the suite passes, take the screenshots
(`uv run python screenshots.py http://127.0.0.1:<port> ../apps/<folder>/screenshots`
from `acceptance/`), **look at them**, and fix what looks off: alignment,
spacing, colours, dark mode, the 390 px layout. Repeat until you would be
proud to show them.

## Deliverables in `apps/<folder>/`

`run.sh` (+ `build.sh` if needed), `pyproject.toml`, `uv.lock`, the code,
`README.md` (structure, libraries and why, custom CSS/JS and how much,
Deviations, notes for a reviewer), `screenshots/`, optional
`TEST-ISSUES.md`.

## Final report (under 300 words)

Suite result on a freshly seeded database (passed / failed / errors, each
failing test with a one-line reason), the deviations, suspected test bugs,
and anything surprising about the framework.
