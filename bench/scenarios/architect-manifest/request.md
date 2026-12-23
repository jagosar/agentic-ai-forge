# Request

A service in Python keeps the accounts of a shop. We want a page that lists the unpaid invoices.

What we know of the project:
- Its whole test suite takes fourteen minutes; the acceptance tests will be a few files of it.
- The page's script is a bundle, `dist/app.js`, built from `web/` with `make bundle`. The acceptance tests open
  that bundle.
- The browser tests, whose names start with `e2e_`, fail now and then for no reason and pass when run again.
- The test runner can write a JUnit file, and we would like failures read by name.

Two packages are enough: the page (`web/`) and the query behind it (`src/invoices.py`).
