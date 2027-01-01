"""Cloudflare D1 as the application database. See docs/D1.md.

D1 can only be reached over HTTPS, one call per batch of statements, and a call takes about a quarter of a second. So:

* Saving: everything one transaction changed goes to D1 as a single batch, which D1 applies completely or not at all.
  The transaction counts as saved only after D1 accepted it.
* Reading: from a local SQLite copy, which is loaded from D1 at start and follows every save.

client.py    talks to the Cloudflare API        replica.py   the local copy, saving and checking
sql.py       adapts statements to D1             schema.py    applies migrations/d1/*.sql
transfer.py  moves complete databases            __main__.py  the command line: python -m app.d1
"""
