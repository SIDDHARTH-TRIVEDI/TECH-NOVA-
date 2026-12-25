from pathlib import Path
from typing import Annotated

from alembic import command
from alembic.config import Config
from fastapi import Depends, Request
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from .config import settings

IS_SQLITE = settings.database_url.startswith("sqlite")
engine = create_engine(
    settings.database_url,
    pool_pre_ping=not IS_SQLITE,
    connect_args={"check_same_thread": False, "timeout": 30} if IS_SQLITE else {"timeout": 10},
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
        write = connection.get_execution_options().get("sentinel_write")
        connection.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")


def upgrade_database() -> None:
    config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
    command.upgrade(config, "head")


def write_session() -> Session:
    return Session(write_engine, expire_on_commit=False)


def read_session() -> Session:
    return Session(engine, expire_on_commit=False)


def _session(request: Request):
    with read_session() if request.method == "GET" else write_session() as session:
        yield session


Db = Annotated[Session, Depends(_session)]
