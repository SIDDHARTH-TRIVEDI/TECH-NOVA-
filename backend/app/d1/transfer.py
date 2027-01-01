"""Moves a complete database: PostgreSQL to a file, a file to D1, D1 to a file, and back to PostgreSQL.

The file is an ordinary SQLite database with the same tables. It is what is compared, and it is also the backup format.
"""

import logging
import secrets
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Integer, create_engine, func, insert, inspect, make_url, select, text
from sqlalchemy.engine import Engine

from ..models import Base
from .client import D1Client
from .replica import COMMITS, deliver, download, latest
from .schema import BASE, OWN, NotReady, files, tables
from .sql import adapt, adapt_many, split_script

logger = logging.getLogger(__name__)
ROWS, STATEMENTS_PER_CALL, BYTES_PER_CALL = 1000, 50, 2_000_000
MODELS = Base.metadata.sorted_tables  # every table comes after the tables it points to


class Different(Exception):
    """The two databases do not hold the same records."""


def new_file(path: Path) -> sqlite3.Connection:
    """An empty database with the tables of migrations/d1."""
    if path.exists():
        raise NotReady(f"{path} already exists")
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("BEGIN")
    for sql in BASE:
        connection.execute(sql)
    for file in files():
        for sql in split_script(file.read_text(encoding="utf-8")):
            connection.execute(sql)
        connection.execute("INSERT INTO d1_migrations (name) VALUES (?)", (file.name,))
    connection.execute("COMMIT")
    return connection


def _file_engine(path: Path) -> Engine:
    return create_engine(f"sqlite:///{path.as_posix()}")


def _normal(row) -> tuple:
    return tuple(bytes(v) if isinstance(v, bytearray | memoryview) else v for v in row)


def _ordered(table):
    return select(table).order_by(*table.primary_key.columns)


def copy_tables(source: Engine, target: Engine) -> dict[str, int]:
    """Every record of every table, with the types of the models. The target tables have to be empty."""
    counts = {}
    with source.connect() as reader, target.begin() as writer:
        if source.dialect.name == "postgresql":  # one unchanging picture of the whole database
            reader = reader.execution_options(isolation_level="REPEATABLE READ")
        for table in MODELS:
            if writer.scalar(select(func.count()).select_from(table)):
                raise NotReady(f"The table {table.name} of the target is not empty")
            counts[table.name] = 0
            for rows in reader.execute(_ordered(table)).partitions(ROWS):
                writer.execute(insert(table), [dict(zip(table.columns.keys(), row, strict=True)) for row in rows])
                counts[table.name] += len(rows)
        if target.dialect.name == "postgresql":  # numbers given out by the database go on after the highest one
            for table in MODELS:
                for column in table.primary_key.columns:
                    if isinstance(column.type, Integer) and column.autoincrement is not False and len(table.primary_key.columns) == 1 and not column.foreign_keys:
                        sequence = writer.scalar(text("select pg_get_serial_sequence(:table, :column)"), {"table": table.name, "column": column.name})
                        if sequence and counts[table.name]:
                            highest = writer.scalar(select(func.max(column)))
                            writer.execute(text("select setval(:sequence, :value)"), {"sequence": sequence, "value": highest})
    return counts


def compare(first: Engine, second: Engine) -> dict[str, int]:
    """Reads both completely and compares every value of every record. Returns the number of records per table."""
    counts, problems = {}, []
    with first.connect() as a, second.connect() as b:
        for table in MODELS:
            left = {tuple(getattr(row, c.key) for c in table.primary_key.columns): _normal(row) for row in a.execute(select(table))}
            right = {tuple(getattr(row, c.key) for c in table.primary_key.columns): _normal(row) for row in b.execute(select(table))}
            counts[table.name] = len(left)
            if left != right:
                missing, extra = len(left.keys() - right.keys()), len(right.keys() - left.keys())
                changed = sum(left[key] != right[key] for key in left.keys() & right.keys())
                problems.append(f"{table.name}: {missing} missing, {extra} extra, {changed} different")
    if problems:
        raise Different("; ".join(problems))
    return counts


def compare_files(first: Path, second: Path) -> dict[str, int]:
    """Like compare(), but on the stored values, with their types, the table definitions and the relationships."""
    a, b = sqlite3.connect(first), sqlite3.connect(second)
    try:
        definition = "select type, name, sql from sqlite_master where sql is not null and name not like 'sqlite_%' order by type, name"
        if a.execute(definition).fetchall() != b.execute(definition).fetchall():
            raise Different("The tables, indexes or triggers are not the same")
        if broken := b.execute("PRAGMA foreign_key_check").fetchall():
            raise Different(f"{len(broken)} records point to a record that does not exist")
        counts = {}
        for table in MODELS:
            columns = ", ".join(f'"{c.name}", typeof("{c.name}")' for c in table.columns)
            query = f'select {columns} from "{table.name}" order by {", ".join(chr(34) + c.name + chr(34) for c in table.primary_key.columns)}'
            left, right = a.execute(query).fetchall(), b.execute(query).fetchall()
            if left != right:
                raise Different(f"{table.name}: {len(left)} and {len(right)} records, {sum(x != y for x, y in zip(left, right, strict=False))} different")
            counts[table.name] = len(left)
        return counts
    finally:
        a.close()
        b.close()


def from_server(url: str, path: Path) -> dict[str, int]:
    """PostgreSQL to a new file. PostgreSQL is only read."""
    new_file(path).close()
    source, target = create_engine(url, hide_parameters=True), _file_engine(path)
    try:
        if missing := {t.name for t in MODELS} - set(inspect(source).get_table_names()):
            raise NotReady(f"The PostgreSQL database misses {len(missing)} tables. Start the application with it once, so its tables are brought up to date")
        copy_tables(source, target)
        return compare(source, target)
    finally:
        source.dispose()
        target.dispose()


def save_to_file(client: D1Client, path: Path) -> int:
    """D1 to a new file: a complete backup. Returns the save number."""
    if path.exists():
        raise NotReady(f"{path} already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        return download(client, connection)
    finally:
        connection.close()


def upload(client: D1Client, path: Path, replace: bool = False) -> dict[str, int]:
    """A file to D1. Existing tables are only removed with `replace`. Until the last step succeeded, the application refuses to use D1."""
    source = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        return _upload(client, source, replace)
    finally:
        source.close()


def _upload(client: D1Client, source: sqlite3.Connection, replace: bool) -> dict[str, int]:
    existing = tables(client)
    if existing - OWN and not replace:
        raise NotReady(f"The D1 database already holds {len(existing - OWN)} tables. Make a backup, then repeat this with --replace")
    client.write([(BASE[0], [])])
    version = latest(client)

    def send(statements) -> None:
        nonlocal version
        version += 1
        deliver(client, version, secrets.token_hex(16), statements, patience=120, timeout=90)

    # The save numbers are kept, so a program that still has an old copy cannot write into the new data.
    if remove := _in_reverse(client, existing - {COMMITS}):
        send([("PRAGMA defer_foreign_keys = on", []), *((f'DROP TABLE "{name}"', []) for name in remove)])
    objects = source.execute("select type, name, sql from sqlite_master where sql is not null and name not like 'sqlite_%' and name <> ? order by rowid", (COMMITS,)).fetchall()
    send([(sql, []) for kind, _, sql in objects if kind == "table"])

    waiting, size, counts = [], 0, {}
    for table in MODELS:
        names = [name for _, name, *_ in source.execute(f'PRAGMA table_info("{table.name}")')]
        statement = f'INSERT INTO "{table.name}" ({", ".join(chr(34) + n + chr(34) for n in names)}) VALUES ({", ".join("?" * len(names))})'
        rows = source.execute(f'select * from "{table.name}" order by rowid').fetchall()
        counts[table.name] = len(rows)
        for sql, params in adapt_many(statement, rows):
            waiting.append((sql, params))
            size += len(sql) + sum(len(p) for p in params if isinstance(p, str))
            if len(waiting) >= STATEMENTS_PER_CALL or size > BYTES_PER_CALL:
                send(waiting)
                waiting, size = [], 0
    # A record may point to a later one of the same table, which D1 accepts within one statement.
    send([*waiting, *((sql, []) for kind, _, sql in objects if kind != "table")])
    send([adapt("INSERT INTO d1_migrations (id, name, applied_at) VALUES (?, ?, ?)", row)
          for row in source.execute("select id, name, applied_at from d1_migrations order by id")])
    return counts


def _in_reverse(client: D1Client, names: set[str]) -> list[str]:
    """Tables that point to others come first, so removing one never touches the rows of another."""
    points_to = {name: {row[0] for row in client.rows(f"select \"table\" from pragma_foreign_key_list('{name}')")} & names - {name} for name in sorted(names)}
    order = []
    while points_to:
        free = [name for name in points_to if not any(name in others for others in points_to.values())]
        if not free:  # a circle: the check at the end of the batch decides
            free = list(points_to)
        for name in free:
            order.append(name)
            del points_to[name]
    return order


def to_server(path: Path, url: str) -> dict[str, int]:
    """A file to an empty PostgreSQL database whose tables exist. Nothing is ever overwritten."""
    source, target = _file_engine(path), create_engine(url, hide_parameters=True)
    try:
        copy_tables(source, target)
        return compare(source, target)
    finally:
        source.dispose()
        target.dispose()


def create_server_database(url: str, name: str) -> str:
    """A new database next to the existing one. Returns its address."""
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            if connection.scalar(text("select 1 from pg_database where datname = :name"), {"name": name}):
                raise NotReady(f"The PostgreSQL database {name} already exists. Choose another name with --name")
            connection.execute(text(f'create database "{name}"'))
    finally:
        admin.dispose()
    return make_url(url).set(database=name).render_as_string(hide_password=False)


def stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
