"""The local copy of the D1 database, and saving to both.

Every save has a number, stored in the table _sentinel_commits together with a random receipt. The batch that changes
the data also inserts the next number, which gives two guarantees:

* When a connection breaks, the receipt tells whether D1 carried out the batch. Nothing is lost or saved twice.
* When something else has written to D1 meanwhile, the number is taken, so nothing is saved on top of outdated data.
"""

import logging
import re
import secrets
import sqlite3
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from .client import D1Client, D1Error, D1Misconfigured, D1Unavailable, Statement
from .sql import CHANGES_DATA, CHANGES_SCHEMA, adapt, adapt_many

logger = logging.getLogger(__name__)

COMMITS = "_sentinel_commits"
PATIENCE = 20  # seconds to keep trying before a save fails
CHECK_SECONDS, CHECK_SECONDS_OFFLINE = 60, 10
PAGE, TABLES_PER_CALL = 1000, 8
SAVEPOINT = re.compile(r"\s*(SAVEPOINT|ROLLBACK TO(?: SAVEPOINT)?|RELEASE(?: SAVEPOINT)?)\s+(.+?)\s*;?\s*", re.I)
RETURNING = re.compile(r"\bRETURNING\b", re.I)
ENDS_TRANSACTION = re.compile(r"\s*(COMMIT|END|ROLLBACK)\b", re.I)


class Conflict(D1Error):
    """Something else has written to the database. Nothing of this save was stored."""


class OutcomeUnknown(sqlite3.OperationalError):
    """The connection broke while saving, and afterwards D1 could not be asked whether the batch arrived."""


def latest(client: D1Client, attempts: int = 3) -> int:
    return int(client.rows(f"select coalesce(max(version), -1) from {COMMITS}", attempts=attempts)[0][0])


def deliver(client: D1Client, version: int, receipt: str, statements: list[Statement], patience: float = PATIENCE, timeout: float | None = None) -> list[int] | None:
    """Save one batch under this number, exactly once. Returns the changed rows per statement, or None if D1's answer was lost."""
    batch = [(f"INSERT INTO {COMMITS} (version, receipt) VALUES ({version}, ?)", [receipt]), *statements]
    deadline, attempt, sent = time.monotonic() + patience, 0, False

    def owner() -> str | None:
        found = client.rows(f"select receipt from {COMMITS} where version = {version}", attempts=2)
        return found[0][0] if found else None

    while True:
        attempt += 1
        try:
            return client.write(batch, timeout)[1:]
        except D1Unavailable as error:
            sent = sent or error.sent
            try:
                if sent and owner() == receipt:
                    return None
            except D1Unavailable:
                pass
            if time.monotonic() > deadline or attempt >= 4:
                raise D1Unavailable(str(error), sent) from None
            time.sleep(min(attempt, 3) * 0.5)
        except D1Error as error:
            if COMMITS in str(error) and "UNIQUE" in str(error):
                if owner() == receipt:  # an earlier attempt arrived after all
                    return None
                raise Conflict("The database was changed by another program") from None
            raise


def _read_page(client: D1Client, tables: list[tuple[str, str, int]], page: int) -> list[list[list]]:
    """The next rows of several tables: (name, columns, last rowid). A too large answer is asked for in smaller parts."""
    try:
        return client.read([
            (f'SELECT CAST(rowid AS TEXT), {columns} FROM "{name}" WHERE rowid > {after} ORDER BY rowid LIMIT {page}', [])
            for name, columns, after in tables
        ])
    except (D1Unavailable, D1Misconfigured):
        raise
    except D1Error:
        if len(tables) > 1:
            return [_read_page(client, [table], page)[0] for table in tables]
        if page == 1:
            raise
        return _read_page(client, tables, max(1, page // 10))


def _columns(connection: sqlite3.Connection, table: str) -> tuple[list[str], list[str], list]:
    """How to read each column without losing anything on the way through JSON, and how to turn it back."""
    names, expressions, convert = [], [], []
    for _, name, kind, *_ in connection.execute(f'PRAGMA table_info("{table}")').fetchall():
        names.append(name)
        if "INT" in kind.upper():  # JSON numbers lose digits above 2^53
            expressions.append(f'CAST("{name}" AS TEXT)')
            convert.append(int)
        elif "BLOB" in kind.upper():
            expressions.append(f'CASE WHEN "{name}" IS NULL THEN NULL ELSE hex("{name}") END')
            convert.append(bytes.fromhex)
        else:
            expressions.append(f'"{name}"')
            convert.append(None)
    return names, expressions, convert


def _fill(client: D1Client, connection: sqlite3.Connection) -> None:
    objects = [
        (kind, name, sql) for kind, name, sql in client.rows("select type, name, sql from sqlite_master where sql is not null order by rowid")
        if not name.startswith(("sqlite_", "_cf_"))
    ]
    for kind, name in connection.execute("select type, name from sqlite_master where type in ('table', 'view') and name not like 'sqlite_%'").fetchall():
        connection.execute(f'DROP {kind} "{name}"')
    waiting = []
    for kind, name, sql in objects:
        if kind == "table":
            connection.execute(sql)
            waiting.append((name, *_columns(connection, name), 0))
    while waiting:
        group, waiting = waiting[:TABLES_PER_CALL], waiting[TABLES_PER_CALL:]
        pages = _read_page(client, [(name, ", ".join(expressions), after) for name, _, expressions, _, after in group], PAGE)
        for (name, names, expressions, convert, _), rows in zip(group, pages, strict=True):
            if not rows:
                continue
            quoted = ", ".join(f'"{n}"' for n in names)
            connection.executemany(
                f'INSERT INTO "{name}" ({quoted}) VALUES ({", ".join("?" * len(names))})',
                [[v if v is None or c is None else c(v) for v, c in zip(row[1:], convert, strict=True)] for row in rows],
            )
            waiting.append((name, names, expressions, convert, int(rows[-1][0])))
    for kind, _, sql in objects:  # after the rows: building an index once is faster, and triggers must not run
        if kind != "table":
            connection.execute(sql)


def download(client: D1Client, connection: sqlite3.Connection) -> int:
    """Replaces everything in a local SQLite database by the content of D1, in one transaction. Returns the save number."""
    connection.isolation_level = None
    connection.execute("PRAGMA foreign_keys=OFF")
    for _ in range(4):
        connection.execute("BEGIN IMMEDIATE")
        try:
            version = latest(client)
            _fill(client, connection)
            if latest(client) == version:
                if broken := connection.execute("PRAGMA foreign_key_check").fetchall():
                    logger.critical("%s records in Cloudflare D1 point to a record that does not exist", len(broken))
                connection.execute("COMMIT")
                return version
        finally:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
    raise D1Unavailable("Cloudflare D1 is being changed all the time, so no complete copy could be made")


class RecordingCursor(sqlite3.Cursor):
    def execute(self, sql, parameters=()):
        before = self.connection.total_changes
        self.connection.expect(sql)
        super().execute(sql, parameters)
        self.connection.note(sql, [parameters], before)
        return self

    def executemany(self, sql, parameters):
        before, rows = self.connection.total_changes, list(parameters)
        self.connection.expect(sql)
        super().executemany(sql, rows)
        self.connection.note(sql, rows, before)
        return self


class RecordingConnection(sqlite3.Connection):
    """Notes what a transaction changed in the copy. Its commit first saves the same changes in D1."""

    replica: "Replica"

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self._start()

    def _start(self) -> None:
        self._changes: list[tuple[str, list]] = []
        self._savepoints: list[tuple[str, int, int]] = []  # name, number of recorded changes, counted rows
        self._counted = self.total_changes  # where counting the rows of this transaction starts

    def cursor(self, factory=RecordingCursor):
        return super().cursor(factory)

    # The built-in versions would use a plain cursor.
    def execute(self, sql, parameters=()):
        return self.cursor().execute(sql, parameters)

    def executemany(self, sql, parameters):
        return self.cursor().executemany(sql, parameters)

    def expect(self, sql: str) -> None:
        if CHANGES_SCHEMA.match(sql):
            raise sqlite3.NotSupportedError("Change the tables with a new file in migrations/d1")
        if ENDS_TRANSACTION.match(sql) and not SAVEPOINT.fullmatch(sql):
            raise sqlite3.NotSupportedError("Use commit() or rollback()")

    def executescript(self, sql):
        raise sqlite3.NotSupportedError("Scripts are not recorded")

    def note(self, sql: str, rows: list, before: int) -> None:
        changed = self.total_changes - before
        if CHANGES_DATA.match(sql):
            # SQLite counts the rows of a statement with RETURNING later, when its result has been read.
            if changed or RETURNING.search(sql):
                self._changes.append((sql, rows))
        elif changed:
            raise sqlite3.NotSupportedError("This statement changes data in a form that is not recorded")
        elif match := SAVEPOINT.fullmatch(sql):
            kind, name = match.group(1).upper(), match.group(2)
            if kind == "SAVEPOINT":
                self._savepoints.append((name, len(self._changes), self.total_changes))
                return
            while self._savepoints and self._savepoints[-1][0] != name:
                self._savepoints.pop()
            if self._savepoints and kind.startswith("ROLLBACK"):
                _, recorded, counted = self._savepoints[-1]
                del self._changes[recorded:]
                self._counted += self.total_changes - counted
            elif self._savepoints:
                self._savepoints.pop()

    def rollback(self) -> None:
        super().rollback()
        self._start()

    def commit(self) -> None:
        changes = self.total_changes - self._counted
        if changes:
            try:
                if not self._changes:
                    raise sqlite3.NotSupportedError("Data was changed in a way that is not recorded")
                self.replica.save(self, self._changes, changes)
            except BaseException:
                self.rollback()
                raise
        try:
            super().commit()
            self._start()
        except sqlite3.Error:
            if not changes:
                raise
            # D1 has the data, so the save did succeed. Only the copy is behind.
            logger.critical("Saved in Cloudflare D1, but the local copy could not follow. It is loaded again", exc_info=True)
            self.replica.stale.set()
            self.rollback()


class Replica:
    def __init__(self, client: D1Client, path: Path):
        self.client, self.path = client, path
        self.connection_class = type("ReplicaConnection", (RecordingConnection,), {"replica": self})
        self.online, self.problem, self.checked_at = False, "Not connected yet", None
        self.stale = threading.Event()  # the copy differs from D1 and has to be loaded again
        self._loading = threading.Lock()
        self._wake, self._stop, self._thread = threading.Event(), threading.Event(), None

    # --- state ---

    def _reached(self) -> None:
        if not self.online and self.checked_at:
            logger.info("Cloudflare D1 can be reached again")
        self.online, self.problem, self.checked_at = True, None, datetime.now(UTC)

    def offline(self, error: D1Error) -> None:
        if self.online or self.checked_at is None:
            logger.error("%s. Records can be read, but nothing can be saved until the connection is back", error)
        self.online, self.problem, self.checked_at = False, str(error), datetime.now(UTC)
        self._wake.set()

    def status(self) -> dict:
        return {"online": self.online, "problem": self.problem, "checked_at": self.checked_at}

    def _open(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=60, isolation_level=None, check_same_thread=False)
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def version(self) -> int | None:
        """The number of the last save in the copy, or None without a usable copy."""
        if not self.path.exists():
            return None
        connection = self._open()
        try:
            return connection.execute(f"select max(version) from {COMMITS}").fetchone()[0]
        except sqlite3.Error:
            return None
        finally:
            connection.close()

    def migrations(self) -> list[str]:
        connection = self._open()
        try:
            return [name for (name,) in connection.execute("select name from d1_migrations order by id")]
        except sqlite3.Error:
            return []
        finally:
            connection.close()

    # --- reading ---

    def reload(self) -> int:
        with self._loading:
            started, connection = time.monotonic(), self._open()
            try:
                self.stale.clear()
                version = download(self.client, connection)
                self._reached()
            except D1Error as error:
                self.stale.set()
                if isinstance(error, D1Unavailable | D1Misconfigured):
                    self.offline(error)
                raise
            except BaseException:
                self.stale.set()
                raise
            finally:
                connection.close()
        logger.info("Loaded the database from Cloudflare D1: save number %s, %.1f s", version, time.monotonic() - started)
        return version

    def before_transaction(self) -> None:
        if self.stale.is_set() and self.online:
            try:
                self.reload()
            except (D1Error, sqlite3.Error) as error:
                logger.error("The copy of the database is out of date and could not be loaded: %s", error)

    # --- saving ---

    def save(self, connection: RecordingConnection, changes: list[tuple[str, list]], changed: int) -> None:
        cursor = sqlite3.Cursor(connection)  # not recorded
        version = (cursor.execute(f"select max(version) from {COMMITS}").fetchone()[0] or 0) + 1
        receipt = secrets.token_hex(16)
        statements = [statement for sql, rows in changes for statement in adapt_many(sql, rows)]
        try:
            counts = deliver(self.client, version, receipt, statements)
        except Conflict as error:
            logger.warning("Not saved: %s. The copy is loaded again", error)
            self.stale.set()
            raise sqlite3.IntegrityError(str(error)) from None
        except (D1Unavailable, D1Misconfigured) as error:
            self.offline(error)
            if isinstance(error, D1Unavailable) and error.sent:
                self.stale.set()  # when D1 can be reached again, the copy shows what really happened
                raise OutcomeUnknown(f"It is not known whether this was saved: {error}") from None
            raise sqlite3.OperationalError(f"Not saved: {error}") from None
        except D1Error as error:
            self._reached()
            if "constraint" in str(error):  # the copy accepted it, so the two are no longer the same
                logger.critical("Cloudflare D1 refused a change that the local copy accepted: %s", error)
                self.stale.set()
                raise sqlite3.IntegrityError(str(error)) from None
            logger.error("Cloudflare D1 refused a change: %s", error)
            raise sqlite3.OperationalError(str(error)) from None
        self._reached()
        cursor.execute(f"INSERT INTO {COMMITS} (version, receipt) VALUES (?, ?)", (version, receipt))
        if counts is not None and sum(counts) != changed:
            logger.critical("Save number %s changed a different number of rows in Cloudflare D1 than in the copy. The copy is loaded again", version)
            self.stale.set()

    # --- watching ---

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._watch, name="d1-watch", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _watch(self) -> None:
        while True:
            offline = self._wake.wait(CHECK_SECONDS)
            self._wake.clear()
            if self._stop.wait(CHECK_SECONDS_OFFLINE if offline else 0):
                return
            try:
                self.check()
            except Exception:
                logger.exception("Checking the connection to Cloudflare D1 failed")

    def check(self) -> bool:
        """Is D1 there, and is the copy the same? If something else wrote to D1, the copy is loaded again."""
        try:
            remote = latest(self.client, attempts=1)
            self._reached()
            if self.stale.is_set() or remote != self.version():
                connection = self._open()
                try:  # a save may be halfway: in D1, but not in the copy yet. With the lock it is not
                    connection.execute("BEGIN IMMEDIATE")
                    differs = latest(self.client) != connection.execute(f"select max(version) from {COMMITS}").fetchone()[0]
                    connection.execute("ROLLBACK")
                finally:
                    connection.close()
                if differs or self.stale.is_set():
                    if differs:
                        logger.warning("Another program changed the Cloudflare D1 database. The copy is loaded again")
                    self.reload()
        except D1Error as error:
            self.offline(error)
            return False
        return True
