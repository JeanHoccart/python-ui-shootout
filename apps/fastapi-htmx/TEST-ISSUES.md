# Suspected test issues

## `test_new.py::test_customer_type_ahead_and_email_prefill`

**What fails:** the test's own precondition,
`assert matches, "seed data should contain a customer matching 'emm'"`. It fails before
the browser does anything.

**Why it is a test or data bug:** `data/seed.py` draws its 50 customer names with
`random.Random(42)`, so the names are the same on every run whatever `--now` is. That draw
contains no name with `emm` (no "Emma …"). The full list on a fresh seed is: Alice Blanc,
Alice Dubois, Alice Michel, Ava Muller, Chloe Roux, Ethan Girard, … Victor Roux. No
implementation can pass this test against the provided seed.

**What it should check instead:** use a substring that exists in the deterministic seed (for
example `ali`, which matches Alice Blanc, Alice Dubois and Alice Michel), or derive it from
the database, for example the first three letters of the first customer's name. I ran the test
body unchanged except for `emm` → `ali` against this app. It passes: the options narrow, a
non-matching name is hidden, and choosing a customer pre-fills Contact email.
