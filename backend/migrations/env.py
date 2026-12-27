from alembic import context

from app.db import IS_SQLITE, write_engine
from app.models import Base

if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported")

with write_engine.connect() as connection:
    # SQLite changes a table by building a new one and dropping the old one. With foreign keys on, dropping it
    # would also delete every row that points to it. The switch only works outside a transaction.
    driver = connection.connection.driver_connection
    if IS_SQLITE:
        driver.execute("PRAGMA foreign_keys=OFF")
    try:
        context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
        if IS_SQLITE and (broken := connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()):
            raise SystemExit(f"The migration was undone: {len(broken)} records would lose their connection")
        connection.commit()
    finally:
        connection.rollback()
        if IS_SQLITE:
            driver.execute("PRAGMA foreign_keys=ON")
