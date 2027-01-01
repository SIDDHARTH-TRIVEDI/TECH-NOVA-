"""Every test worker gets its own data folder and database, so real data is never touched.

By default SQLite and the development ledger are used. To test the full stack:
  TEST_POSTGRES_URL=postgresql+pg8000://user:password@127.0.0.1:5442/postgres
  TEST_BESU_URL=http://127.0.0.1:8555
To test with the database code for Cloudflare D1, against a local stand-in with D1's limits:
  TEST_D1=1
"""

import os
import secrets
import sys
import tempfile
from pathlib import Path

WORKER = os.environ.get("PYTEST_XDIST_WORKER", "main")
FOLDER = tempfile.TemporaryDirectory(prefix=f"sentinel-test-{WORKER}-", ignore_cleanup_errors=True)
POSTGRES, BESU = os.environ.get("TEST_POSTGRES_URL"), os.environ.get("TEST_BESU_URL")
os.environ |= {
    "DATA_DIR": FOLDER.name, "DATABASE_URL": f"sqlite:///{Path(FOLDER.name, 'test.db').as_posix()}", "DATABASE_BACKEND": "sqlite", "DEMO_MODE": "true", "THREAT_FEED": "false",
    "LEDGER_MODE": "besu" if BESU else "dev", "AI_PROVIDER": "local", "GEMINI_API_KEY": "", "WRITES_PER_MINUTE": "100000",
    "JWT_SECRET": secrets.token_hex(32), "MASTER_KEY": secrets.token_hex(32),
    "BESU_SIGNER_KEY": secrets.token_hex(32),  # a new signer gets a new contract
}
if BESU:
    os.environ["BESU_URL"] = BESU
if POSTGRES:
    os.environ["DATABASE_BACKEND"] = "postgres"
    os.environ["DATABASE_URL"] = POSTGRES.rsplit("/", 1)[0] + f"/sentinel_test_{WORKER}"

D1 = None
if os.environ.get("TEST_D1"):
    from fake_d1 import ACCOUNT, DATABASE, TOKEN, FakeD1

    D1 = FakeD1()
    os.environ |= {"DATABASE_BACKEND": "d1", "CLOUDFLARE_ACCOUNT_ID": ACCOUNT, "D1_DATABASE_ID": DATABASE, "CLOUDFLARE_API_TOKEN": TOKEN, "CLOUDFLARE_API_URL": D1.url}

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _both_databases_are_the_same():
    """In D1 mode: whatever a test did, every table in D1 has to hold exactly what the local copy holds."""
    yield
    if D1 and "app.db" in sys.modules:
        import sqlite3

        from app.db import replica
        from app.models import Base

        if not D1.query("select 1 from sqlite_master where name = 'audit_logs'"):
            return  # the application has not started yet
        copy = sqlite3.connect(replica.path, timeout=30, isolation_level=None)
        copy.execute("BEGIN IMMEDIATE")  # no save is halfway
        different = [t for t in Base.metadata.tables if (q := f'select * from "{t}" order by rowid') and D1.query(q) != copy.execute(q).fetchall()]
        copy.close()
        assert not different and not replica.stale.is_set()


def _postgres(statement: str) -> None:
    from sqlalchemy import create_engine, text

    engine = create_engine(POSTGRES, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(text(statement))
    engine.dispose()


@pytest.fixture(scope="session")
def app():
    if POSTGRES:
        _postgres(f"drop database if exists sentinel_test_{WORKER} with (force)")
        _postgres(f"create database sentinel_test_{WORKER}")
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.db import engine
    from app.main import app

    settings.google_client_id = settings.google_client_secret = ""  # whatever .env says
    settings.site_url = "http://localhost:8080"
    with TestClient(app):
        yield app
    engine.dispose()
    if POSTGRES:
        _postgres(f"drop database if exists sentinel_test_{WORKER} with (force)")


@pytest.fixture(scope="session")
def sign_in(app):
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.security import login_ip_limit

    def create(name: str):
        login_ip_limit.clear("testclient")  # every test signs in from the same address
        client = TestClient(app)
        response = client.post("/api/auth/login", json={"email": f"{name}@sentinel.demo", "password": settings.demo_password})
        assert response.status_code == 200, response.text
        client.me = response.json()
        return client

    return create


def _role(name):
    @pytest.fixture(scope="module", name=name)
    def fixture(sign_in):
        return sign_in(name)

    return fixture


admin, police, forensic, officer, legal, analyst = map(_role, ("admin", "police", "forensic", "officer", "legal", "analyst"))
hospital, retail, police2 = map(_role, ("hospital", "retail", "police2"))


@pytest.fixture
def db(app):
    from app.db import write_session

    with write_session() as session:
        yield session


@pytest.fixture
def new_incident():
    from datetime import UTC, datetime

    def create(client, **values):
        body = {"title": "Test incident", "description": "Synthetic record for a test", "category": "phishing", "severity": "medium",
                "state": "Gujarat", "city": "Surat", "occurred_at": datetime.now(UTC).isoformat()} | values
        response = client.post("/api/incidents", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    return create


@pytest.fixture
def case(police, forensic, legal):
    """An investigation with an investigator, a forensic expert and a legal reviewer."""
    response = police.post("/api/investigations", json={"title": "Test case", "member_ids": [forensic.me["id"], legal.me["id"]]})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def upload():
    from datetime import UTC, datetime

    def send(client, case_id, content=b"line one\nline two\n", name="server.log", **data):
        fields = {"investigation_id": case_id, "collected_at": datetime.now(UTC).isoformat()} | data
        return client.post("/api/evidence", files={"file": (name, content)}, data=fields)

    return send
