# Suspected test issues

## `test_new.py::test_customer_type_ahead_and_email_prefill`

**What happens:** the test fails at its first line, before it touches the app:

```
assert matches, "seed data should contain a customer matching 'emm'"
```

`data/seed.py` draws the 50 customer names with `random.Random(42)`, and with that
seed no customer contains `emm` (no "Emma" is drawn). The 50 names are Alice Blanc,
Alice Dubois, … Victor Roux; none of them matches. The test cannot pass against any
implementation, so it does not tell us anything about this one.

**What it should check instead:** take the type-ahead fragment from the data, for
example the first three letters of a customer that exists
(`SELECT name FROM customers ORDER BY name LIMIT 1` → `"Ali"`), and expect that only
the names containing it are offered. Or change the seed so it contains an "Emma".

The behaviour the test is meant to cover is exercised by
`test_create_ticket_with_two_attachments` and `test_attachment_too_large`, which
type the first letters of a customer into the **Customer** combobox and pick the
offered option. Both pass here. A manual check (`emm` replaced by `oli`) narrows
the list to the four Olivias and pre-fills the contact email.
