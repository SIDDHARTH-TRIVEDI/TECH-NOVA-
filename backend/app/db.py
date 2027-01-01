from pathlib import Path
from typing import Annotated

from alembic import command
from alembic.config import Config
from fastapi import Depends, Request
from sqlalchemy import create_engine, event, make_url
from sqlalchemy.orm import Session

from .config import settings
from .d1.client import D1Client, D1Error, D1Unavailable
from .d1.replica import OutcomeUnknown, Replica
from .d1.schema import NotReady, files, migrate

# With Cloudflare D1 the engine works on the local copy, which sends every change to D1 when it is committed.
IS_D1 = settings.database_backend == "d1"
IS_SQLITE = settings.database_url.startswith("sqlite")
replica = None
if IS_D1:
    replica = Replica(
        D1Client(settings.cloudflare_account_id, settings.d1_database_id, settings.cloudflare_api_token.get_secret_value(), settings.cloudflare_api_url),
        Path(make_url(settings.database_url).database),
    )
engine = create_engine(
    settings.database_url,
    hide_parameters=True,  # error messages end up in the logs, and values do not belong there
    pool_pre_ping=not IS_SQLITE,
    connect_args=({"check_same_thread": False, "timeout": 30} | ({"factory": replica.connection_class} if replica else {})) if IS_SQLITE else {"timeout": 10},
    **({"pool_size": 20} if replica else {}),  # savers wait for each other while D1 answers
)
# Writers take SQLite's lock up front, so a session never has to upgrade from reading to writing.
write_engine = engine.execution_options(sentinel_write=True)

if IS_SQLITE:

    @event.listens_for(engine, "connect")
    def _configure(connection, _):
        connection.isolation_level = None
        for pragma in ("journal_mode=WAL", "foreign_keys=ON", "synchronous=NORMAL"):
            connection.execute(f"PRAGMA {pragma}")

    @event.listens_for(engine, "begin")
    def _begin(connection):
        if replica:
            replica.before_transaction()
        write = connection.get_execution_options().get("sentinel_write")
        connection.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")


def upgrade_database() -> None:
    """Brings the tables up to date. With D1 it also loads the local copy."""
    if replica:
        _open_d1()
        return
    config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
    command.upgrade(config, "head")


def _open_d1() -> None:
    try:
        migrate(replica.client)
        replica.reload()
    except D1Unavailable as error:
        if replica.version() is None or replica.migrations() != [file.name for file in files()]:
            raise SystemExit(f"{error}. There is no local copy to start with, so an internet connection is needed the first time") from None
        replica.offline(error)
    except (D1Error, NotReady) as error:
        raise SystemExit(f"The Cloudflare D1 database cannot be used: {error}") from None


def write_session() -> Session:
    return Session(write_engine, expire_on_commit=False)


def read_session() -> Session:
    return Session(engine, expire_on_commit=False)


def _session(request: Request):
    with read_session() if request.method == "GET" else write_session() as session:
        yield session


def outcome_unknown(error: BaseException) -> bool:
    """The connection to D1 broke during a save, and D1 could not be asked whether it was stored."""
    return isinstance(getattr(error, "orig", None), OutcomeUnknown)


Db = Annotated[Session, Depends(_session)]
