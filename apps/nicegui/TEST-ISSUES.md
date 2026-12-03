# Suspected test issues

## `test_new.py::test_customer_type_ahead_and_email_prefill`

**Why it fails:** the test first asserts that the seed contains a customer whose
name contains `emm`, and that assertion fails before the app is touched. Customer
names in `data/seed.py` come from `random.Random(42)` choosing pairs from `FIRST`
and `LAST`. The 50 pairs it produces include no "Emma", and no last name contains
"emm", so `SELECT name FROM customers WHERE lower(name) LIKE '%emm%'` returns
nothing on every freshly seeded database.

**What it should check instead:** use a substring that exists, or build it from the
data (for example the first three letters of the first customer's first name),
then keep the rest of the test as it is: matching options visible, a
non-matching one hidden, picking one pre-fills **Contact email**.

**Evidence for this implementation:** the same steps with `nor` (matches Nora
Bonnet, Nora Dupont, Nora Moreau, Nora Morel) pass against the NiceGUI app: the
options narrow, a non-matching customer is hidden, and choosing Nora Bonnet fills
`nora.bonnet@globex.example`.
