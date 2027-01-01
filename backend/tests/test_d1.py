"""Cloudflare D1: adapting statements, saving exactly once, failures, migrations and moving data."""

import json
import sqlite3
import uuid
from pathlib import Path

import pytest
from fake_d1 import ACCOUNT, DATABASE, TOKEN, FakeD1
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from app.d1 import replica as replica_module
from app.d1 import schema
from app.d1.client import D1Client, D1Error, D1Misconfigured
from app.d1.replica import OutcomeUnknown, Replica
from app.d1.sql import adapt, adapt_many, split_script
from app.models import Base, Indicator, Notification, Organization, Role, User, now


@pytest.fixture
def fake():
    server = FakeD1()
    yield server
    server.stop()


def client_for(fake, token=TOKEN):
    return D1Client(ACCOUNT, DATABASE, token, fake.url, timeout=5)


@pytest.fixture
def d1(fake, tmp_path, monkeypatch):
    monkeypatch.setattr(replica_module.time, "sleep", lambda _: None)
    copy = Replica(client_for(fake), tmp_path / "copy.db")
    schema.migrate(copy.client)
    copy.reload()
    return copy


@pytest.fixture
def connection(d1):
    opened = sqlite3.connect(d1.path, factory=d1.connection_class, isolation_level=None)
    opened.execute("PRAGMA foreign_keys=ON")
    yield opened
    opened.close()


def same(fake, path) -> bool:
    copy = sqlite3.connect(path)
    try:
        for table in Base.metadata.tables:
            query = f'select * from "{table}" order by rowid'
            if fake.query(query) != copy.execute(query).fetchall():
                return False
        return True
    finally:
        copy.close()


def add_role(connection, key, commit=True):
    connection.execute("BEGIN IMMEDIATE")
    connection.execute("INSERT INTO roles (key, label, description, permissions) VALUES (?, ?, ?, ?)", (key, "L", "", "[]"))
    if commit:
        connection.commit()


# --- Statements ---

VALUES = [5, 2**62, -(2**63), True, None, b"\x00\xff", 1.5, "it's a ? \"mark\"", "", "नमस्ते", "5"]


def test_values_keep_their_type(fake):
    fake.query("create table t (a, b, c, d, e, f, g, h, i, j, k)")
    sql, params = adapt(f"INSERT INTO t VALUES ({', '.join('?' * len(VALUES))})", VALUES)
    client_for(fake).write([(sql, params)])
    [stored] = fake.query("select * from t")
    assert list(stored) == [1 if v is True else v for v in VALUES]
    assert [type(v) for v in stored] == [int if v is True else type(v) for v in VALUES]
    assert "mark" not in sql and "नमस्ते" not in sql  # text is always a parameter


def test_question_marks_in_text_are_not_parameters():
    assert adapt("select '?', \"a?\", ? /* ? */ -- ?\n", ["x"]) == ("select '?', \"a?\", ? /* ? */ -- ?\n", ["x"])
    with pytest.raises(ValueError):
        adapt("select ?", ["a", "b"])


@pytest.mark.parametrize("count", [60, 99, 250, 6000])
def test_long_lists(fake, count):
    fake.query("create table t (id text, n integer)")
    fake.db.executemany("insert into t values (?, ?)", [(f"k{i}", i) for i in range(count + 10)])
    texts = adapt(f"DELETE FROM t WHERE n >= ? AND id IN ({', '.join('?' * count)})", [0, *(f"k{i}" for i in range(count))])
    assert client_for(fake).write([texts]) == [count]
    numbers = adapt(f"DELETE FROM t WHERE n IN ({', '.join('?' * count)})", list(range(count, count * 2)))
    assert client_for(fake).write([numbers]) == [10]


def test_many_parameters(fake):
    fake.query("create table t (a text, b real, c integer)")
    values = [v for i in range(80) for v in (f"text ? {i}", i + 0.5, i)]
    sql, params = adapt(f"INSERT INTO t VALUES {', '.join(['(?, ?, ?)'] * 80)}", values)
    assert len(params) == 1 and client_for(fake).write([(sql, params)]) == [80]
    assert [v for row in fake.query("select * from t order by rowid") for v in row] == values


def test_many_rows_become_few_statements(fake):
    fake.query('create table t (a text, "b" real, c integer)')
    rows = [(f"{i} " + "x" * 400, i / 3, i if i % 2 else None) for i in range(3000)]
    statements = adapt_many('INSERT INTO t (a, "b", c) VALUES (?, ?, ?)', rows)
    assert len(statements) == 3
    assert sum(client_for(fake).write(statements)) == 3000
    assert fake.query("select * from t order by rowid") == rows


def test_scripts_are_split_correctly():
    script = "-- one; two\nCREATE TABLE a (b TEXT DEFAULT ';');\nCREATE TRIGGER x BEFORE UPDATE ON a\nBEGIN\n  SELECT 1;\n  SELECT 2;\nEND;\n-- end\n"
    assert [s.split()[-1] for s in split_script(script)] == ["';');", "END;"]
    with pytest.raises(ValueError):
        split_script("SELECT 1")


# --- Saving ---

def test_a_save_reaches_both(fake, d1, connection):
    add_role(connection, "one")
    assert fake.query("select key from roles") == [("one",)] == connection.execute("select key from roles").fetchall()
    assert d1.version() == fake.query("select max(version) from _sentinel_commits")[0][0]
    assert same(fake, d1.path) and not d1.stale.is_set()


def test_nothing_is_sent_without_changes(fake, connection):
    calls = fake.calls
    connection.execute("BEGIN IMMEDIATE")
    connection.execute("UPDATE roles SET label = 'x' WHERE key = 'nobody'")
    connection.commit()
    add_role(connection, "one", commit=False)
    connection.rollback()
    assert fake.calls == calls and fake.query("select count(*) from roles") == [(0,)]


def test_savepoints(fake, connection):
    add_role(connection, "kept", commit=False)
    connection.execute("SAVEPOINT a")
    connection.execute("INSERT INTO roles (key, label, description, permissions) VALUES ('undone', '', '', '[]')")
    connection.execute("ROLLBACK TO SAVEPOINT a")
    connection.execute("RELEASE SAVEPOINT a")
    connection.commit()
    assert fake.query("select key from roles") == [("kept",)]


def test_statements_that_return_rows(fake, d1, connection):
    """SQLite counts their rows only when the result has been read."""
    connection.execute("BEGIN IMMEDIATE")
    sql = "INSERT INTO roles (key, label, description, permissions) VALUES (?, '', '', '[]') RETURNING key"
    assert connection.execute(sql, ("one",)).fetchall() == [("one",)]
    connection.commit()
    connection.execute("BEGIN IMMEDIATE")
    assert connection.execute("DELETE FROM roles WHERE key = 'nobody' RETURNING key").fetchall() == []
    connection.commit()
    assert fake.query("select key from roles") == [("one",)] and same(fake, d1.path) and not d1.stale.is_set()


def test_a_refused_batch_changes_nothing(fake, d1, connection):
    fake.query("INSERT INTO roles (key, label, description, permissions) VALUES ('two', '', '', '[]')")  # unknown to the copy
    connection.execute("BEGIN IMMEDIATE")
    connection.executemany("INSERT INTO roles (key, label, description, permissions) VALUES (?, '', '', '[]')", [("one",), ("two",)])
    with pytest.raises(sqlite3.IntegrityError):
        connection.commit()
    assert fake.query("select key from roles") == [("two",)] and not connection.in_transaction
    assert connection.execute("select count(*) from roles").fetchone() == (0,)
    d1.before_transaction()  # what the application does before each transaction
    assert connection.execute("select key from roles").fetchall() == [("two",)]


def test_no_connection(fake, d1, connection):
    fake.problems = ["down"] * 20
    add_role(connection, "one", commit=False)
    with pytest.raises(sqlite3.OperationalError):
        connection.commit()
    assert not d1.online and not connection.in_transaction
    assert connection.execute("select count(*) from roles").fetchone() == (0,)
    assert fake.query("select count(*) from roles") == [(0,)]
    fake.problems = []
    assert d1.check() and d1.online
    add_role(connection, "one")
    assert same(fake, d1.path)


@pytest.mark.parametrize("problems", [["lost"], ["down"], ["limit", "down"], ["lost", "down"], ["down", "lost", "limit"]])
def test_interrupted_saves_are_stored_once(fake, d1, connection, problems):
    fake.problems = problems
    add_role(connection, "one")
    assert fake.query("select key from roles") == [("one",)]
    assert same(fake, d1.path) and d1.version() == fake.query("select max(version) from _sentinel_commits")[0][0]


def test_unknown_outcome(fake, d1, connection):
    """The batch arrived, but neither the answer nor any later question came through."""
    fake.problems = ["lost"] + ["down"] * 20
    add_role(connection, "one", commit=False)
    with pytest.raises(OutcomeUnknown):
        connection.commit()
    assert connection.execute("select count(*) from roles").fetchone() == (0,)
    fake.problems = []
    d1.check()
    assert connection.execute("select key from roles").fetchall() == [("one",)]


def test_another_program_wrote(fake, d1, connection):
    version = d1.version() + 1
    fake.query("INSERT INTO _sentinel_commits VALUES (?, 'somebody else')", version)
    fake.query("INSERT INTO roles (key, label, description, permissions) VALUES ('theirs', '', '', '[]')")
    add_role(connection, "ours", commit=False)
    with pytest.raises(sqlite3.IntegrityError):
        connection.commit()
    d1.before_transaction()
    add_role(connection, "ours")
    assert fake.query("select key from roles order by key") == [("ours",), ("theirs",)] and same(fake, d1.path)


def test_the_check_notices_other_programs(fake, d1):
    fake.query("INSERT INTO _sentinel_commits VALUES (?, 'somebody else')", d1.version() + 1)
    fake.query("INSERT INTO roles (key, label, description, permissions) VALUES ('theirs', '', '', '[]')")
    assert d1.check() and same(fake, d1.path)


def test_different_results_are_noticed(fake, d1, connection, caplog):
    add_role(connection, "one")
    fake.query("DELETE FROM roles")  # not through the application
    connection.execute("BEGIN IMMEDIATE")
    connection.execute("UPDATE roles SET label = 'x'")
    connection.commit()
    assert d1.stale.is_set() and any(r.levelname == "CRITICAL" for r in caplog.records)
    d1.before_transaction()
    assert same(fake, d1.path)


def test_unrecorded_statements_are_refused(connection):
    connection.execute("BEGIN IMMEDIATE")
    for sql in ("DROP TABLE roles", "COMMIT", "WITH x AS (SELECT 'a') INSERT INTO roles SELECT 'a', '', '', '[]' FROM x"):
        with pytest.raises(sqlite3.NotSupportedError):
            connection.execute(sql)
    connection.rollback()


def test_through_sqlalchemy(fake, d1):
    engine = create_engine(f"sqlite:///{d1.path.as_posix()}", connect_args={"factory": d1.connection_class})
    with Session(engine, expire_on_commit=False) as session:
        session.add(Role(key="admin", label="Admin", description="", permissions=["a"]))
        org = Organization(name="Bank ?", kind="bank", state="Delhi", profile={"a": [1, 2.5, None]})
        person = User(email="a@b.test", full_name="A 'quoted' name", role="admin", org=org, password_hash="x", public_key="k", signing_key=b"\x00\x01")
        session.add_all([person, *(Indicator(type="domain", value=f"{i}.test", first_seen=now(), last_seen=now()) for i in range(300))])
        session.flush()
        session.add_all([Notification(user_id=person.id, title=f"N{i}") for i in range(150)])  # numbered by the database
        session.commit()
        assert len(set(session.scalars(select(Notification.id)))) == 150
    engine.dispose()
    assert same(fake, d1.path) and fake.query("select signing_key from users") == [(b"\x00\x01",)]
    d1.reload()
    assert same(fake, d1.path)


# --- Loading, migrations and settings ---

def test_loading_keeps_every_value(fake, d1):
    fake.query("create table t (id integer primary key, big bigint, r float, j json, b blob, s varchar(5))")
    rows = [(i, 2**62 + i, i / 7, json.dumps({"n": i}), bytes([i % 256]) if i % 3 else None, None if i % 2 else "5") for i in range(1, 2500)]
    fake.db.executemany("insert into t values (?, ?, ?, ?, ?, ?)", rows)
    d1.reload()
    copy = sqlite3.connect(d1.path)
    assert copy.execute("select * from t order by id").fetchall() == rows
    copy.close()


def test_migrations_match_the_models(fake, d1):
    """The D1 files, the Alembic revisions and the models describe the same tables."""
    engine = create_engine(f"sqlite:///{d1.path.as_posix()}")
    fresh = create_engine("sqlite://")
    Base.metadata.create_all(fresh)

    def describe(bind):
        found = inspect(bind)
        return {table: {
            "columns": {c["name"]: (str(c["type"]), c["nullable"]) for c in found.get_columns(table)},
            "primary": found.get_pk_constraint(table)["constrained_columns"],
            "foreign": sorted((k["constrained_columns"], k["referred_table"], str(k["options"])) for k in found.get_foreign_keys(table)),
            "indexes": sorted((i["name"], i["column_names"], i["unique"], str({k: str(v) for k, v in i["dialect_options"].items()})) for i in found.get_indexes(table)),
            "unique": sorted(u["column_names"] for u in found.get_unique_constraints(table)),
            "checks": sorted(c["sqltext"] for c in found.get_check_constraints(table)),
        } for table in Base.metadata.tables}

    assert describe(engine) == describe(fresh)
    engine.dispose()
    assert schema.migrate(d1.client) == []  # nothing is applied twice


def test_other_databases_are_left_alone(fake):
    fake.query("create table important (a)")
    with pytest.raises(schema.NotReady, match="Nothing was changed"):
        schema.migrate(client_for(fake))
    assert fake.query("select name from sqlite_master") == [("important",)]


def test_an_unfinished_import_is_refused(fake, d1):
    fake.query("delete from d1_migrations")
    with pytest.raises(schema.NotReady, match="not finished"):
        schema.migrate(d1.client)


def test_a_failed_migration_changes_nothing(fake, d1, tmp_path, monkeypatch):
    Path(tmp_path, "9.sql").write_text("CREATE TABLE extra (a);\nINSERT INTO nowhere VALUES (1);\n")
    monkeypatch.setattr(schema, "files", lambda real=schema.files: [*real(), tmp_path / "9.sql"])
    with pytest.raises(D1Error):
        schema.migrate(d1.client)
    assert not fake.query("select 1 from sqlite_master where name = 'extra'")


def test_a_wrong_token_is_reported_without_its_value(fake):
    with pytest.raises(D1Misconfigured) as error:
        client_for(fake, "very-secret-wrong-token").rows("select 1")
    assert "CLOUDFLARE_API_TOKEN" in str(error.value) and "very-secret" not in str(error.value) and ACCOUNT not in str(error.value)


def test_settings_are_checked_without_showing_values(tmp_path):
    from app.config import Settings, _choose_database

    def check(**values):
        settings = Settings(_env_file=None, data_dir=tmp_path, **({"database_backend": "d1", "database_url": "", "cloudflare_account_id": "", "d1_database_id": "",
                                                                "cloudflare_api_token": ""} | values))
        _choose_database(settings)
        return settings

    with pytest.raises(SystemExit) as error:
        check(cloudflare_account_id="wrong-account", cloudflare_api_token="short secret")
    message = str(error.value)
    assert "D1_DATABASE_ID is missing" in message and "CLOUDFLARE_API_TOKEN is not" in message
    assert "wrong-account" not in message and "short secret" not in message
    good = check(cloudflare_account_id=ACCOUNT, d1_database_id=DATABASE, cloudflare_api_token=TOKEN, database_url="postgresql+pg8000://x")
    assert good.database_url.startswith("sqlite") and good.server_database_url == "postgresql+pg8000://x"
    assert TOKEN not in repr(good) and DATABASE not in good.database_url
    with pytest.raises(SystemExit):
        check(database_backend="postgres", database_url="sqlite://")


# --- Audit details ---

def test_audit_entries_name_the_record_and_the_change(admin, new_incident, police, db):
    from app.models import AuditLog

    incident = new_incident(police, severity="low")
    response = police.patch(f"/api/incidents/{incident['id']}", json={"severity": "high"})
    assert response.status_code == 200, response.text
    entry = db.scalars(select(AuditLog).where(AuditLog.action == "incident.update").order_by(AuditLog.id.desc()).limit(1)).one()
    assert (entry.module, entry.entity_type, entry.entity_id) == ("incidents", "incidents", str(uuid.UUID(incident["id"])))
    assert entry.request_id == response.headers["X-Request-ID"] and len(entry.request_id) == 32
    [change] = [c for c in entry.changes if c["type"] == "incidents"]
    assert change["fields"]["severity"] == ["low", "high"]
    shown = admin.get("/api/audit?action=incident.update").json()["items"][0]
    assert shown["changes"] == entry.changes and shown["module"] == "incidents"
    assert "Request ID" in admin.get("/api/audit/export.csv").text
    assert admin.get("/api/audit/check").json()["intact"]


def test_audit_entries_never_contain_secrets(app, admin, db):
    from app.models import AuditLog

    orgs = {o["kind"]: o["id"] for o in admin.get("/api/organizations").json() if not o["generated"]}
    person = admin.post("/api/users", json={"email": f"{uuid.uuid4().hex[:8]}@bank.test", "full_name": "New", "role": "org_officer", "org_id": orgs["bank"],
                                            "password": "temporary password"}).json()
    assert admin.patch(f"/api/users/{person['id']}", json={"password": "another password", "title": "Chief"}).status_code == 200
    entry = db.scalars(select(AuditLog).where(AuditLog.action == "user.update").order_by(AuditLog.id.desc()).limit(1)).one()
    [change] = entry.changes
    assert change["fields"]["password_hash"] == ["(hidden)", "(hidden)"] and change["fields"]["title"] == ["", "Chief"]
    stored = db.get(User, uuid.UUID(person["id"])).password_hash
    assert stored not in json.dumps(entry.changes) and "another password" not in json.dumps(entry.changes)


def test_old_audit_entries_stay_valid():
    from app.audit import compute_hash
    from app.models import AuditLog

    values = {"id": 1, "user_label": "A", "action": "auth.login", "outcome": "success", "target": "", "detail": "", "ip": "", "created_at": now(), "previous_hash": "0" * 64}
    old, new = AuditLog(**values), AuditLog(**values, module="authentication")
    content = [1, "None", "A", "None", "auth.login", "success", "", "", "", values["created_at"].isoformat(timespec="microseconds"), "0" * 64]
    import hashlib

    assert compute_hash(old) == hashlib.sha256(json.dumps(content).encode()).hexdigest() != compute_hash(new)


def test_health_and_settings_name_the_database(app, admin):
    from app.config import settings

    names = {"d1": "Cloudflare D1", "postgres": "PostgreSQL", "sqlite": "SQLite (local development)"}
    assert admin.get("/api/health").json()["database"] == settings.database_backend
    assert admin.get("/api/settings").json()["database"] == names[settings.database_backend]
    assert admin.get("/api/data-lab").json()["environment"]["database"] == names[settings.database_backend]


def test_logs_are_json_without_query_strings(app, admin):
    import logging

    from app.logs import JsonLines

    lines = []

    class Keep(logging.Handler):
        def emit(self, record):
            lines.append(self.format(record))

    handler = Keep()
    handler.setFormatter(JsonLines())
    logging.getLogger("app.requests").addHandler(handler)
    try:
        response = admin.get("/api/audit?q=confidential")
    finally:
        logging.getLogger("app.requests").removeHandler(handler)
    [line] = [json.loads(entry) for entry in lines]
    assert (line["level"], line["message"], line["status"]) == ("INFO", "GET /api/audit 200", 200)
    assert line["request_id"] == response.headers["X-Request-ID"] and "confidential" not in lines[0]


def test_an_offline_save_is_reported_and_keeps_the_copy(app, police, new_incident, monkeypatch):
    """The whole way through the API. Only with TEST_D1=1."""
    from conftest import D1

    from app.db import replica

    if not replica:
        pytest.skip("needs TEST_D1=1")
    monkeypatch.setattr(replica_module.time, "sleep", lambda _: None)
    incident = new_incident(police)
    D1.problems = ["down"] * 30
    try:
        response = police.patch(f"/api/incidents/{incident['id']}", json={"severity": "critical"})
        assert response.status_code == 503 and "unavailable" in response.json()["detail"]
        assert police.get(f"/api/incidents/{incident['id']}").json()["severity"] == "medium"  # reading works
        health = police.get("/api/health")
        assert health.status_code == 200 and health.json()["status"] == "degraded" and not health.json()["database_online"]
    finally:
        D1.problems = []
    assert replica.check()
    assert police.patch(f"/api/incidents/{incident['id']}", json={"severity": "critical"}).status_code == 200
    assert police.get("/api/health").json()["database_online"]


# --- Moving complete databases ---

@pytest.fixture
def filled(app, tmp_path):
    """A file with everything the demo scenario creates, made from the database of this test run."""
    from app.d1 import transfer
    from app.db import engine

    path = tmp_path / "source.db"
    transfer.new_file(path).close()
    target = transfer._file_engine(path)
    transfer.copy_tables(engine, target)
    counts = transfer.compare(engine, target)
    target.dispose()
    assert counts["users"] > 5 and counts["incidents"] > 10 and counts["custody_events"] > 5
    return path


def test_upload_backup_and_restore(fake, filled, tmp_path):
    from app.d1 import transfer

    client = client_for(fake)
    transfer.upload(client, filled)
    transfer.save_to_file(client, tmp_path / "backup.db")
    counts = transfer.compare_files(filled, tmp_path / "backup.db")
    assert schema.migrate(client) == []

    with pytest.raises(schema.NotReady, match="--replace"):
        transfer.upload(client, filled)
    before = replica_module.latest(client)
    fake.query("insert into roles (key, label, description, permissions) values ('later', '', '', '[]')")
    transfer.upload(client, tmp_path / "backup.db", replace=True)
    transfer.save_to_file(client, tmp_path / "again.db")
    assert transfer.compare_files(filled, tmp_path / "again.db") == counts
    assert replica_module.latest(client) > before  # numbers are never used twice


def test_an_interrupted_upload_cannot_be_used(fake, filled):
    from app.d1 import transfer

    client, real, sent = client_for(fake), transfer.deliver, []

    def stop(*args, **options):
        sent.append(1)
        if len(sent) == 3:
            raise D1Error("stopped")
        return real(*args, **options)

    transfer.deliver = stop
    try:
        with pytest.raises(D1Error):
            transfer.upload(client, filled)
    finally:
        transfer.deliver = real
    with pytest.raises(schema.NotReady, match="not finished"):
        schema.migrate(client)
    transfer.upload(client, filled, replace=True)
    assert schema.migrate(client) == []


def test_the_comparison_finds_a_single_change(fake, filled, tmp_path):
    from app.d1 import transfer

    client = client_for(fake)
    transfer.upload(client, filled)
    fake.query("update incidents set lat = lat + 0.0000001 where number = 1")
    transfer.save_to_file(client, tmp_path / "backup.db")
    with pytest.raises(transfer.Different, match="incidents"):
        transfer.compare_files(filled, tmp_path / "backup.db")


def test_back_to_postgres(app, filled):
    from conftest import POSTGRES

    from app.d1 import transfer

    if not POSTGRES:
        pytest.skip("needs TEST_POSTGRES_URL")
    import os
    import subprocess
    import sys

    name = f"sentinel_back_{uuid.uuid4().hex[:8]}"
    url = transfer.create_server_database(POSTGRES, name)
    admin = create_engine(POSTGRES, isolation_level="AUTOCOMMIT")
    try:
        with pytest.raises(schema.NotReady):
            transfer.create_server_database(POSTGRES, name)
        subprocess.run([sys.executable, "-c", "from app.db import upgrade_database; upgrade_database()"], check=True, env=os.environ | {"DATABASE_BACKEND": "postgres", "DATABASE_URL": url})
        counts = transfer.to_server(filled, url)
        target = create_engine(url)
        with Session(target) as session:  # new numbers follow the old ones
            person = session.scalar(select(User.id).limit(1))
            session.add(Notification(user_id=person, title="next"))
            session.commit()
            assert session.scalar(text("select count(*) from notifications")) == counts["notifications"] + 1
        target.dispose()
        with pytest.raises(schema.NotReady, match="not empty"):
            transfer.to_server(filled, url)
        back = filled.with_name("back.db")
        transfer.new_file(back).close()
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'drop database if exists "{name}" with (force)'))
        admin.dispose()


def test_uploads_when_the_connection_breaks(app, police, case, upload, admin, monkeypatch):
    """No file without a record, and never a record without its file. Only with TEST_D1=1."""
    from conftest import D1

    from app.config import VAULT
    from app.db import replica

    if not replica:
        pytest.skip("needs TEST_D1=1")
    monkeypatch.setattr(replica_module.time, "sleep", lambda _: None)

    def files():
        return {p for p in VAULT.rglob("*") if p.is_file()}

    before = files()
    try:
        D1.problems = ["limit"] * 30  # D1 answers, and refuses
        assert upload(police, case["id"], b"never saved\n").status_code == 503
        assert files() == before  # certainly not saved, so the file is gone too
        D1.problems = []
        replica.check()

        real = replica_module.deliver

        def break_off(client, version, receipt, statements, **options):  # stored, but nobody can find out
            real(client, version, receipt, statements, **options)
            raise replica_module.D1Unavailable("broke off", sent=True)

        monkeypatch.setattr(replica_module, "deliver", break_off)
        assert upload(police, case["id"], b"saved after all\n").status_code == 503
        monkeypatch.setattr(replica_module, "deliver", real)
    finally:
        D1.problems = []
    assert len(files()) > len(before)
    replica.check()
    found = [e for e in police.get(f"/api/investigations/{case['id']}").json()["evidence"]]
    assert len(found) == 1
    assert police.post(f"/api/evidence/{found[0]['id']}/verify").json()["result"] == "pass"
