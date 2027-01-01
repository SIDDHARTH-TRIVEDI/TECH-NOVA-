"""Live mode: no demo data, first setup on the website, and the real vulnerability feed."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx
import pytest

LIVE = """
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from app import models
from app.config import settings
from app.db import write_session
from app.main import app
from app.seed import accounts

FIRST = {"full_name": "First Person", "email": "first@example.org", "password": "a long enough password", "org_name": "Real Organization", "state": "Gujarat", "city": "Surat"}
with TestClient(app) as client:
    site = client.get("/api/auth/site").json()
    assert not site["demo_mode"] and site["setup_needed"] and "Gujarat" in site["states"]
    assert client.get("/api/auth/demo-accounts").json()["accounts"] == []
    with write_session() as session:
        for model in (models.User, models.Organization, models.Incident, models.Evidence, models.Alert, models.Campaign):
            assert session.scalar(select(func.count()).select_from(model)) == 0, model

    # A database that was used for a demonstration before: the public demo accounts must stay closed.
    with write_session() as session:
        accounts(session)
        session.commit()
    demo = {"email": "admin@sentinel.demo", "password": settings.demo_password}
    assert client.post("/api/auth/login", json=demo).status_code == 401
    assert client.get("/api/auth/site").json()["setup_needed"]

    assert client.post("/api/auth/setup", json=FIRST | {"password": "short"}).status_code == 422
    assert client.post("/api/auth/setup", json=FIRST | {"state": "Atlantis"}).status_code == 422
    assert client.post("/api/auth/setup", json=FIRST | {"city": "x" * 61}).status_code == 422
    assert client.post("/api/auth/setup", json=FIRST | {"email": "admin@sentinel.demo"}).status_code == 409
    done = client.post("/api/auth/setup", json=FIRST)
    assert done.status_code == 201, done.text
    me = client.get("/api/auth/me").json()
    assert me["role"] == "admin" and me["org"] == "Real Organization"
    assert "demo.run" not in me["permissions"] and "demo.reset" not in me["permissions"] and "user.manage" in me["permissions"]
    assert client.post("/api/demo/reset", json={}).status_code == 403
    assert not any(p.startswith("datalab.") for p in me["permissions"])
    for path in ("", "/tests", "/imports", "/connectors"):
        assert client.get(f"/api/data-lab{path}").status_code == 403
    for path in ("/datasets", "/scenarios/phishing", "/evidence-samples", "/runs", "/reset"):
        assert client.post(f"/api/data-lab{path}", json={}).status_code == 403

    # Only once.
    other = TestClient(app)
    assert other.post("/api/auth/setup", json=FIRST | {"email": "second@example.org"}).status_code == 409
    site = other.get("/api/auth/site").json()
    assert not site["setup_needed"] and site["states"] == []
    assert other.post("/api/auth/login", json={"email": FIRST["email"], "password": FIRST["password"]}).status_code == 200
    assert any(entry["action"] == "auth.create_admin" for entry in client.get("/api/audit").json()["items"])
print("live mode works")
"""


def test_live_mode_starts_empty_and_is_set_up_once():
    # Demo mode is read at the start, so live mode needs a process of its own.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        env = os.environ | {"DEMO_MODE": "false", "DATA_DIR": folder, "DATABASE_BACKEND": "sqlite", "DATABASE_URL": f"sqlite:///{Path(folder, 'live.db').as_posix()}", "LEDGER_MODE": "dev"}
        run = subprocess.run([sys.executable, "-c", LIVE], env=env, cwd=Path(__file__).parents[1], capture_output=True, text=True, timeout=110)
    assert run.returncode == 0 and "live mode works" in run.stdout, run.stderr[-3000:]


def test_setup_is_closed_in_demo_mode(admin):
    site = admin.get("/api/auth/site").json()
    assert site == {"demo_mode": True, "setup_needed": False, "states": [], "google": None}
    body = {"full_name": "First Person", "email": "first@example.org", "password": "a long enough password", "org_name": "Org", "state": "Gujarat"}
    assert admin.post("/api/auth/setup", json=body).status_code == 409


def _entry(cve, **values):
    return {"cveID": cve, "vendorProject": "Example", "product": "Router", "vulnerabilityName": f"Example Router {cve}", "dateAdded": "2026-12-01",
            "shortDescription": "Allows 100% remote access.", "requiredAction": "Apply updates.", "dueDate": "2026-12-22",
            "knownRansomwareCampaignUse": "Unknown", "notes": "", "cwes": []} | values


def _answer(monkeypatch, status=200, **kwargs):
    from app.services import feed

    monkeypatch.setattr(feed.httpx, "get", lambda url, **_: httpx.Response(status, request=httpx.Request("GET", url), **kwargs))
    return feed.refresh()


@pytest.fixture
def catalogue(app, monkeypatch):
    items = [_entry("CVE-2026-1000", dateAdded="2026-12-20", knownRansomwareCampaignUse="Known",
                    notes="https://example.org/advisory ; javascript:alert(1); http://plain.example"), _entry("CVE-2026-1001", product="Mail_Server"),
             _entry("not a cve"), _entry("CVE-2026-1002", dateAdded="someday")]
    assert _answer(monkeypatch, json={"catalogVersion": "2026.12.20", "vulnerabilities": items})
    return items


def test_feed_is_stored_searched_and_updated(catalogue, analyst, monkeypatch):
    found = analyst.get("/api/vulnerabilities").json()
    assert [v["cve"] for v in found["items"]] == ["CVE-2026-1000", "CVE-2026-1001"]  # unreadable entries are left out
    assert found["total"] == 2 and found["version"] == "2026.12.20" and found["updated_at"] and found["error"] is None
    assert found["source"]["name"].startswith("CISA")
    assert found["items"][0]["links"] == ["https://example.org/advisory"]  # only https links can become links on the page
    assert [v["cve"] for v in analyst.get("/api/vulnerabilities?ransomware=true").json()["items"]] == ["CVE-2026-1000"]
    assert analyst.get("/api/vulnerabilities?q=example mail_").json()["found"] == 1  # "_" is not a wildcard
    assert analyst.get("/api/vulnerabilities?q=nothing").json()["items"] == []

    changed = [_entry("CVE-2026-1001", knownRansomwareCampaignUse="Known")]
    assert _answer(monkeypatch, json={"catalogVersion": "2026.12.21", "vulnerabilities": changed})
    after = analyst.get("/api/vulnerabilities?ransomware=true").json()
    assert after["found"] == 2 and after["total"] == 2


@pytest.mark.parametrize("answer", [{"status": 503}, {"text": "<html>"}, {"json": {"vulnerabilities": []}}, {"json": []}])
def test_bad_download_keeps_the_last_good_list(catalogue, analyst, monkeypatch, answer):
    assert not _answer(monkeypatch, **answer)
    kept = analyst.get("/api/vulnerabilities").json()
    assert kept["total"] == 2 and "failed" in kept["error"] and json.dumps(kept).count("CVE-2026-1000") >= 1


def test_latest_is_public_and_the_full_list_is_not(catalogue, app):
    from fastapi.testclient import TestClient

    visitor = TestClient(app)
    assert visitor.get("/api/vulnerabilities/latest").json()["items"][0]["cve"] == "CVE-2026-1000"
    assert visitor.get("/api/vulnerabilities").status_code == 401
