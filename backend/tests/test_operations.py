"""Incidents, response, rooms, dashboards, the digital twin, and the complete demo story."""

import threading
from datetime import UTC, datetime, timedelta

import pytest


def test_incident_gets_a_plan_and_progress(officer, new_incident):
    made = new_incident(officer, category="ransomware", severity="critical", description="Files were encrypted on 198.51.100.77")
    detail = officer.get(f"/api/incidents/{made['id']}").json()
    assert "no AI model" in detail["plan"]["engine"] and detail["plan"]["uses_ai"] is False
    phases = [t["phase"] for t in detail["tasks"]]
    assert set(phases) == {"containment", "evidence", "notification", "investigation", "recovery", "closure"}
    task = detail["tasks"][0]
    assert officer.patch(f"/api/tasks/{task['id']}", json={"assignee_id": officer.me["id"], "status": "done"}).json()["completed_by"]["id"] == officer.me["id"]
    after = officer.get(f"/api/incidents/{made['id']}").json()
    assert after["progress"]["done"] == 1 and after["status"] == "investigating"
    assert officer.post(f"/api/incidents/{made['id']}/plan").status_code == 409


def test_incident_validation(officer, new_incident):
    base = {"title": "Something", "description": "Something happened", "category": "phishing", "severity": "low", "state": "Goa", "occurred_at": datetime.now(UTC).isoformat()}
    for change in ({"title": ""}, {"state": "Atlantis"}, {"category": "alien"}, {"severity": "extreme"}, {"description": "\0\0\0\0"},
                   {"occurred_at": (datetime.now(UTC) + timedelta(days=2)).isoformat()}, {"indicators": [{"type": "ip", "value": "1.2"}]}):
        assert officer.post("/api/incidents", json=base | change).status_code == 422, change


def test_incident_updates_are_logged(officer, police, new_incident):
    made = new_incident(officer)
    url = f"/api/incidents/{made['id']}"
    assert officer.patch(url, json={"status": "resolved", "severity": "high"}).status_code == 200
    assert police.patch(url, json={"assignee_id": police.me["id"]}).status_code == 200
    assert police.patch(url, json={"visibility": "shared"}).status_code == 403  # only the owner decides
    assert officer.post(f"{url}/notes", json={"text": "Called the customer"}).status_code == 201
    texts = [e["text"] for e in officer.get(url).json()["events"]]
    for expected in ("Changed status from open to resolved", "Changed severity from medium to high", "Assigned to Vikram Desai", "Called the customer"):
        assert expected in texts


def test_filters_search_and_export(police, new_incident):
    made = new_incident(police, title="Zebra crossing camera hacked", state="Goa", city="", category="other", severity="low")
    assert [i["id"] for i in police.get("/api/incidents?q=zebra").json()] == [made["id"]]
    assert [i["id"] for i in police.get(f"/api/incidents?q={made['reference']}").json()] == [made["id"]]
    assert all(i["state"] == "Goa" for i in police.get("/api/incidents?state=Goa").json())
    assert police.get("/api/incidents?q=%25").json() == []  # a percent sign is text, not a wildcard
    assert "Zebra" in police.get("/api/incidents/export.csv?q=zebra").text
    assert any("Zebra" in r["title"] for r in police.get("/api/search?q=zebra").json())


def test_csv_cells_cannot_become_formulas(police, new_incident):
    new_incident(police, title="=cmd|'/c calc'!A1")
    assert "'=cmd" in police.get("/api/incidents/export.csv").text


def test_numbers_stay_unique_when_reported_at_once(sign_in, new_incident):
    clients, references, errors = [sign_in(n) for n in ("officer", "hospital", "campus", "retail")], [], []

    def report(client):
        try:
            for _ in range(3):
                references.append(new_incident(client, description="Reported at the same time")["reference"])
        except AssertionError as error:
            errors.append(error)

    threads = [threading.Thread(target=report, args=(c,)) for c in clients]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and len(set(references)) == 12


def test_dashboard_numbers_match_the_records(police, admin, new_incident):
    before = police.get("/api/overview").json()
    new_incident(police, severity="critical", category="ddos")
    after = police.get("/api/overview").json()
    assert after["metrics"]["incidents"] == before["metrics"]["incidents"] + 1 and after["metrics"]["critical"] == before["metrics"]["critical"] + 1
    assert after["metrics"]["incidents"] == len(police.get("/api/incidents?limit=500").json())
    assert sum(c["count"] for c in after["categories"]) == sum(s["count"] for s in after["severities"]) == after["metrics"]["incidents"]
    assert after["trend"][-1]["incidents"] >= 1 and len(after["trend"]) == 30
    assert "Reported the incident" in police.get("/api/activity?limit=50").text
    assert admin.get("/api/analytics?days=30").json()["total"] > 0


def test_emergency_room(police, hospital, retail, officer, new_incident):
    incident = new_incident(hospital, severity="critical", title="Room test")
    orgs = {o["name"]: o["id"] for o in police.get("/api/organizations").json()}
    body = {"name": "Joint response", "incident_id": incident["id"], "members": [{"org_id": orgs["Gujarat National Cooperative Bank"], "responsibility": "Block payments"}]}
    assert hospital.post("/api/rooms", json=body).status_code == 403
    room = police.post("/api/rooms", json=body).json()
    url = f"/api/rooms/{room['id']}"
    assert police.post("/api/rooms", json=body).status_code == 409
    assert {m["org"]["name"] for m in room["members"]} == {"Gujarat National Cooperative Bank", "Western Health Network", "Western Region Cyber Crime Unit"}
    assert retail.get(url).status_code == 404 and officer.get(url).status_code == 200
    assert officer.get(f"/api/incidents/{incident['id']}").status_code == 200  # membership opens the incident
    assert officer.post(f"{url}/updates", json={"text": "Payments are blocked"}).status_code == 201
    task = police.post(f"/api/incidents/{incident['id']}/tasks", json={"phase": "containment", "title": "Block the payment ID", "org_id": orgs["Gujarat National Cooperative Bank"]}).json()
    assert police.post(f"/api/incidents/{incident['id']}/tasks", json={"phase": "containment", "title": "For an outsider", "org_id": orgs["Sahyadri Retail Group"]}).status_code == 422
    assert officer.patch(f"/api/tasks/{task['id']}", json={"status": "done"}).status_code == 200
    detail = officer.get(url).json()
    assert detail["progress"]["done"] == 1 and "Payments are blocked" in [u["text"] for u in detail["updates"]]
    assert police.put(f"{url}/members", json={"org_id": orgs["Sahyadri Retail Group"], "responsibility": "Watch stores"}).status_code == 200
    assert retail.get(url).status_code == 200
    assert police.delete(f"{url}/members/{orgs['Sahyadri Retail Group']}").status_code == 200
    assert retail.get(url).status_code == 404
    assert police.post(f"{url}/close").status_code == 200
    assert officer.post(f"{url}/updates", json={"text": "Too late"}).status_code == 409


def test_twin_controls_and_ownership(officer, police):
    run = officer.post("/api/twin/runs", json={}).json()
    url = f"/api/twin/runs/{run['id']}"
    assert run["position"] == 0 and run["steps"] == [] and run["outcome"] is None
    assert police.post(f"{url}/step").status_code == 404
    assert officer.post(f"{url}/incident").status_code == 409  # not finished
    first = officer.post(f"{url}/step").json()
    assert first["position"] == 1 and first["states"]["gateway"] == "at_risk"
    while not (state := officer.post(f"{url}/step").json())["finished"]:
        pass
    assert officer.post(f"{url}/step").json()["position"] == state["total"]
    saved = officer.post(f"{url}/incident").json()["incident"]
    assert saved["origin"] == "simulation"
    assert officer.post(f"{url}/incident").status_code == 409
    assert set(officer.post(f"{url}/reset").json()["states"].values()) == {"normal"}


def test_twin_defences_never_make_things_worse():
    from itertools import product

    from app.services import twin

    base = twin.outcome({})
    for values in product([False, True], repeat=4):
        controls = dict(zip(twin.CONTROLS, values, strict=True))
        result = twin.outcome(controls)
        assert result["compromised"] <= base["compromised"] and result["detected_minute"] <= base["detected_minute"], controls
        minutes = [s["minute"] for s in twin.build(controls)]
        assert minutes == sorted(minutes)


@pytest.mark.parametrize("key", ["integrity", "intelligence", "correlation", "custody", "response", "twin"])
def test_the_testing_centre_passes(admin, police, key):
    result = admin.post(f"/api/demo/tests/{key}").json()
    assert result["status"] == "passed", result["logs"]
    assert result["duration_ms"] >= 0 and len(result["logs"]) > 3 and result["expected"] and result["actual"]
    assert "TEST:" not in police.get("/api/incidents").text  # tests never mix with real records
    if key == "correlation":
        assert len(admin.get(f"/api/graph?focus={result['graph_focus']}").json()["relationships"]) == 1


def test_settings(admin, officer, new_incident):
    assert "auto_response_plan" not in officer.get("/api/settings").json()["general"]
    assert admin.patch("/api/settings", json={"auto_response_plan": False}).status_code == 200
    try:
        made = new_incident(officer)
        detail = officer.get(f"/api/incidents/{made['id']}").json()
        assert detail["plan"] is None and detail["tasks"] == []
        assert officer.post(f"/api/incidents/{made['id']}/plan").status_code == 201
    finally:
        admin.patch("/api/settings", json={"auto_response_plan": True})
    assert admin.patch("/api/settings", json={"max_upload_mb": 0}).status_code == 422


def test_reset_restores_the_scenario(admin, officer, new_incident):
    made = new_incident(officer, title="Will be removed")
    assert admin.post("/api/demo/reset", json={"confirm": "yes"}).status_code == 422
    assert admin.post("/api/demo/reset", json={"confirm": "RESET"}).status_code == 200
    assert officer.get(f"/api/incidents/{made['id']}").status_code == 404
    incidents = admin.get("/api/incidents").json()
    assert len(incidents) == 22 and {i["origin"] for i in incidents} == {"demo"}
    assert admin.get("/api/audit/check").json()["intact"]


def test_demo_scenario_connects_the_features(admin, police, legal, sign_in):
    admin.post("/api/demo/reset", json={"confirm": "RESET"})
    case = police.get(f"/api/investigations/{next(i['id'] for i in police.get('/api/investigations').json() if 'KYC' in i['title'])}").json()
    assert len(case["incidents"]) == 3 and len(case["evidence"]) == 4 and case["reports"][0]["status"] == "final"
    assert any("server" in s["incident"]["title"] for s in case["suggested_incidents"])  # the refund scam shares an address
    assert legal.get(f"/api/investigations/{case['id']}").status_code == 200
    assert police.post(f"/api/investigations/{case['id']}/report.pdf").content.startswith(b"%PDF")
    assert police.get("/api/rooms").json()[0]["progress"]["percent"] > 0
    assert len(sign_in("campus").get("/api/intel").json()) == 2
    assert police.get("/api/health").json()["status"] == "ok"
