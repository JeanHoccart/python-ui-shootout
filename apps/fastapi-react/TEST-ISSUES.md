# Suspected test issues

## `test_new.py::test_customer_type_ahead_and_email_prefill`

**Why it fails:** the test's first line asserts a precondition on the data, not on the app:

```python
matches = [... "SELECT name FROM customers WHERE lower(name) LIKE '%emm%'" ...]
assert matches, "seed data should contain a customer matching 'emm'"
```

`data/seed.py` builds the 50 customers with `random.Random(42)` from the `FIRST` × `LAST`
lists. "Emma" is in `FIRST`, but with that seed no generated customer is named Emma (and no
last name contains "emm"). The assertion fails before the browser is touched, so it fails
identically for every implementation.

**What it should check instead:** derive the typed text from the data, for example the first
three letters of a customer's last name that is not a prefix of every other name, or pick a
substring known to exist in the seeded names (e.g. `oux` for Roux: Chloe Roux, Ethan Roux, …).
Alternatively, make the seed guarantee one "Emma …" customer.

Checked by hand against this app with `oux`: only matching customers are offered as options,
a non-matching name is not visible, and choosing one fills **Contact email** with that
customer's email.
