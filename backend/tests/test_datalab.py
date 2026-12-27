"""The Data Lab: generating, importing, testing and removing, always through the API."""

import io
import json
import zipfile

import httpx
import pytest
from sqlalchemy import func, select

from app.config import settings
from app.datalab import connectors, content, generator, importer, samples, scenarios, suite
from app.models import Dataset, Evidence, Incident, Investigation, Organization, User

LAB = "/api/data-lab"


@pytest.fixture(autouse=True)
def no_job_limit():
    from app.routers.datalab import _jobs

    _jobs._hits.clear()


def make(client, path="/datasets", **body):
    response = client.post(LAB + path, json={"name": "Test dataset", "organizations": 3, "incidents": 12, "evidence_files": 3} | body if path == "/datasets" else body)
    assert response.status_code == 201, response.text
    return response.json()


def detail(client, dataset):
    response = client.get(f"{LAB}/datasets/{dataset['id']}")
    assert response.status_code == 200, response.text
    return response.json()


def total(client):
    return len(client.get("/api/incidents?limit=500").json())


def broken(shown):
    return [f"{r['name']}: {r['detail']}" for r in shown["quality"]["rules"] if not r["passed"]]


def remove(client, *datasets):
    return client.post(f"{LAB}/reset", json={"dataset_ids": [d["id"] for d in datasets], "confirm": "RESET"})


def send(client, path, sample, **data):
    return client.post(LAB + path, files={"file": (sample, samples.FILES[sample])}, data=data)


def bring_in(client, sample, **data):
    seen = send(client, "/imports/preview", sample).json()
    adapter = seen["adapter"]
    response = send(client, "/imports", sample, adapter=adapter, mapping=json.dumps(seen["suggestions"][adapter]), **{"name": "Imported sample", "source_name": "Data Lab sample"} | data)
    assert response.status_code == 201, response.text
    return response.json()


# --- Who may do what ---

def test_only_some_roles_may_use_it(app, officer, forensic, legal, hospital, police, analyst):
    from fastapi.testclient import TestClient

    assert TestClient(app).get(LAB).status_code == 401
    for person in (officer, forensic, legal, hospital):
        assert person.get(LAB).status_code == 403
        assert person.post(f"{LAB}/datasets", json={}).status_code == 403
        assert person.post(f"{LAB}/runs", json={}).status_code == 403
    for person in (police, analyst):
        assert person.get(LAB).status_code == 200
        assert person.post(f"{LAB}/reset", json={"dataset_ids": [], "confirm": "RESET"}).status_code == 403


# --- Generating ---

def test_the_same_seed_gives_the_same_plan():
    options = generator.Options(seed=7, incidents=40, organizations=5, evidence_files=6, until="2026-11-30")
    assert generator.plan(options) == generator.plan(options)
    assert generator.plan(options) != generator.plan(options.model_copy(update={"seed": 8}))


@pytest.mark.parametrize("change", [{"incidents": 151}, {"organizations": 0}, {"days": 400}, {"until": "2090-01-01"}, {"categories": {"weather": 1}}, {"categories": {"phishing": 0}}, {"severities": {"purple": 3}}])
def test_impossible_options_are_refused(analyst, change):
    assert analyst.post(f"{LAB}/datasets", json={"incidents": 5} | change).status_code == 422


def test_generated_records_are_labelled_and_reach_the_normal_pages(admin, analyst):
    made = make(analyst, seed=11)
    shown = detail(admin, made)
    assert broken(shown) == []
    assert made["label"] == "SYNTHETIC" and made["counts"]["incidents"] == 12 == len(shown["incidents"]) and made["counts"]["evidence"] == 3
    assert all("(Synthetic" in o["name"] and o["department"] and o["contact_role"] and o["risk_level"] for o in shown["organizations"])
    assert all(i["risk"]["score"] == max(0, min(100, sum(p["points"] for p in i["risk"]["parts"]))) for i in shown["incidents"])
    first = shown["incidents"][0]
    normal = admin.get(f"/api/incidents/{first['id']}").json()
    assert normal["origin"] == "synthetic" and normal["dataset_id"] == made["id"]
    listed = {i["id"] for i in admin.get("/api/incidents?limit=500").json()}
    assert first["id"] in listed
    case = shown["investigations"][0]
    assert admin.get(f"/api/investigations/{case['id']}").status_code == 200
    file = shown["evidence"][0]
    checked = admin.post(f"/api/evidence/{file['id']}/verify").json()
    assert checked["result"] in ("pass", "pending"), checked


def test_chosen_shares_are_respected(analyst, admin):
    made = make(analyst, seed=3, incidents=20, evidence_files=0, categories={"ransomware": 1}, severities={"critical": 1})
    shown = detail(admin, made)
    assert {(i["category"], i["severity"]) for i in shown["incidents"]} == {("ransomware", "critical")}
    assert shown["evidence"] == [] and broken(shown) == []


def test_generated_accounts_cannot_sign_in(analyst, db):
    db.rollback()
    make(analyst, seed=5, incidents=2, evidence_files=0)
    users = db.scalars(select(User).join(Organization, User.org_id == Organization.id).where(Organization.dataset_id.is_not(None))).all()
    assert users and not any(u.active for u in users)


def test_no_account_can_be_made_in_a_generated_organization(analyst, admin):
    org = detail(admin, make(analyst, seed=6, incidents=2, evidence_files=0))["organizations"][0]
    body = {"email": "new.person@sentinel.demo", "full_name": "New Person", "role": "org_officer", "org_id": org["id"], "password": "Long-Enough-Pass-2027"}
    response = admin.post("/api/users", json=body)
    assert response.status_code == 422, response.text


# --- Scenarios ---

@pytest.mark.parametrize("key", scenarios.SCENARIOS)
def test_a_scenario_is_complete(analyst, admin, key):
    made = analyst.post(f"{LAB}/scenarios/{key}")
    assert made.status_code == 201, made.text
    shown = detail(admin, made.json())
    assert broken(shown) == []
    assert shown["incidents"] and shown["investigations"] and shown["evidence"] and shown["options"]["story"]
    tasks = admin.get(f"/api/incidents/{shown['incidents'][0]['id']}").json()["tasks"]
    assert tasks
    answer = analyst.post(f"{LAB}/datasets/{shown['id']}/analyze").json()
    assert answer["mode"] == "RULE_BASED_DEMO" and answer["result"]["findings"] and answer["origin"] == "synthetic"
    assert remove(admin, shown).status_code == 200


def test_the_phishing_scenario_connects_three_organizations(police, admin, forensic):
    shown = detail(police, police.post(f"{LAB}/scenarios/phishing").json())
    assert len({i["organization"] for i in shown["incidents"]}) >= 3
    shared = [i for i in shown["indicators"] if len(i["incidents"]) > 1]
    assert shared and any(i["related"] for i in shown["incidents"])
    held = police.get(f"{LAB}/datasets/{shown['id']}/custody").json()
    assert all(e["events"] and e["check"]["status"] in ("intact", "waiting") for e in held["evidence"])
    file = shown["evidence"][0]
    for how in ("flip_byte", "edit_text", "metadata", "truncate"):
        response = police.post(f"{LAB}/datasets/{shown['id']}/tamper", json={"evidence_id": file["id"], "how": how})
        if response.status_code == 422:
            continue  # not every change fits every kind of file
        result = response.json()
        assert result["detected"] and result["original_unchanged"] and result["original"]["result"] != "fail", result
        assert result["original"]["computed_sha256"] == file["sha256"] != result["copy"]["computed_sha256"]
    assert police.get(f"/api/evidence/{file['id']}").json()["sha256"] == file["sha256"]
    other = make(police, seed=9, incidents=3, evidence_files=1)
    assert police.post(f"{LAB}/datasets/{other['id']}/tamper", json={"evidence_id": file["id"]}).status_code == 404


def test_evidence_samples_in_every_format(analyst, admin):
    made = analyst.post(f"{LAB}/evidence-samples", json={"name": "Samples"})
    assert made.status_code == 201, made.text
    shown = detail(admin, made.json())
    assert broken(shown) == []
    assert {e["filename"].rpartition(".")[2] for e in shown["evidence"]} >= {"txt", "json", "csv", "eml", "pdf"}


# --- Removing ---

def test_reset_removes_the_selected_dataset_and_nothing_else(admin, police, analyst, new_incident, officer, db):
    db.rollback()
    one, two = make(police, seed=21), make(police, seed=22)
    own = new_incident(officer)
    ids = [i["id"] for i in detail(admin, one)["incidents"]]
    before = total(admin)
    assert remove(admin, one).status_code == 200
    assert all(admin.get(f"/api/incidents/{i}").status_code == 404 for i in ids)
    assert admin.get(f"{LAB}/datasets/{one['id']}").status_code == 404
    assert total(admin) == before - 12
    assert admin.get(f"/api/incidents/{own['id']}").status_code == 200
    assert broken({"quality": admin.post(f"{LAB}/datasets/{two['id']}/quality").json()}) == []


def test_reset_needs_a_choice_and_the_word(admin, police):
    made = make(police, seed=23, incidents=2, evidence_files=0)
    assert admin.post(f"{LAB}/reset", json={"dataset_ids": [], "confirm": "RESET"}).status_code == 422
    assert admin.post(f"{LAB}/reset", json={"dataset_ids": [made["id"]], "confirm": "yes"}).status_code == 422
    assert admin.get(f"{LAB}/datasets/{made['id']}").status_code == 200


def test_own_evidence_in_a_generated_case_is_never_deleted(admin, police, upload):
    made = make(police, seed=24)
    case = detail(police, made)["investigations"][0]
    added = upload(police, case["id"])
    assert added.status_code == 201, added.text
    assert detail(admin, made)["blockers"]
    refused = remove(admin, made)
    assert refused.status_code == 409 and "Nothing was deleted" in refused.json()["detail"]
    assert police.get(f"/api/evidence/{added.json()['id']}").status_code == 200


def test_a_failure_half_way_leaves_nothing(police, monkeypatch, db):
    from app.services import evidence

    before = db.scalar(select(func.count()).select_from(Incident))
    db.rollback()
    real, calls = evidence.create, []

    def fail_second(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("disk full")
        return real(*args, **kwargs)

    monkeypatch.setattr(evidence, "create", fail_second)
    with pytest.raises(RuntimeError):
        police.post(f"{LAB}/datasets", json={"name": "Will fail", "incidents": 6, "evidence_files": 3})
    assert db.scalar(select(func.count()).select_from(Incident)) == before
    assert not db.scalar(select(Dataset).where(Dataset.name == "Will fail"))


# --- Importing ---

def test_import_report_counts_every_problem(analyst, admin):
    seen = send(analyst, "/imports/preview", "incidents-with-errors.csv").json()
    assert seen["adapter"] == "incidents" and seen["label"] == "SYNTHETIC" and len(seen["preview"]) == 8
    report = send(analyst, "/imports/check", "incidents-with-errors.csv", adapter="incidents", mapping=json.dumps(seen["suggestions"]["incidents"])).json()
    assert {k: report[k] for k in samples.EXPECTED_ERRORS} == samples.EXPECTED_ERRORS
    shown = detail(admin, bring_in(analyst, "incidents-with-errors.csv"))
    assert len(shown["incidents"]) == 2 and broken(shown) == []


@pytest.mark.parametrize(("name", "adapter", "incidents"), [("incidents-sample.csv", "incidents", 6), ("flows-cic-format.csv", "cic-ids2017", 4), ("phishing-links-sample.csv", "phishing-urls", 1)])
def test_every_adapter_imports_its_sample(analyst, admin, name, adapter, incidents):
    shown = detail(admin, bring_in(analyst, name, captured="2026-11-01"))
    assert shown["options"]["adapter"] == adapter and len(shown["incidents"]) == incidents and broken(shown) == []


def upload_text(client, path, text, **data):
    return client.post(LAB + path, files={"file": ("data.csv", text.encode())}, data=data)


def test_public_records_need_a_licence_and_are_not_attacks_here(analyst, admin):
    text = "srcip,dstip,proto,service,attack_cat,Stime\n175.45.176.1,149.171.126.10,tcp,http,Exploits,1424242193\n175.45.176.2,149.171.126.11,udp,-,,1424242194\n175.45.176.1,149.171.126.12,tcp,ftp,Exploits,1424242195\n"
    seen = upload_text(analyst, "/imports/preview", text).json()
    assert (seen["adapter"], seen["label"]) == ("unsw-nb15", "PUBLIC_DATASET")
    data = {"adapter": "unsw-nb15", "mapping": json.dumps(seen["suggestions"]["unsw-nb15"]), "name": "UNSW part", "source_name": "UNSW-NB15"}
    assert upload_text(analyst, "/imports", text, **data).status_code == 422
    radar = admin.get("/api/radar").json()
    made = upload_text(analyst, "/imports", text, **data, licence="Academic research", source_url="https://research.unsw.edu.au/projects/unsw-nb15-dataset")
    assert made.status_code == 201, made.text
    shown = detail(admin, made.json())
    assert broken(shown) == [] and shown["label"] == "PUBLIC_DATASET" and shown["report"]["normal"] == 1
    assert shown["source"]["licence"] == "Academic research" and shown["source"]["retrieved_at"]
    incident = admin.get(f"/api/incidents/{shown['incidents'][0]['id']}").json()
    assert incident["origin"] == "public" and "does not describe an attack" in incident["description"] and not incident["indicators"] and not incident["tasks"]
    assert admin.get("/api/radar").json() == radar  # not on the map of India


def test_phiusiil_labels_are_not_turned_around(analyst):
    text = "URL,URLSimilarityIndex,label\nhttps://good.example/,100,1\nhttps://bad.example/x,20,0\n"
    seen = upload_text(analyst, "/imports/preview", text).json()
    assert seen["phishing_value"] == "0"
    report = upload_text(analyst, "/imports/check", text, adapter="phishing-urls", mapping=json.dumps({"url": "URL", "label": "label"}), phishing_value="0").json()
    assert (report["valid"], report["normal"]) == (1, 1)


@pytest.mark.parametrize(("name", "data", "status"), [
    ("data.exe", b"a,b\n1,2\n", 422), ("data.csv", b"", 422), ("data.csv", b"a,b\n", 422), ("data.csv", b"\0\1\2", 422), ("data.json", b"{broken", 422), ("data.json", b'"text"', 422),
    ("data.csv", b"a,b\n" + b"1,2\n" * 3_000_000, 413)])
def test_bad_files_are_refused(analyst, name, data, status):
    assert analyst.post(f"{LAB}/imports/preview", files={"file": (name, data)}).status_code == status


def test_a_wrong_mapping_is_refused(analyst):
    for mapping in ("nonsense", "[1]", json.dumps({"url": "missing"}), json.dumps({"unknown": "url"}), "{}"):
        assert send(analyst, "/imports/check", "phishing-links-sample.csv", adapter="phishing-urls", mapping=mapping).status_code == 422


def test_paths_in_names_are_harmless(analyst):
    response = analyst.post(f"{LAB}/imports/preview", files={"file": ("../../etc/incidents.csv", samples.FILES["incidents-sample.csv"])})
    assert response.json()["name"] == "incidents.csv"
    assert analyst.get(f"{LAB}/imports/samples/..%2F..%2Fconfig.py").status_code == 404


# --- Export ---

def test_an_export_can_be_imported_again(analyst, admin):
    made = make(analyst, seed=31, incidents=5, evidence_files=1)
    response = analyst.get(f"{LAB}/datasets/{made['id']}/export")
    data = response.json()
    assert data["label"] == "SYNTHETIC" and len(data["incidents"]) == 5 and "never happened" in json.dumps(data)
    seen = analyst.post(f"{LAB}/imports/preview", files={"file": ("again.json", response.content)}).json()
    assert seen["label"] == "SYNTHETIC" and seen["rows"] == 5
    report = analyst.post(f"{LAB}/imports/check", files={"file": ("again.json", response.content)}, data={"adapter": "incidents", "mapping": json.dumps(seen["suggestions"]["incidents"])}).json()
    assert report["valid"] == 5, report
    archive = zipfile.ZipFile(io.BytesIO(analyst.get(f"{LAB}/datasets/{made['id']}/export?form=csv").content))
    assert {"README.txt", "incidents.csv", "organizations.csv", "indicators.csv"} <= set(archive.namelist())


def test_formulas_in_exports_are_defused():
    from app.datalab.datasets import table

    assert "'=HYPERLINK" in table([{"title": '=HYPERLINK("x")'}])


# --- Live sources ---

@pytest.fixture
def feed(monkeypatch):
    def answer(status=200, text="", error=None):
        def handle(request):
            if error:
                raise error
            return httpx.Response(status, text=text)

        def stream(method, url, **options):
            options.pop("follow_redirects", None)
            return httpx.Client(transport=httpx.MockTransport(handle)).stream(method, url, headers=options["headers"])

        monkeypatch.setattr(connectors.httpx, "stream", stream)

    monkeypatch.setattr(settings, "urlhaus_auth_key", "secret-key-123")
    return answer


URLHAUS = '# comment\n# id,dateadded,url,url_status,last_online,threat,tags,urlhaus_link,reporter\n"1","2026-12-01 10:00:00","http://203.0.113.5/a.bin","online","","malware_download","elf","https://urlhaus.abuse.ch/url/1/","x"\n'


def test_without_a_key_nothing_is_fetched(analyst):
    assert analyst.post(f"{LAB}/connectors/phishtank/fetch").status_code == 409
    assert {c["key"]: c["configured"] for c in analyst.get(f"{LAB}/connectors").json()}["phishtank"] is False


def test_live_records_are_labelled_only_after_they_arrived(analyst, admin, feed, db):
    db.rollback()
    before = len(admin.get(LAB).json()["datasets"])
    for case in ({"status": 403}, {"status": 200, "text": "<html>busy</html>"}, {"error": httpx.ConnectError("https://urlhaus-api.abuse.ch/v2/files/exports/secret-key-123/")}):
        feed(**case)
        response = analyst.post(f"{LAB}/connectors/urlhaus/fetch")
        assert response.status_code == 502 and "secret-key-123" not in response.text
    assert len(admin.get(LAB).json()["datasets"]) == before
    feed(text=URLHAUS)
    made = analyst.post(f"{LAB}/connectors/urlhaus/fetch")
    assert made.status_code == 201, made.text
    shown = detail(admin, made.json())
    assert shown["label"] == "LIVE_FEED" and shown["source"]["retrieved_at"] and broken(shown) == []
    assert shown["incidents"][0]["category"] == "malware" and "secret-key-123" not in json.dumps(shown)
    assert analyst.post(f"{LAB}/connectors/urlhaus/fetch").status_code == 429


# --- AI checks and the test centre ---

def test_every_ai_check_passes_without_a_model(analyst):
    checks = analyst.get(f"{LAB}/ai-checks").json()["checks"]
    results = [analyst.post(f"{LAB}/ai-checks/{c['key']}").json() for c in checks]
    assert [r["key"] for r in results if not r["passed"]] == []
    assert all(r["mode"] == "RULE_BASED_DEMO" and r["explanation"] and r["recommendations"] for r in results)


def test_the_whole_suite_runs_and_reports(admin, db):
    db.rollback()
    before = total(admin)
    run = admin.post(f"{LAB}/runs", json={}).json()
    assert run["planned"] == len(suite.TESTS)
    while run["next"]:
        run = admin.post(f"{LAB}/runs/{run['id']}/next").json()
    assert [f"{r['code']}: {r['actual']} {r['error']}" for r in run["results"] if r["status"] == "FAIL"] == []
    if not run["environment"]["is_blockchain"]:
        assert {r["status"] for r in run["results"] if r["category"].startswith("Blockchain")} & {"SKIPPED", "PENDING"}
    assert run["finished_at"] and total(admin) == before
    assert admin.get(f"{LAB}/runs/{run['id']}/report.pdf").content[:4] == b"%PDF"
    assert admin.get(f"{LAB}/runs/{run['id']}/report.csv").text.count(run["reference"]) == run["planned"]


def test_a_broken_platform_is_reported_as_fail(admin, monkeypatch):
    """The result must follow the platform, not a stored answer."""
    from app import crypto

    monkeypatch.setattr(crypto, "hash_stored", lambda key: "0" * 64)
    run = admin.post(f"{LAB}/runs", json={"categories": ["G"]}).json()
    while run["next"]:
        run = admin.post(f"{LAB}/runs/{run['id']}/next").json()
    assert run["totals"]["FAIL"] >= 1


def test_an_offline_blockchain_is_pending_and_fast(admin, monkeypatch):
    import time

    from app.ledger import besu as module

    monkeypatch.setattr(settings, "ledger_mode", "besu")
    monkeypatch.setattr(settings, "besu_url", "http://127.0.0.1:9")  # nothing listens here
    monkeypatch.setattr(module.ledger, "_down_until", 0.0)
    started = time.monotonic()
    run = admin.post(f"{LAB}/runs", json={"categories": ["I", "J", "G"]}).json()
    while run["next"]:
        run = admin.post(f"{LAB}/runs/{run['id']}/next").json()
    result = {r["code"]: r["status"] for r in run["results"]}
    assert {result[c] for c in ("I1", "I2", "J1", "G2")} == {"PENDING"} and result["G1"] == "PASS"
    assert run["totals"]["FAIL"] == 0 and not run["environment"]["ledger_online"]
    assert time.monotonic() - started < 25


def test_only_the_starter_continues_a_run(admin, police):
    run = admin.post(f"{LAB}/runs", json={"categories": ["N"]}).json()
    assert police.post(f"{LAB}/runs/{run['id']}/next").status_code == 403


# --- Together with the full reset ---

def test_the_full_demo_reset_also_removes_datasets(admin, sign_in):
    boss = sign_in("admin")
    make(boss, seed=41, incidents=4, evidence_files=1)
    assert boss.post("/api/demo/reset", json={"confirm": "RESET"}).status_code == 200
    again = sign_in("admin").get(LAB).json()
    assert again["datasets"] == [] and again["totals"]["organizations"] == 0


def test_reserved_values_only():
    from app.datalab.quality import reserved

    assert reserved("ip", "203.0.113.9") and not reserved("ip", "8.8.8.8")
    assert reserved("url", "http://a.example/x") and not reserved("url", "https://sub.real-site.com/")
    assert len(content.STORIES) == 10 and importer.ADAPTERS
