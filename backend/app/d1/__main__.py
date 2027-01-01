"""Command line for the Cloudflare D1 database.

  python -m app.d1 check                 settings, connection, permission to write, migrations and number of records
  python -m app.d1 backup [FILE]         a complete copy in a new file (default: the folder "backups" in the data folder)
  python -m app.d1 verify                compares every record in D1 with the local copy
  python -m app.d1 import [--replace]    PostgreSQL (DATABASE_URL) to D1, then compares every record
  python -m app.d1 restore FILE [--replace]   a backup file to D1, then compares every record
  python -m app.d1 to-postgres [--name NAME]  D1 to a new PostgreSQL database, for going back

Stop the application before import and restore. Nothing prints the token, the IDs or the content of a record.
"""

import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ..config import settings
from ..db import replica
from . import transfer
from .client import D1Error
from .replica import latest
from .schema import NotReady, files, tables


def show(counts: dict[str, int]) -> None:
    for name, count in counts.items():
        if count:
            print(f"  {count:>7,}  {name}")
    print(f"  {sum(counts.values()):>7,}  records in {len(counts)} tables")


def check(_) -> None:
    client, started = replica.client, time.perf_counter()
    client.rows("select 1", attempts=1)
    print(f"Connected to Cloudflare D1 in {(time.perf_counter() - started) * 1000:.0f} ms")
    try:  # changes nothing: the second statement fails, and that undoes the first
        client.write([("CREATE TABLE _sentinel_write_test (a)", []), ("INSERT INTO _sentinel_missing_table VALUES (1)", [])])
    except D1Error as error:
        if "no such table" not in str(error):
            raise
    print("The token may write")
    existing = tables(client)
    if "d1_migrations" not in existing:
        print(f"Not set up yet. Existing tables: {len(existing)}")
        return
    done = [name for (name,) in client.rows("select name from d1_migrations order by id")]
    print(f"Migrations: {', '.join(done) or 'none'}. Waiting: {', '.join(f.name for f in files() if f.name not in done) or 'none'}")
    print(f"Save number {latest(client)}. Local copy: {replica.version()}")
    names = [t.name for t in transfer.MODELS if t.name in existing]
    counts = client.read([(f'select count(*) from "{name}"', []) for name in names])
    show({name: rows[0][0] for name, rows in zip(names, counts, strict=True)})


def backup(options) -> None:
    path = options.file or settings.data_dir / "backups" / f"d1-{transfer.stamp()}.db"
    version = transfer.save_to_file(replica.client, path)
    os.chmod(path, 0o600)
    print(f"Saved D1 (save number {version}) in {path}, {path.stat().st_size:,} bytes. It holds password hashes and encrypted keys: keep it private")


def verify(_) -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        fresh = Path(folder, "d1.db")
        for _attempt in range(3):  # the application may save something in between
            fresh.unlink(missing_ok=True)
            version = transfer.save_to_file(replica.client, fresh)
            if version == replica.version():
                break
        show(transfer.compare_files(fresh, replica.path))
    print("Every record in Cloudflare D1 is the same as in the local copy")


def _finish(path: Path, replace: bool) -> None:
    print("Uploading ...", flush=True)
    transfer.upload(replica.client, path, replace)
    print("Reading everything back from D1 ...", flush=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        fresh = Path(folder, "d1.db")
        transfer.save_to_file(replica.client, fresh)
        show(transfer.compare_files(path, fresh))
    print("Every record, table, index and relationship in Cloudflare D1 is the same as in the source")


def import_(options) -> None:
    if not settings.server_database_url.startswith("postgresql"):
        raise NotReady("DATABASE_URL has to point to the PostgreSQL database")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = Path(folder, "postgres.db")
        print("Reading PostgreSQL ...", flush=True)
        show(transfer.from_server(settings.server_database_url, path))
        _finish(path, options.replace)


def restore(options) -> None:
    if not options.file.exists():
        raise NotReady(f"{options.file} does not exist")
    _finish(options.file, options.replace)


def to_postgres(options) -> None:
    if not settings.server_database_url.startswith("postgresql"):
        raise NotReady("DATABASE_URL has to point to the PostgreSQL server")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = Path(folder, "d1.db")
        transfer.save_to_file(replica.client, path)
        url = transfer.create_server_database(settings.server_database_url, options.name)
        # The tables are made by Alembic, in a process that uses PostgreSQL.
        subprocess.run([sys.executable, "-c", "from app.db import upgrade_database; upgrade_database()"], check=True,
                       env=os.environ | {"DATABASE_BACKEND": "postgres", "DATABASE_URL": url})
        show(transfer.to_server(path, url))
    print(f"Every record is now also in the PostgreSQL database {options.name}. The existing database was not changed")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.d1", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True, metavar="COMMAND")
    for name, action in (("check", check), ("verify", verify), ("backup", backup), ("import", import_), ("restore", restore), ("to-postgres", to_postgres)):
        command = commands.add_parser(name)
        command.set_defaults(action=action)
        if name in ("backup", "restore"):
            command.add_argument("file", type=Path, nargs="?" if name == "backup" else None)
        if name in ("import", "restore"):
            command.add_argument("--replace", action="store_true", help="remove what is in the D1 database now")
        if name == "to-postgres":
            command.add_argument("--name", default="sentinel_from_d1", type=lambda v: v if v.replace("_", "").isalnum() else parser.error("letters, digits and _ only"))
    options = parser.parse_args()
    if replica is None:
        raise SystemExit("Set DATABASE_BACKEND=d1 first. For one command: DATABASE_BACKEND=d1 python -m app.d1 ...")
    try:
        options.action(options)
    except (D1Error, NotReady, transfer.Different) as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
