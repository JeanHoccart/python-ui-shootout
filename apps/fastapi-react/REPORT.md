# Final report — fastapi-react

**Suite on a freshly seeded database: 48 passed, 1 failed, 0 errors.** Four clean runs gave
the same result. One other run was cut short when another process on the shared machine sent
uvicorn a shutdown signal; it is not counted.

- `test_new.py::test_customer_type_ahead_and_email_prefill`: the test asserts that a customer
  name contains "emm", and the seed (`Random(42)`) creates none, so it fails for every
  implementation (TEST-ISSUES.md). I checked the same behaviour by hand with "oux".

API tests (`uv run pytest`, 7): all pass.

**Deviations:** none in behaviour. The undo snapshot is kept in memory, so the app assumes
the single uvicorn worker that `run.sh` starts.

**What I changed in the previous builder's work** (solid base, 43/49):
- Mantine's `withAsterisk` puts " *" in the label text, which broke exact label lookups.
- A URL-bound multi-select lost the second of two quick clicks because React Router
  commits navigations asynchronously. Fixed with `useOptimistic`.
- Board drag and drop was flaky: dnd-kit resolves the target in a render after the pointer
  moves, so a fast release landed in the starting column (12 drags out of 12 lost at 4× CPU
  throttling). The drop now uses the column under the release point; cards are memoised.
- The dashboard prefetches its data in a route loader, with a progress bar in the shell.
- Layout polish from the screenshots: a list header, one-line rows, a wider panel, the
  390 px filters, and dark-mode contrast.

**Surprising:** most of the work was timing between React's scheduler, the router and fast
automated input, not features. A plain React stack makes you own these races. Build:
1.55 MB raw, about 420 kB gzipped; the list screen loads about 280 kB gzipped.
