# Suspected test issues

## `test_new.py::test_customer_type_ahead_and_email_prefill`

The test starts with:

```python
matches = [r[0] for r in db.execute(
    "SELECT name FROM customers WHERE lower(name) LIKE '%emm%' ORDER BY name")]
assert matches, "seed data should contain a customer matching 'emm'"
```

`data/seed.py` draws the 50 customer names with `random.Random(42)`, so the
customer list is the same for every run and every implementation, and none of
the 50 names contains `emm` (there is no "Emma …" customer; first names drawn
include Mia, Nora, Tom, Hugo, Olivia, …). The assertion fails before the
browser is touched, whatever the implementation does.

**What it should check instead:** pick the type-ahead text from the data, for
example the first three letters of an existing customer's first name that
not every customer shares (`Mia` matches Mia Andre, Mia Blanc and Mia Leroy;
other names do not), then run the same steps.

The behaviour itself works in this implementation: typing `mia` in
**Customer** narrows the options to the three Mia customers, and choosing
"Mia Andre" fills **Contact email** with `mia.andre@vandelay.example`.
`test_create_ticket_with_two_attachments` and `test_attachment_too_large` go
through the same combobox and pass.
