"""Applies the files in migrations/d1 in order. The list of applied files is the table d1_migrations, as with Cloudflare's own tool."""

import logging
import secrets
from pathlib import Path

from .client import D1Client
from .replica import COMMITS, deliver, latest
from .sql import split_script

logger = logging.getLogger(__name__)
FOLDER = Path(__file__).resolve().parents[2] / "migrations" / "d1"
BASE = [
    f"CREATE TABLE IF NOT EXISTS {COMMITS} (version INTEGER PRIMARY KEY, receipt TEXT UNIQUE NOT NULL)",
    "CREATE TABLE IF NOT EXISTS d1_migrations (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL)",
]
OWN = {COMMITS, "d1_migrations"}


class NotReady(Exception):
    """The database cannot be used as it is. Nothing was changed."""


def files() -> list[Path]:
    return sorted(FOLDER.glob("*.sql"))


def tables(client: D1Client) -> set[str]:
    return {name for (name,) in client.rows("select name from sqlite_master where type = 'table'") if not name.startswith(("sqlite_", "_cf_"))}


def migrate(client: D1Client) -> list[str]:
    existing = tables(client)
    if "d1_migrations" not in existing:
        if existing - OWN:
            raise NotReady(
                f"The D1 database already holds {len(existing - OWN)} tables that this version did not create. Nothing was changed. "
                "Use an empty database, or read docs/D1.md about replacing its content"
            )
        client.write([(sql, []) for sql in BASE])  # both can be repeated without harm
    done = [name for (name,) in client.rows("select name from d1_migrations order by id")]
    if not done and existing - OWN:
        raise NotReady("Moving data into the D1 database was started but not finished. Run the import again (see docs/D1.md)")
    available = {file.name: file for file in files()}
    if unknown := set(done) - set(available):
        raise NotReady(f"The D1 database was changed by a newer version of this program ({', '.join(sorted(unknown))})")
    pending = [name for name in available if name not in done]
    for name in pending:
        statements = [(sql, []) for sql in split_script(available[name].read_text(encoding="utf-8"))]
        statements.append(("INSERT INTO d1_migrations (name) VALUES (?)", [name]))
        deliver(client, latest(client) + 1, secrets.token_hex(16), statements, timeout=60)
        logger.info("Applied the D1 migration %s", name)
    return pending
