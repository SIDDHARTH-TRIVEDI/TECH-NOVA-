import secrets
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlsplit

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fake_google import CLIENT, SECRET, FakeGoogle
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.models import AuditLog, User
from app.security import login_ip_limit
from app.services import google

PASSWORD = "a-first-password-1"


@pytest.fixture(scope="module")
def server():
    return FakeGoogle()


@pytest.fixture
def fake(server, monkeypatch):
    login_ip_limit.clear("testclient")
    server.person, server.change, server.signer = {}, {}, server.key
    monkeypatch.setattr(google, "DISCOVERY", server.url + "/discovery")
    monkeypatch.setattr(google, "_configuration", (0, {}))
    monkeypatch.setattr(settings, "google_client_id", CLIENT)
    monkeypatch.setattr(settings, "google_client_secret", SECRET)
    return server


@pytest.fixture
def add_person(admin):
    def create(domain="gmail.com", **values):
        org = next(o for o in admin.get("/api/organizations").json() if o["kind"] == "police" and not o.get("generated"))
        body = {"email": f"test-{secrets.token_hex(5)}@{domain}", "full_name": "Google Tester", "role": "police", "org_id": org["id"]} | values
        response = admin.post("/api/users", json=body)
        assert response.status_code == 201, response.text
        return SimpleNamespace(**response.json())

    return create


def query(address: str) -> dict:
    return dict(parse_qsl(urlsplit(address).query))


def start(app):
    browser = TestClient(app, follow_redirects=False)
    response = browser.get("/api/auth/google")
    assert response.status_code == 303 and "samesite=lax" in response.headers["set-cookie"].lower() and "httponly" in response.headers["set-cookie"].lower()
    return browser, query(response.headers["location"])


def sign_in_with_google(app, fake):
    """Returns the browser, and where it ended."""
    browser, request = start(app)
    response = browser.get("/api/auth/google/callback", params=query(fake.approve(request)))
    assert response.status_code == 303
    return browser, response.headers["location"].removeprefix("http://localhost:8080")


def test_off_without_a_client_id(app, admin):
    browser = TestClient(app)
    assert browser.get("/api/auth/site").json()["google"] is None
    assert browser.get("/api/auth/google").status_code == browser.get("/api/auth/google/callback").status_code == 404
    org = admin.get("/api/organizations").json()[0]
    body = {"email": "nobody-yet@gmail.com", "full_name": "Nobody", "role": "org_officer", "org_id": org["id"]}
    assert admin.post("/api/users", json=body).status_code == 422  # without Google, a first password is needed


def test_person_signs_in_with_their_own_account(app, fake, add_person, db):
    assert TestClient(app).get("/api/auth/site").json()["google"] == "http://localhost:8080/api/auth/google"
    person = add_person()
    assert not person.google and not person.must_change_password
    fake.person = {"sub": person.id, "email": person.email.upper()}
    browser, end = sign_in_with_google(app, fake)
    me = browser.get("/api/auth/me").json()
    assert end == "/app" and me["email"] == person.email and me["role"] == "police"
    assert browser.get("/api/overview").status_code == 200
    assert "sentinel_google" not in browser.cookies

    # Later, Google's permanent number counts and not the address, which can change.
    fake.person["email"] = "renamed@gmail.com"
    browser, end = sign_in_with_google(app, fake)
    assert end == "/app" and browser.get("/api/auth/me").json()["id"] == person.id
    details = [e.detail for e in db.scalars(select(AuditLog).where(AuditLog.action == "auth.login", AuditLog.user_label == "Google Tester (police)").order_by(AuditLog.id))]
    assert details[-2:] == ["Google, first time", "Google"]


def test_strangers_get_no_account(app, fake, db):
    email = f"stranger-{secrets.token_hex(4)}@gmail.com"
    fake.person = {"sub": "stranger", "email": email}
    browser, end = sign_in_with_google(app, fake)
    assert end == "/login?google=unknown" and browser.get("/api/auth/me").status_code == 401
    assert db.scalar(select(User).where(User.email == email)) is None
    entry = db.scalar(select(AuditLog).where(AuditLog.user_label == email))
    assert entry.outcome == "denied" and entry.action == "auth.login"


def test_address_must_be_managed_by_google(app, fake, add_person):
    person = add_person()
    fake.person = {"sub": "a", "email": person.email, "email_verified": False}
    assert sign_in_with_google(app, fake)[1] == "/login?google=unknown"
    company = add_person("company.test")
    fake.person = {"sub": "b", "email": company.email}
    assert sign_in_with_google(app, fake)[1] == "/login?google=unknown"
    fake.person["hd"] = "company.test"
    assert sign_in_with_google(app, fake)[1] == "/app"


def test_second_google_account_cannot_take_over(app, fake, add_person):
    person = add_person()
    fake.person = {"sub": "first-" + person.id, "email": person.email}
    assert sign_in_with_google(app, fake)[1] == "/app"
    fake.person["sub"] = "second-" + person.id
    assert sign_in_with_google(app, fake)[1] == "/login?google=unknown"


def test_first_password_stops_working(app, fake, add_person):
    person = add_person(password=PASSWORD)
    fake.person = {"sub": person.id, "email": person.email}
    browser, end = sign_in_with_google(app, fake)
    assert end == "/app" and browser.get("/api/overview").status_code == 200  # no password change needed
    assert TestClient(app).post("/api/auth/login", json={"email": person.email, "password": PASSWORD}).status_code == 401


def test_deactivated_person_stays_out(app, admin, fake, add_person):
    person = add_person()
    fake.person = {"sub": person.id, "email": person.email}
    browser, _ = sign_in_with_google(app, fake)
    assert next(u for u in admin.get("/api/users").json() if u["id"] == person.id)["google"]
    assert admin.patch(f"/api/users/{person.id}", json={"active": False}).status_code == 200
    assert browser.get("/api/auth/me").status_code == 401
    assert sign_in_with_google(app, fake)[1] == "/login?google=unknown"


def test_answer_must_belong_to_this_browser(app, fake, add_person):
    person = add_person()
    fake.person = {"sub": person.id, "email": person.email}
    browser, request = start(app)
    answer = query(fake.approve(request))
    for other in (TestClient(app, follow_redirects=False), start(app)[0]):  # without a sign-in, and with a different one
        response = other.get("/api/auth/google/callback", params=answer)
        assert response.headers["location"].endswith("/login?google=failed") and "sentinel_session" not in other.cookies
    cookie = browser.cookies["sentinel_google"]
    assert browser.get("/api/auth/google/callback", params=answer).headers["location"].endswith("/app")
    replay = TestClient(app, follow_redirects=False, cookies={"sentinel_google": cookie})
    assert replay.get("/api/auth/google/callback", params=answer).headers["location"].endswith("/login?google=failed")
    assert browser.get("/api/auth/google/callback", params={"error": "access_denied"}).headers["location"].endswith("/login?google=cancelled")


@pytest.mark.parametrize("change", [{"aud": "another-client"}, {"iss": "https://evil.test"}, {"exp": 1_700_000_000}, {"nonce": "another"}, {"nonce": None}])
def test_wrong_token_is_refused(app, fake, add_person, change):
    person = add_person()
    fake.person, fake.change = {"sub": person.id, "email": person.email}, change
    browser, end = sign_in_with_google(app, fake)
    assert end == "/login?google=failed" and browser.get("/api/auth/me").status_code == 401


def test_token_signed_by_somebody_else_is_refused(app, fake, add_person):
    person = add_person()
    fake.person, fake.signer = {"sub": person.id, "email": person.email}, rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert sign_in_with_google(app, fake)[1] == "/login?google=failed"


def test_wrong_secret_and_no_connection(app, fake, monkeypatch, caplog):
    fake.person = {"sub": "x", "email": "x@gmail.com"}
    monkeypatch.setattr(settings, "google_client_secret", "wrong-secret-value")
    assert sign_in_with_google(app, fake)[1] == "/login?google=failed"
    assert "invalid_client" in caplog.text and "wrong-secret-value" not in caplog.text
    monkeypatch.setattr(google, "DISCOVERY", "http://127.0.0.1:9/")
    monkeypatch.setattr(google, "_configuration", (0, {}))
    response = TestClient(app, follow_redirects=False).get("/api/auth/google")
    assert response.headers["location"].endswith("/login?google=unavailable")
