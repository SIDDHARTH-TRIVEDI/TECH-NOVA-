"""Analysis engine, AI providers, correlation, graph, sharing and early warning."""

import json
import uuid

import httpx
import pytest

from messages import GENUINE, SCAM, SUBTLE

PHISH = """From: Bank <alert@my-bank-login.example>
Reply-To: x@other.example
Dear customer, your account will be suspended within 24 hours. Verify your password at hxxps://my-bank-login[.]example/verify"""


def kinds(text):
    from app.ai.indicators import extract

    return {(i["type"], i["value"]) for i in extract(text)}


def test_indicators_are_found_and_cleaned():
    found = kinds("Visit hxxp://Bad[.]example/Path?a=1, mail x@evil.test. IP 203.0.113.9 and pay fraud@demoupi. "
                  "Hash D41D8CD98F00B204E9800998ECF8427E; see invoice.pdf, setup.exe, 1.2.3 and 999.1.1.1")
    assert found == {("url", "http://bad.example/Path?a=1"), ("domain", "bad.example"), ("email", "x@evil.test"), ("domain", "evil.test"),
                     ("ip", "203.0.113.9"), ("upi", "fraud@demoupi"), ("hash", "d41d8cd98f00b204e9800998ecf8427e")}


def test_common_domains_are_not_indicators():
    assert kinds("https://www.google.com/search and a@gmail.com") == {("url", "https://www.google.com/search"), ("email", "a@gmail.com")}


def test_defang():
    from app.ai.indicators import defang

    assert defang("https://a.b.example/x") == "hxxps://a[.]b[.]example/x"


@pytest.mark.parametrize("text, kind, category, low, high", [
    (PHISH, "email", "phishing", 80, 100),
    ("Files were encrypted and a ransom note was left", "incident", "ransomware", 55, 100),
    ("Customer records exposed after a data breach", "report", "data_breach", 28, 100),
    ("Staff found encrypted files on two computers. A note demands payment in cryptocurrency and threatens to publish records.", "incident", "ransomware", 55, 100),
    ("We share encrypted files on the portal. The team will release the report on Friday.", "email", "other", 0, 0),
    ("Hi Priya, lunch at 1pm? Bring the report.docx", "email", "other", 0, 0),
    ("https://www.google.com/", "url", "other", 0, 10),
    ("https://en.wikipedia.org/wiki/Bank", "url", "other", 0, 10),
])
def test_rule_engine(text, kind, category, low, high):
    from app.ai.engine import analyze

    result = analyze(text, kind)
    assert result["category"] == category and low <= result["risk_score"] <= high, result
    for finding in result["findings"]:
        assert finding["evidence"] and finding["explanation"]


def test_repeating_words_does_not_raise_the_score():
    from app.ai.engine import analyze

    assert analyze("urgent " * 50, "report")["risk_score"] == analyze("urgent", "report")["risk_score"]


def test_analysis_says_no_ai_was_used(analyst):
    response = analyst.post("/api/copilot/analyses", json={"input_type": "email", "text": PHISH})
    body = response.json()
    assert response.status_code == 201 and body["uses_ai"] is False and "no AI model" in body["engine"]
    pdf = analyst.get(f"/api/copilot/analyses/{body['id']}/report.pdf")
    assert pdf.content.startswith(b"%PDF")


def test_analyses_are_private(analyst, officer):
    made = analyst.post("/api/copilot/analyses", json={"input_type": "sms", "text": "Verify at https://x.example/login"}).json()
    assert officer.get(f"/api/copilot/analyses/{made['id']}/report.pdf").status_code == 404
    assert made["id"] not in officer.get("/api/copilot/analyses").text


@pytest.mark.parametrize("kind, text", [("url", "not a link"), ("ip", "300.1.1.1"), ("hash", "xyz")])
def test_wrong_input_is_explained(analyst, kind, text):
    response = analyst.post("/api/copilot/analyses", json={"input_type": kind, "text": text})
    assert response.status_code == 422 and "not a valid" in response.json()["detail"]


def test_analysis_never_opens_links(analyst, monkeypatch):
    import socket

    def refuse(*args, **kwargs):
        raise AssertionError("The engine tried to use the network")

    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    from app.ai import providers

    result, _, uses_ai = providers.analyze(PHISH, "email", {})
    assert result["risk_score"] > 50 and not uses_ai


@pytest.fixture
def gemini(monkeypatch):
    """Pretends to be the Gemini API."""
    from app.config import settings

    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "secret-key")
    calls = []

    def answer_with(content, status=200):
        def post(url, **options):
            calls.append((url, options))
            body = {"candidates": [{"content": {"parts": [{"text": content}]}}]}
            return httpx.Response(status, json=body, request=httpx.Request("POST", url))

        monkeypatch.setattr(httpx, "post", post)
        return calls

    return answer_with


OPINION = {"category": "phishing", "risk_score": 5, "confidence": "high", "summary": "A fake login page.", "reasoning": ["Urgent tone"], "actions": ["Block it"]}


def test_gemini_answers_are_used_and_bounded(gemini):
    from app.ai import engine, providers

    calls = gemini(json.dumps(OPINION))
    result, label, uses_ai = providers.analyze(PHISH, "email", {})
    assert uses_ai and "Gemini" in label and result["summary"] == "A fake login page."
    assert result["risk_score"] == engine.analyze(PHISH, "email")["risk_score"]  # a low AI score cannot hide evidence
    url, options = calls[0]
    assert "secret-key" not in url and options["headers"]["x-goog-api-key"] == "secret-key"


def test_invented_citations_are_removed(gemini):
    from app.ai import providers

    gemini(json.dumps(OPINION | {"summary": "It uses CVE-2026-1234. The domain is reserved by RFC 6756.", "reasoning": ["Per RFC 6756", "Urgent tone"]}))
    result, _, _ = providers.analyze(PHISH + " It uses CVE-2026-1234.", "report", {})
    assert result["summary"] == "It uses CVE-2026-1234." and result["ai_reasoning"] == ["Urgent tone"]


@pytest.mark.parametrize("content, status", [("not json", 200), (json.dumps(OPINION | {"category": "aliens"}), 200), ("{}", 200), ("", 429), ("", 500)])
def test_bad_ai_answers_fall_back_honestly(gemini, content, status):
    from app.ai import providers

    gemini(content, status)
    result, label, uses_ai = providers.analyze(PHISH, "email", {})
    assert not uses_ai and "AI unavailable" in label and "rule engine only" in result["notice"]


def test_rules_tell_genuine_messages_from_scams():
    from app.ai.engine import analyze

    scores = {name: analyze(text, "sms")["risk_score"] for name, text in (GENUINE | SCAM).items()}
    assert {n for n, s in scores.items() if s >= 28} == set(SCAM), scores


@pytest.mark.parametrize("kind, text, limited", [
    ("sms", GENUINE["upi_debit"], True),       # nothing supports the model
    ("sms", SUBTLE["courier_kyc"], True),      # a real scam: still "medium", never "low"
    ("sms", SCAM["family"], False),            # the rules agree
    ("incident", GENUINE["friend"], False),    # descriptions need the model's judgement
])
def test_ai_alone_cannot_call_a_message_dangerous(gemini, kind, text, limited):
    from app.ai import providers

    gemini(json.dumps(OPINION | {"risk_score": 75}))
    result, _, uses_ai = providers.analyze(text, kind, {})
    assert uses_ai and result["ai_reasoning"] == ["Urgent tone"]
    if limited:
        assert result["risk_score"] == providers.UNSURE and result["risk_level"] == "medium" and result["category"] == "other" and "75/100" in result["notice"]
    else:
        assert result["risk_score"] == 75 and result["category"] == "phishing" and "notice" not in result


def test_missing_key_is_not_called_ai(monkeypatch):
    from app.ai import providers
    from app.config import settings

    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    assert providers.describe()["uses_ai"] is False


def test_correlation_explains_the_link(officer, hospital, police, new_incident):
    domain = f"{uuid.uuid4().hex[:10]}.example"
    a = new_incident(officer, title="First", description=f"Customers were sent to https://{domain}/a")
    b = new_incident(hospital, title="Second", description=f"Staff saw https://{domain}/b")
    c = new_incident(hospital, title="Unrelated", description="A printer was stolen from the office", category="other")
    related = {r["incident"]["id"]: r for r in police.get(f"/api/incidents/{a['id']}").json()["related"]}
    assert c["id"] not in related
    reasons = related[b["id"]]["reasons"]
    assert any(r.get("value") == domain for r in reasons) and 0 < related[b["id"]]["strength"] <= 100
    # The bank learns that a link exists, but not who the other organization is.
    seen = next(r for r in officer.get(f"/api/incidents/{a['id']}").json()["related"] if any(x.get("value") == domain for x in r["reasons"]))
    assert seen["incident"]["redacted"] and "Western Health" not in json.dumps(seen)


def test_graph(police, retail):
    graph = police.get("/api/graph").json()
    types = {n["type"] for n in graph["nodes"]}
    assert types == {"organization", "incident", "indicator", "campaign"}
    ids = {n["id"] for n in graph["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in graph["edges"])
    assert any(n["label"] == "secure-kyc-update.example" for n in graph["nodes"])
    assert graph["relationships"] and all(r["reasons"] for r in graph["relationships"])
    limited = retail.get("/api/graph").text  # its own incident shares an address with a hidden one
    assert "Restricted" in limited and "Staff mailbox taken over" not in limited and "Western Health" not in limited


def test_adding_an_indicator_later_creates_the_link(officer, hospital, new_incident):
    domain = f"{uuid.uuid4().hex[:10]}.example"
    new_incident(hospital, description=f"Seen at {domain} today")
    mine = new_incident(officer, description="Nothing technical is known so far")
    url = f"/api/incidents/{mine['id']}"
    assert not [r for r in officer.get(url).json()["related"] if any(x.get("value") == domain for x in r["reasons"])]
    assert officer.post(f"{url}/indicators", json=[{"type": "domain", "value": domain.replace(".", "[.]")}]).status_code == 201
    assert officer.post(f"{url}/indicators", json=[{"type": "domain", "value": domain}]).status_code == 409
    assert officer.post(f"{url}/indicators", json=[{"type": "ip", "value": "nope"}]).status_code == 422
    assert [r for r in officer.get(url).json()["related"] if any(x.get("value") == domain for x in r["reasons"])]


SHARE = {"title": "Block this domain", "text": "Contact ravi@corp.test or 98765 43210. Victim: Acme Clinic.", "terms": ["Acme Clinic"], "category": "phishing",
         "severity": "high", "tlp": "amber", "scope": "selected", "indicators": ["bad-site.example"]}


def org_id(client, name):
    return next(o["id"] for o in client.get("/api/organizations").json() if name in o["name"])


def test_sharing_redacts_limits_and_records(officer, hospital, retail, admin):
    body = SHARE | {"org_ids": [org_id(officer, "Western Health")], "hide_source": True}
    made = officer.post("/api/intel", json=body).json()
    assert made["redactions"] == 3
    for removed in ("ravi@", "98765", "Acme"):
        assert removed not in made["summary"]
    assert retail.post(f"/api/intel/{made['id']}/open").status_code == 404
    assert made["id"] not in retail.get("/api/intel").text
    opened = hospital.post(f"/api/intel/{made['id']}/open").json()
    assert opened["org"]["name"] == "Source withheld" and "accesses" not in opened and "recipients" not in opened
    log = officer.post(f"/api/intel/{made['id']}/open").json()["accesses"]
    assert [a["user"]["name"] for a in log] == ["Neha Joshi"]
    assert hospital.post(f"/api/intel/{made['id']}/revoke").status_code == 404
    assert officer.post(f"/api/intel/{made['id']}/revoke").status_code == 200
    assert hospital.post(f"/api/intel/{made['id']}/open").status_code == 404


def test_one_recipient_can_be_revoked(officer, hospital, retail):
    ids = [org_id(officer, "Western Health"), org_id(officer, "Sahyadri")]
    made = officer.post("/api/intel", json=SHARE | {"org_ids": ids}).json()
    assert officer.post(f"/api/intel/{made['id']}/revoke?org_id={ids[0]}").status_code == 200
    assert hospital.post(f"/api/intel/{made['id']}/open").status_code == 404
    assert retail.post(f"/api/intel/{made['id']}/open").status_code == 200


def test_sharing_rules(officer):
    assert officer.post("/api/intel", json=SHARE | {"scope": "all"}).status_code == 422  # amber cannot go to everyone
    assert officer.post("/api/intel", json=SHARE).status_code == 422  # no recipients
    assert officer.post("/api/intel", json=SHARE | {"scope": "all", "tlp": "green", "indicators": ["???"]}).status_code == 422


def test_early_warning_patterns(analyst, officer, police):
    alerts = analyst.get("/api/alerts").json()
    rules = {a["rule"] for a in alerts}
    assert {"repeated_indicator", "similar_phishing"} <= rules
    for alert in alerts:
        assert alert["observations"] and alert["recommendations"] and "not the chance of an attack" in alert["confidence_basis"]
    mine = [a for a in officer.get("/api/alerts").json() if a["rule"] == "repeated_indicator"]
    assert mine and all(set(a["organizations"]) == {"Gujarat National Cooperative Bank"} for a in mine) and any(a["other_organizations"] for a in mine)


def test_new_reports_raise_and_reopen_alerts(officer, hospital, retail, analyst, new_incident):
    domain = f"{uuid.uuid4().hex[:10]}.example"
    new_incident(officer, description=f"Seen {domain}")
    new_incident(hospital, description=f"Also seen {domain}")

    def find():
        return next(a for a in analyst.get("/api/alerts").json() if any(domain in o for o in a["observations"]))

    alert = find()
    assert alert["status"] == "active"
    assert analyst.post(f"/api/alerts/{alert['id']}/acknowledge").status_code == 200
    analyst.post("/api/alerts/scan")
    assert find()["status"] == "acknowledged"
    new_incident(retail, description=f"Now here: {domain}")
    assert find()["status"] == "active"
    assert any(alert["title"] in n["title"] for n in officer.get("/api/notifications").json()["items"])
