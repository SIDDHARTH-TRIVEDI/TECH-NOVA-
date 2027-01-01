"""Sign-in, roles and organization isolation."""

import uuid

import pytest
from fastapi.testclient import TestClient

PUBLIC = {"/api/auth/login", "/api/auth/token", "/api/auth/logout", "/api/auth/demo-accounts", "/api/auth/site", "/api/auth/setup",
          "/api/auth/google", "/api/auth/google/callback", "/api/vulnerabilities/latest", "/api/health"}


def test_every_route_needs_a_session(app):
    client, checked = TestClient(app), 0
    for path, methods in app.openapi()["paths"].items():
        if path in PUBLIC:
            continue
        for method in methods:
            url = path
            for name in ("incident_id", "task_id", "analysis_id", "intel_id", "alert_id", "evidence_id", "transfer_id", "copy_id",
                         "investigation_id", "user_id", "report_id", "room_id", "org_id", "run_id"):
                url = url.replace("{" + name + "}", str(uuid.uuid4()))
            response = client.request(method.upper(), url.replace("{key}", "twin"))
            assert response.status_code == 401, f"{method} {path} gave {response.status_code}"
            checked += 1
    assert checked > 70


def test_session_cookie_is_protected(app):
    from app.config import settings

    response = TestClient(app).post("/api/auth/login", json={"email": "police@sentinel.demo", "password": settings.demo_password})
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert "password" not in response.text.replace("must_change_password", "") and "signing_key" not in response.text


def test_wrong_password_and_unknown_user_look_the_same(app):
    client = TestClient(app)
    known = client.post("/api/auth/login", json={"email": "legal@sentinel.demo", "password": "wrong"})
    unknown = client.post("/api/auth/login", json={"email": f"{uuid.uuid4().hex}@x.test", "password": "wrong"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json()) == (401, {"detail": "Wrong email or password"})


def test_guessing_is_blocked(app):
    client, email = TestClient(app), f"{uuid.uuid4().hex}@x.test"
    codes = [client.post("/api/auth/login", json={"email": email, "password": "guess"}).status_code for _ in range(10)]
    assert codes[:8] == [401] * 8 and codes[8:] == [429] * 2


def test_signing_out_ends_the_token_everywhere(app, sign_in):
    client = sign_in("power")
    stolen = client.cookies["sentinel_session"]
    assert client.post("/api/auth/logout").status_code == 204
    thief = TestClient(app, cookies={"sentinel_session": stolen})
    assert thief.get("/api/auth/me").status_code == 401


def test_forged_tokens_are_refused(app, police):
    import jwt

    claims = {"sub": police.me["id"], "ver": 1, "exp": 4102444800}
    for token in (jwt.encode(claims, "x" * 32, "HS256"), jwt.encode(claims, "", "none"), "garbage"):
        assert TestClient(app, headers={"Authorization": f"Bearer {token}"}).get("/api/auth/me").status_code == 401


@pytest.mark.parametrize("method, path, allowed", [
    ("GET", "/api/users", {"admin"}),
    ("GET", "/api/audit", {"admin"}),
    ("GET", "/api/audit/export.csv", {"admin"}),
    ("PATCH", "/api/settings", {"admin"}),
    ("POST", "/api/organizations", {"admin"}),
    ("POST", "/api/demo/reset", {"admin"}),
    ("POST", "/api/investigations", {"police"}),
    ("POST", "/api/rooms", {"admin", "police"}),
    ("POST", "/api/evidence", {"police", "forensic"}),
    ("POST", "/api/incidents", {"admin", "police", "officer"}),
    ("POST", "/api/copilot/analyses", {"admin", "police", "forensic", "officer", "analyst"}),
    ("POST", "/api/intel", {"admin", "police", "officer", "analyst"}),
    ("POST", "/api/alerts/scan", {"admin", "police", "analyst"}),
    ("GET", "/api/investigations", {"admin", "police", "forensic", "legal"}),
])
def test_roles(sign_in, method, path, allowed):
    for role in ("admin", "police", "forensic", "officer", "legal", "analyst"):
        # An empty body is invalid, so an allowed role gets 422 and nothing is created.
        code = sign_in(role).request(method, path, **({"json": {}} if method != "GET" and path not in ("/api/alerts/scan",) else {})).status_code
        assert (code != 403) == (role in allowed), f"{role} {method} {path}: {code}"


def test_organizations_only_see_their_own_incidents(officer, hospital, admin, new_incident):
    private = new_incident(hospital, title="Private hospital incident", visibility="organization")
    assert hospital.get(f"/api/incidents/{private['id']}").status_code == 200
    assert admin.get(f"/api/incidents/{private['id']}").status_code == 200
    assert officer.get(f"/api/incidents/{private['id']}").status_code == 404
    assert officer.patch(f"/api/incidents/{private['id']}", json={"status": "closed"}).status_code == 404
    for path in ("/api/incidents", "/api/incidents/export.csv", "/api/search?q=Private hospital", "/api/activity?limit=50", "/api/graph?linked_only=false", "/api/radar"):
        assert "Private hospital incident" not in officer.get(path).text, path


def test_police_do_not_see_organization_only_incidents(police, hospital, new_incident):
    private = new_incident(hospital, title="Not shared with police", visibility="organization")
    assert police.get(f"/api/incidents/{private['id']}").status_code == 404


def test_radar_hides_details_of_restricted_incidents(officer, hospital, new_incident):
    new_incident(hospital, title="Secret title", city="Vadodara", visibility="organization")
    items = [i for i in officer.get("/api/radar").json()["incidents"] if i["redacted"]]
    assert items
    for item in items:
        assert item["id"] is None and item["title"] == "Restricted incident" and item["city"] == ""
        assert item["org"]["name"].startswith("Restricted") and len(item["occurred_at"]) == 10


def test_shared_incidents_can_be_read_but_not_changed(officer, hospital, new_incident):
    shared = new_incident(hospital, visibility="shared")
    assert officer.get(f"/api/incidents/{shared['id']}").json()["can_edit"] is False
    assert officer.patch(f"/api/incidents/{shared['id']}", json={"severity": "low"}).status_code == 403


def test_investigations_and_evidence_need_an_assignment(case, upload, police, police2, admin, officer, analyst, sign_in):
    item = upload(police, case["id"]).json()
    outsider = sign_in("forensic2")
    for client in (outsider, police2, officer, analyst):
        assert client.get(f"/api/evidence/{item['id']}").status_code == 404
        assert client.post(f"/api/evidence/{item['id']}/open").status_code == 404
        assert client.get(f"/api/investigations/{case['id']}").status_code == 404
    # The administrator oversees records but cannot open the file.
    assert admin.get(f"/api/evidence/{item['id']}").status_code == 200
    assert admin.post(f"/api/evidence/{item['id']}/open").status_code == 403


def test_legal_reviewers_only_read(case, upload, police, legal, forensic):
    item = upload(police, case["id"]).json()
    assert legal.post(f"/api/evidence/{item['id']}/open").status_code == 200
    assert legal.post(f"/api/evidence/{item['id']}/verify").status_code == 200
    assert upload(legal, case["id"]).status_code == 403
    assert legal.post(f"/api/investigations/{case['id']}/notes", json={"text": "hello"}).status_code == 403
    assert legal.patch(f"/api/investigations/{case['id']}", json={"status": "closed"}).status_code == 403
    assert forensic.patch(f"/api/investigations/{case['id']}", json={"status": "closed"}).status_code == 403


def test_user_management(app, admin):
    orgs = {o["kind"]: o["id"] for o in admin.get("/api/organizations").json() if not o["generated"]}
    email = f"{uuid.uuid4().hex[:8]}@bank.test"
    body = {"email": email, "full_name": "New Person", "role": "org_officer", "org_id": orgs["bank"], "password": "temporary password"}
    assert admin.post("/api/users", json=body | {"password": "short"}).status_code == 422
    assert admin.post("/api/users", json=body | {"role": "admin"}).status_code == 422  # a bank cannot hold the national role
    person = admin.post("/api/users", json=body).json()
    assert admin.post("/api/users", json=body).status_code == 409

    client = TestClient(app)
    assert client.post("/api/auth/login", json={"email": email, "password": "temporary password"}).json()["must_change_password"]
    assert client.get("/api/overview").status_code == 403
    assert client.post("/api/auth/password", json={"current_password": "temporary password", "new_password": "my own password"}).status_code == 200
    assert client.get("/api/overview").status_code == 200
    assert admin.patch(f"/api/users/{person['id']}", json={"active": False}).status_code == 200
    assert client.get("/api/overview").status_code == 401
    assert admin.patch(f"/api/users/{admin.me['id']}", json={"active": False}).status_code == 400


TRIGGER = "CREATE TRIGGER audit_logs_no_update BEFORE UPDATE ON audit_logs BEGIN SELECT RAISE(ABORT, 'Entries of the audit log cannot be changed'); END"
PROTECTION = {  # how to remove and restore it
    "sqlite": ("DROP TRIGGER audit_logs_no_update", TRIGGER),
    "postgresql": ("ALTER TABLE audit_logs DISABLE TRIGGER audit_logs_protect", "ALTER TABLE audit_logs ENABLE TRIGGER audit_logs_protect"),
}


def tamper(db, entry_id, detail):
    """What somebody with full control of the database could do: remove the protection and change an entry."""
    from sqlalchemy import text

    from app.db import engine, replica

    remove, restore = PROTECTION[engine.dialect.name]
    change = "UPDATE audit_logs SET detail = {} WHERE id = {}"
    if replica:
        from conftest import D1

        for sql, values in ((remove, ()), (change.format("?", "?"), (detail, entry_id)), (restore, ())):
            D1.query(sql, *values)
        replica.reload()
        return
    db.execute(text(remove))
    db.execute(text(change.format(":detail", ":id")), {"detail": detail, "id": entry_id})
    db.execute(text(restore))
    db.commit()


def test_audit_log_records_and_detects_changes(admin, db):
    from sqlalchemy import delete, select, update
    from sqlalchemy.exc import DBAPIError

    from app.models import AuditLog

    assert admin.get("/api/audit?action=auth.login").json()["total"] > 0
    assert admin.get("/api/audit/check").json()["intact"]
    entry = db.scalar(select(AuditLog).order_by(AuditLog.id).limit(1))
    entry_id, original = entry.id, entry.detail
    for statement in (update(AuditLog).values(detail="nothing happened"), delete(AuditLog)):
        with pytest.raises(DBAPIError):  # the database itself refuses
            db.execute(statement.where(AuditLog.id == entry_id))
        db.rollback()

    tamper(db, entry_id, "nothing happened")
    result = admin.get("/api/audit/check").json()
    tamper(db, entry_id, original)
    assert not result["intact"] and "changed" in result["problem"]
    assert admin.get("/api/audit/check").json()["intact"]


def test_errors_do_not_echo_input_or_internals(police):
    response = police.post("/api/incidents", json={"title": "<script>alert(1)</script>", "state": "Atlantis"})
    assert response.status_code == 422 and "alert(1)" not in response.text and "Traceback" not in response.text


def test_write_limit(monkeypatch):
    from app.security import RateLimit

    limit = RateLimit(2, 60)
    assert [limit.allow("a"), limit.allow("a"), limit.allow("a"), limit.allow("b")] == [True, True, False, True]
