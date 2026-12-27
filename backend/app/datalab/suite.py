"""The automated tests of the Data Lab. Every result comes from running the platform, never from a stored answer.

API tests send real requests through the complete application, inside this process: sign-in, roles, validation and
database included. Records made by a test are marked "test", stay out of the normal pages, and are deleted after an hour.
"""

import hashlib
import io
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import crypto
from ..ai import indicators as ioc
from ..ai import providers
from ..audit import next_number
from ..config import settings
from ..db import write_session
from ..ledger import LedgerUnavailable, get_ledger
from ..models import Dataset, Evidence, Incident, Investigation, InvestigationMember, TestRun, User, now
from ..security import create_token
from ..services import correlation, custody, demo_tests, evidence, files
from ..services import incidents as incident_service
from . import PUBLIC, importer, quality, samples

CATEGORIES = {
    "A": "Authentication and Authorization", "B": "Organization Isolation", "C": "Incident Creation", "D": "Indicator Validation", "E": "Correlation", "F": "Evidence Upload",
    "G": "SHA-256 Verification", "H": "Tampering Detection", "I": "Blockchain Registration", "J": "Custody Verification", "K": "Investigation Management", "L": "Incident Response",
    "M": "Dataset Import Validation", "N": "API Reliability",
}


class NotPossible(Exception):
    """The test cannot give an answer here. status is SKIPPED or PENDING."""

    def __init__(self, reason: str, status="SKIPPED"):
        super().__init__(reason)
        self.status = status


Failed = demo_tests.Failed


def need(condition, text: str) -> None:
    if not condition:
        raise Failed(text)


class Kit:
    """What a test may use. Sessions are short: a request cannot write while a test holds the database."""

    def __init__(self, user_id: uuid.UUID):
        self.user_id, self._clients = user_id, {}

    def session(self) -> Session:
        return write_session()

    def person(self, session: Session, role: str) -> User:
        return demo_tests.actors(session, role)[0]

    def api(self, who: str | None = None):
        """who: the name before @sentinel.demo, or nothing for a visitor who is not signed in."""
        from fastapi.testclient import TestClient

        from ..main import app

        if who not in self._clients:
            headers = {}
            if who:
                with self.session() as session:
                    user = session.scalar(select(User).where(User.email == f"{who}@sentinel.demo", User.active))
                    if user is None:
                        raise NotPossible(f"The demo account {who}@sentinel.demo is missing. Reset the demo data first")
                    headers = {"Authorization": f"Bearer {create_token(user.id, user.session_version)}"}
            self._clients[who] = TestClient(app, headers=headers, raise_server_exceptions=False)
        return self._clients[who]

    def close(self) -> None:
        for client in self._clients.values():
            client.close()


def answers(response, status: int, what: str) -> None:
    need(response.status_code == status, f"{what}: expected status {status}, got {response.status_code}")


# --- The tests. Each returns what really happened ---

def sign_in(kit: Kit) -> str:
    visitor = kit.api()
    wrong = visitor.post("/api/auth/login", json={"email": f"nobody-{uuid.uuid4().hex[:8]}@sentinel.demo", "password": "not-the-password"})
    answers(wrong, 401, "An unknown account")
    right = visitor.post("/api/auth/login", json={"email": "legal@sentinel.demo", "password": settings.demo_password})
    visitor.cookies.clear()
    answers(right, 200, "The correct password")
    return "Unknown account: 401. Correct password: 200"


def no_session(kit: Kit) -> str:
    paths = ["/api/incidents", "/api/evidence", "/api/investigations", "/api/audit", "/api/data-lab"]
    for path in paths:
        answers(kit.api().get(path), 401, path)
    return f"{len(paths)} protected addresses answered 401"


def roles(kit: Kit) -> str:
    legal, officer, police = kit.api("legal"), kit.api("officer"), kit.api("police")
    answers(legal.post("/api/incidents", json=incident_body()), 403, "A legal reviewer reports an incident")
    answers(officer.post("/api/data-lab/datasets", json={}), 403, "A security officer generates data")
    answers(police.post("/api/data-lab/reset", json={"dataset_ids": [str(uuid.uuid4())], "confirm": "RESET"}), 403, "An investigator resets data")
    answers(officer.get("/api/users"), 403, "A security officer lists accounts")
    return "4 actions outside the role were refused with 403"


def forged_token(kit: Kit) -> str:
    with kit.session() as session:
        user = kit.person(session, "admin")
        token = create_token(user.id, user.session_version)
        old = create_token(user.id, user.session_version - 1)
    head, body, signature = token.split(".")
    forged = f"{head}.{body}.{('A' if signature[0] != 'A' else 'B') + signature[1:]}"
    for name, value in (("A changed token", forged), ("A token of an ended session", old)):
        answers(kit.api().get("/api/incidents", headers={"Authorization": f"Bearer {value}"}), 401, name)
    return "A changed token and a token of an ended session were refused with 401"


def incident_body(**values) -> dict:
    return {"title": "TEST: record of the automated suite", "description": "Synthetic record for an automated test. It never happened.", "category": "phishing", "severity": "low", "state": "Gujarat",
            "city": "Surat", "visibility": "organization", "occurred_at": now().isoformat()} | values


def private_incident(kit: Kit, role: str) -> uuid.UUID:
    with kit.session() as session:
        user = kit.person(session, role)
        made = incident_service.create(session, user, {
            "title": f"TEST: private record {uuid.uuid4().hex[:12]}", "description": "Only the reporting organization may read this synthetic record.", "category": "other", "severity": "low",
            "state": user.org.state, "city": user.org.city, "visibility": "organization", "occurred_at": now()}, origin="test")
        session.commit()
        return made.id


def isolation(kit: Kit) -> str:
    key = private_incident(kit, "org_officer")
    with kit.session() as session:
        owner = session.get(Incident, key).org_id
        email = session.scalar(select(User.email).where(User.org_id == owner, User.active, User.is_demo)).split("@")[0]
    others = [name for name in ("officer", "hospital", "retail") if name != email][:2]
    answers(kit.api(email).get(f"/api/incidents/{key}"), 200, "The own organization")
    for name in others:
        answers(kit.api(name).get(f"/api/incidents/{key}"), 404, f"Another organization ({name})")
        answers(kit.api(name).patch(f"/api/incidents/{key}", json={"severity": "high"}), 404, f"A change by another organization ({name})")
    return f"Owner: 200. {len(others)} other organizations: 404 for reading and for changing"


def evidence_isolation(kit: Kit) -> str:
    with kit.session() as session:
        lead = kit.person(session, "police")
        case = test_case(session, lead)
        item = evidence.create(session, lead, case, io.BytesIO(demo_tests.ORIGINAL), len(demo_tests.ORIGINAL), "isolation-test.log", origin="test")
        key = item.id
    answers(kit.api("police").get(f"/api/evidence/{key}"), 200, "The assigned investigator")
    for name in ("police2", "officer", "analyst"):
        answers(kit.api(name).get(f"/api/evidence/{key}"), 404, f"{name}, who is not assigned")
    return "Assigned investigator: 200. Three people outside the case: 404"


def search_isolation(kit: Kit) -> str:
    key = private_incident(kit, "org_officer")
    with kit.session() as session:
        incident = session.get(Incident, key)
        session.execute(update(Incident).where(Incident.id == key).values(origin="live"))  # test records are never searchable
        session.commit()
        word = incident.title.split()[-1]
        owner = session.scalar(select(User.email).where(User.org_id == incident.org_id, User.active, User.is_demo)).split("@")[0]
    try:
        other = next(n for n in ("hospital", "officer") if n != owner)
        mine, theirs = kit.api(owner).get("/api/search", params={"q": word}).json(), kit.api(other).get("/api/search", params={"q": word}).json()
    finally:
        with kit.session() as session:
            session.execute(update(Incident).where(Incident.id == key).values(origin="test"))
            session.commit()
    need(len(mine) == 1, f"The owner found {len(mine)} results instead of 1")
    need(not theirs, "Another organization found the private incident")
    return "Owner: 1 result. Another organization: no result"


def create_incident(kit: Kit) -> str:
    body = incident_body(title=f"TEST: created over the API {uuid.uuid4().hex[:6]}", description="Synthetic test record that names 198.51.100.200 once.")
    response = kit.api("officer").post("/api/incidents", json=body)
    answers(response, 201, "A complete report")
    saved = response.json()
    with kit.session() as session:
        session.execute(update(Incident).where(Incident.id == uuid.UUID(saved["id"])).values(origin="test"))
        session.commit()
    need(all(saved[k] == body[k] for k in ("title", "description", "category", "severity", "state")), "A stored field differs from what was sent")
    need([i["value"] for i in saved["indicators"]] == ["198.51.100.200"], "The address in the text was not recorded")
    return f"{saved['reference']} was saved with every field unchanged and 1 indicator"


def bad_incidents(kit: Kit) -> str:
    cases = {"an unknown category": {"category": "invented"}, "an empty title": {"title": " "}, "a date in the future": {"occurred_at": (now() + timedelta(days=2)).isoformat()},
             "an unknown state": {"state": "Atlantis"}, "an invalid indicator": {"indicators": [{"type": "ip", "value": "999.1.1.1"}]}}
    for name, change in cases.items():
        answers(kit.api("officer").post("/api/incidents", json=incident_body(**change)), 422, name)
    return f"{len(cases)} of {len(cases)} faulty reports were refused with 422"


def indicator_rules(kit: Kit) -> str:
    good = {("ip", "203.0.113.9"): "203.0.113.9", ("domain", "Portal.Example"): "portal.example", ("url", "HTTPS://Portal.example"): "https://portal.example/", ("email", "Desk@Portal.example"): "desk@portal.example",
            ("hash", "A" * 64): "a" * 64, ("url", "hxxps://portal[.]example/a"): "https://portal.example/a"}
    bad = [("ip", "300.1.1.1"), ("domain", "no spaces allowed.example"), ("url", "javascript:alert(1)"), ("url", "https://"), ("email", "nobody"), ("hash", "xyz"), ("hash", "a" * 63)]
    for (kind, value), expected in good.items():
        need(ioc.normalize(kind, value) == expected, f"{value} became {ioc.normalize(kind, value)}")
    for kind, value in bad:
        need(ioc.normalize(kind, value) is None, f"{value} was accepted as {kind}")
    return f"{len(good)} valid indicators were stored in one spelling, {len(bad)} invalid ones were refused"


def indicator_merge(kit: Kit) -> str:
    found = ioc.extract("See hxxps://merge-test[.]example/a and https://MERGE-TEST.example/a. The sender was desk@merge-test.example.")
    values = [(i["type"], i["value"]) for i in found]
    need(sorted(values) == [("domain", "merge-test.example"), ("email", "desk@merge-test.example"), ("url", "https://merge-test.example/a")], f"Found: {values}")
    return "Two spellings of a link became one, and 3 different indicators were found"


def from_demo(function, needs_ledger=False) -> Callable[[Kit], str]:
    """Uses a test of the Demo & Testing Centre, so the same check is not written twice."""
    def run(kit: Kit) -> str:
        if needs_ledger and get_ledger().is_blockchain:
            besu(kit)  # without the node nothing can be confirmed, which is not a fault of the evidence
        with kit.session() as session:
            result = function(session, session.get(User, kit.user_id), demo_tests.Run())
            session.commit()
        return result[0] if isinstance(result, tuple) else result
    return run


def not_related(kit: Kit) -> str:
    with kit.session() as session:
        officer, police = demo_tests.actors(session, "org_officer", "police")
        words = [uuid.uuid4().hex[:10] for _ in range(2)]
        first = demo_tests.new_incident(session, officer, "TEST: printer is offline", f"The printer on floor two stopped. It asks for paper from {words[0]}.example.", "other")
        second = demo_tests.new_incident(session, police, "TEST: badge reader fault", f"Door seven does not accept visitor badges since noon, says {words[1]}.example.", "malware")
        session.commit()
        linked = [other.id for other, _ in correlation.related(session, first.id)]
    need(second.id not in linked, "Two unrelated reports were linked")
    return "Two reports without anything in common were not linked"


def test_case(session: Session, lead: User) -> Investigation:
    case = Investigation(number=next_number(session, Investigation), title="TEST: case of the automated suite", lead=lead, origin="test", members=[InvestigationMember(user=lead)])
    session.add(case)
    session.commit()
    return case


def upload(kit: Kit) -> str:
    data = f"SYNTHETIC test file {uuid.uuid4()}\n".encode()
    with kit.session() as session:
        case = test_case(session, kit.person(session, "police")).id
    response = kit.api("police").post("/api/evidence", files={"file": ("../../etc/upload-test.log", data)}, data={"investigation_id": str(case), "collected_at": now().isoformat()})
    answers(response, 201, "A log file")
    saved = response.json()
    with kit.session() as session:
        session.execute(update(Evidence).where(Evidence.id == uuid.UUID(saved["id"])).values(origin="test"))
        session.commit()
    need(saved["filename"] == "upload-test.log", f"The path in the name was kept: {saved['filename']}")
    path = crypto._path(saved["id"])
    need(path.exists() and data[:20] not in path.read_bytes(), "The stored file is missing or not encrypted")
    need(b"".join(crypto.read(saved["id"])) == data, "The file cannot be read back unchanged")
    return f"{saved['reference']}: {saved['size']} bytes stored encrypted, the path in the file name was removed"


def bad_files(kit: Kit) -> str:
    cases = {"a program with a .log name": ("tool.log", b"MZ\x90\x00program"), "a false PDF": ("report.pdf", b"not a pdf"), "an unknown type": ("run.exe", b"data"), "an empty file": ("empty.txt", b"")}
    for name, (filename, data) in cases.items():
        try:
            files.check(filename, io.BytesIO(data), len(data), 50)
        except files.FileRejected:
            continue
        raise Failed(f"{name} was accepted")
    try:
        files.check("large.log", io.BytesIO(b"x"), 51 * 1024 * 1024, 50)
    except files.FileRejected:
        return f"{len(cases) + 1} unsuitable files were refused, one of them for its size"
    raise Failed("A file above the size limit was accepted")


def known_hash(kit: Kit) -> str:
    key = f"suite-{uuid.uuid4()}"
    try:
        digest, _ = crypto.store(key, io.BytesIO(b"abc"))
        again = crypto.hash_stored(key)
    finally:
        crypto.discard(key)
    published = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"  # FIPS 180-2, example B.1
    need(digest == published == again, f"SHA-256 of “abc” was {digest}")
    return f"SHA-256 of “abc” is {digest[:16]}…, as published by NIST, before and after storage"


def tampering(kit: Kit) -> str:
    from ..routers.evidence import MODIFICATIONS, modify

    data, noticed = demo_tests.ORIGINAL, 0
    with kit.session() as session:
        user = session.get(User, kit.user_id)
        item = evidence.create(session, user, None, io.BytesIO(data), len(data), "tamper-suite.log", "Automated test", origin="test")
        for how in MODIFICATIONS:
            changed, _ = modify(data, how)
            result = evidence.verify(session, item, user, (f"{how}.log", hashlib.sha256(changed).hexdigest())).result
            need((result == "fail") == (how != "none"), f"“{MODIFICATIONS[how]}” gave {result}")
            noticed += result == "fail"
        need(crypto.hash_stored(str(item.id)) == item.sha256, "The original was changed")
    return f"{noticed} changed copies were detected, an exact copy was accepted, and the original stayed the same"


def besu(kit: Kit):
    ledger = get_ledger()
    if not ledger.is_blockchain:
        raise NotPossible("No blockchain is set up here. The development ledger is in use, and it is not a blockchain")
    with kit.session() as session:
        if not ledger.status(session)["online"]:
            raise NotPossible("The blockchain node is not reachable", "PENDING")
    return ledger


def on_chain(kit: Kit) -> str:
    besu(kit)
    with kit.session() as session:
        user = session.get(User, kit.user_id)
        item = evidence.create(session, user, None, io.BytesIO(demo_tests.ORIGINAL), len(demo_tests.ORIGINAL), "chain-suite.log", "Automated test", origin="test")
        deadline = time.monotonic() + 40
        while item.ledger_tx is None and time.monotonic() < deadline:
            session.rollback()
            time.sleep(0.5)
            session.refresh(item)
        if item.ledger_tx is None:
            raise NotPossible("The blockchain has not confirmed the record yet. It is sent again automatically", "PENDING")
        return f"Transaction {item.ledger_tx[:18]}… in block {item.ledger_block}"


def chain_reads_back(kit: Kit) -> str:
    ledger = besu(kit)
    with kit.session() as session:
        item = session.scalar(select(Evidence).where(Evidence.ledger_mode == "besu").order_by(Evidence.created_at.desc()).limit(1))
        if item is None:
            raise NotPossible("No evidence is on the blockchain yet", "PENDING")
        record = ledger.lookup(session, custody.evidence_key(item.id))
        need(record is not None, f"{item.reference} is not in the contract")
        need(record.sha256 == item.sha256, f"The contract holds another hash for {item.reference}")
    return f"The contract returned the same SHA-256 for {item.reference}, recorded in block {record.block}"


def all_custody(kit: Kit) -> str:
    with kit.session() as session:
        items = session.scalars(select(Evidence).where(Evidence.origin != "test").order_by(Evidence.number.desc()).limit(60)).all()
        if not items:
            raise NotPossible("There is no evidence to check")
        waiting = 0
        for item in items:
            result = custody.check(session, item.id, custody.load(session, item.id))
            need(result["status"] != "tampered", f"{item.reference}: {result['problem']}")
            waiting += result["status"] != "intact"
        if waiting == len(items):
            raise NotPossible("Hashes and signatures are correct, but the ledger has not confirmed any history yet", "PENDING")
    return f"{len(items)} histories are complete and signed. The ledger confirms {len(items) - waiting} of them"


def investigation(kit: Kit) -> str:
    police = kit.api("police")
    response = police.post("/api/investigations", json={"title": "TEST: case life cycle"})
    answers(response, 201, "Opening a case")
    key = response.json()["id"]
    with kit.session() as session:
        session.execute(update(Investigation).where(Investigation.id == uuid.UUID(key)).values(origin="test"))
        session.commit()
    answers(police.post(f"/api/investigations/{key}/notes", json={"text": "First observation"}), 201, "A note")
    answers(police.patch(f"/api/investigations/{key}", json={"status": "closed"}), 422, "Closing without a conclusion")
    answers(police.patch(f"/api/investigations/{key}", json={"status": "closed", "conclusion": "Test finished"}), 200, "Closing with a conclusion")
    answers(police.post(f"/api/investigations/{key}/notes", json={"text": "Too late"}), 409, "A note in a closed case")
    answers(kit.api("legal").get(f"/api/investigations/{key}"), 404, "Someone who is not assigned")
    return "Opened, noted, refused to close without a conclusion, closed, and locked afterwards"


def import_report(kit: Kit) -> str:
    text = samples.FILES["incidents-with-errors.csv"]
    content = importer.read(io.BytesIO(text), "incidents-with-errors.csv", len(text))
    adapter = importer.detect(content["columns"])
    report, _ = importer.evaluate(adapter, content, importer.suggest(importer.ADAPTERS[adapter], content["columns"]))
    found = {k: report[k] for k in ("rows", "valid", "missing", "invalid", "duplicates")}
    need(found == samples.EXPECTED_ERRORS, f"Expected {samples.EXPECTED_ERRORS}, found {found}")
    return ", ".join(f"{v} {k}" for k, v in found.items())


def bad_imports(kit: Kit) -> str:
    cases = {"broken JSON": ("a.json", b'[{"title": '), "another file type": ("a.exe", b"title"), "a binary file": ("a.csv", b"a,b\n\0\0\0"), "an empty file": ("a.csv", b"  ")}
    for name, (filename, data) in cases.items():
        response = kit.api("analyst").post("/api/data-lab/imports/preview", files={"file": (filename, data)})
        answers(response, 422, name)
    return f"{len(cases)} unusable files were refused with an explanation"


def import_label(kit: Kit) -> str:
    text = samples.FILES["flows-cic-format.csv"]
    content = importer.read(io.BytesIO(text), "flows-cic-format.csv", len(text))
    need(importer.default_label(content) == "SYNTHETIC", "A generated sample file was taken for a public dataset")
    for row in content["rows"]:
        row.pop("data_label", None)
    need(not importer.marked(content["rows"]) and importer.default_label(content | {"synthetic": False}) == PUBLIC, "Rows without the mark were not treated as a public dataset")
    report, good = importer.evaluate("cic-ids2017", content, importer.suggest(importer.ADAPTERS["cic-ids2017"], content["columns"]))
    need("Flow Duration" in report["unused_columns"], "An unknown column was used")
    need(report["normal"] > 0 and all("normal" not in f.get("category", "") for _, _, f in good), "Normal traffic was imported as an attack")
    return f"The sample is recognized as SYNTHETIC, other files as {PUBLIC}. {len(report['unused_columns'])} unknown columns are kept but not used"


def reliability(kit: Kit) -> str:
    admin, slowest = kit.api("admin"), (0.0, "")
    paths = ["/api/health", "/api/overview", "/api/incidents", "/api/organizations", "/api/evidence", "/api/investigations", "/api/graph", "/api/analytics", "/api/radar", "/api/tasks", "/api/data-lab"]
    for path in paths:
        started = time.perf_counter()
        answers(admin.get(path), 200, path)
        slowest = max(slowest, (time.perf_counter() - started, path))
    need(slowest[0] < 5, f"{slowest[1]} took {slowest[0]:.1f} seconds")
    return f"{len(paths)} of {len(paths)} addresses answered 200. The slowest was {slowest[1]} with {slowest[0] * 1000:.0f} ms"


def clean_errors(kit: Kit) -> str:
    admin = kit.api("admin")
    checks = [(admin.get("/api/incidents/not-an-id"), 422), (admin.get(f"/api/incidents/{uuid.uuid4()}"), 404), (admin.get("/api/does-not-exist"), 404), (admin.post("/api/incidents", content=b"{broken"), 422)]
    for response, status in checks:
        answers(response, status, str(response.request.url.path))
        need("detail" in response.json() and "Traceback" not in response.text, "An error answer shows internal details")
        need(response.headers.get("x-content-type-options") == "nosniff", "A security header is missing")
    return f"{len(checks)} faulty requests got a clear answer without internal details"


def data_quality(kit: Kit) -> str:
    with kit.session() as session:
        found = session.scalars(select(Dataset).where(Dataset.status == "ready")).all()
        if not found:
            raise NotPossible("No dataset has been generated yet")
        rules = 0
        for dataset in found:
            result = quality.check(session, dataset)
            rules += result["total"]
            broken = next((r for r in result["rules"] if not r["passed"]), None)
            need(broken is None, f"{dataset.reference}, {broken and broken['name']}: {broken and broken['detail']}")
    return f"{len(found)} datasets passed {rules} of {rules} data rules"


@dataclass(frozen=True)
class Test:
    __test__ = False
    code: str
    name: str
    about: str
    expected: str
    run: Callable[[Kit], str]


TESTS = {t.code: t for t in (
    Test("A1", "Sign-in", "Signs in with a wrong and with a correct password.", "The wrong one is refused, the correct one works", sign_in),
    Test("A2", "Protected addresses", "Asks for records without signing in.", "Every address answers 401", no_session),
    Test("A3", "Roles", "Tries actions that a role does not allow.", "Every action is refused with 403", roles),
    Test("A4", "Changed session token", "Uses a changed token and one of an ended session.", "Both are refused with 401", forged_token),
    Test("B1", "Private incident", "Other organizations open and change a private incident.", "Only the owner can read it. Others get 404", isolation),
    Test("B2", "Evidence outside the case", "People who are not assigned open an evidence record.", "Only the assigned investigator can read it", evidence_isolation),
    Test("B3", "Search", "Searches for a private incident as its owner and as another organization.", "Only the owner finds it", search_isolation),
    Test("C1", "Valid report", "Reports an incident over the API and compares every field.", "It is saved unchanged, and its indicator is found", create_incident),
    Test("C2", "Faulty reports", "Sends five reports with one mistake each.", "All are refused with 422", bad_incidents),
    Test("D1", "Valid and invalid indicators", "Checks addresses, domains, links, senders and hashes.", "Valid ones get one spelling, invalid ones are refused", indicator_rules),
    Test("D2", "Same indicator, two spellings", "Reads a text with an unclickable and a normal link.", "Both spellings become one indicator", indicator_merge),
    Test("E1", "Shared indicator", "Two organizations report the same domain.", "The incidents are linked, and the domain is the reason", from_demo(demo_tests.test_correlation)),
    Test("E2", "Nothing in common", "Creates two reports about different things.", "They are not linked", not_related),
    Test("F1", "Upload", "Uploads a log file whose name contains a path.", "It is stored encrypted, and the path is removed", upload),
    Test("F2", "Unsuitable files", "Offers a hidden program, a false PDF, an unknown type, an empty and a too large file.", "All five are refused", bad_files),
    Test("G1", "Published hash", "Hashes “abc” and compares with the value published by NIST.", "The hashes are equal", known_hash),
    Test("G2", "Original and one changed bit", "Registers a file, then changes one bit in a copy.", "The original passes, the copy fails", from_demo(demo_tests.test_integrity, needs_ledger=True)),
    Test("H1", "Three kinds of change", "Changes a byte, adds a line and replaces a number in copies.", "Every change is detected, and the original stays the same", tampering),
    Test("I1", "New record on the blockchain", "Registers a hash and waits for the confirmed transaction.", "The record gets a transaction and a block", on_chain),
    Test("I2", "Reading the contract", "Asks the smart contract for the newest evidence hash.", "It equals the hash in the database", chain_reads_back),
    Test("J1", "Hand-over", "Submits, transfers and verifies a file, then changes an event in memory.", "All events are signed and in order, and the change is noticed", from_demo(demo_tests.test_custody, needs_ledger=True)),
    Test("J2", "All stored histories", "Checks the custody history of the newest 60 evidence files.", "No history was changed", all_custody),
    Test("K1", "Life of a case", "Opens a case, adds a note and closes it.", "Closing needs a conclusion, and a closed case is locked", investigation),
    Test("L1", "Response plan", "Creates an incident, assigns its tasks and finishes them.", "A plan is made and progress reaches 100%", from_demo(demo_tests.test_response)),
    Test("M1", "Import report", "Reads a sample file with known mistakes.", "Exactly the known mistakes are reported", import_report),
    Test("M2", "Unusable files", "Offers broken JSON, another type, a binary and an empty file.", "All are refused with an explanation", bad_imports),
    Test("M3", "Labels and unknown columns", "Reads a file in the CIC-IDS2017 layout.", "The label is correct, unknown columns are not used, and normal traffic is left out", import_label),
    Test("N1", "Answers of the API", "Opens the main addresses and measures the time.", "All answer 200 within 5 seconds", reliability),
    Test("N2", "Error answers", "Sends faulty requests.", "Clear answers without internal details", clean_errors),
    Test("N3", "Data quality", "Checks every dataset with the data quality rules.", "All rules pass", data_quality),
)}


# --- Running ---

def environment(session: Session) -> dict:
    ledger, ai = get_ledger(), providers.describe()
    try:
        online = ledger.status(session)["online"]
    except LedgerUnavailable:
        online = False
    return {"mode": "DEMO", "database": session.get_bind().dialect.name, "ledger": ledger.label, "is_blockchain": ledger.is_blockchain, "ledger_online": online, "ai": ai["label"], "uses_ai": ai["uses_ai"]}


def start(session: Session, user: User, categories: list[str]) -> TestRun:
    planned = [code for code in TESTS if not categories or code[0] in categories]
    run = TestRun(number=next_number(session, TestRun), planned=planned, results=[], environment=environment(session), user_id=user.id)
    session.add(run)
    demo_tests.remove_old(session)
    session.commit()
    session.refresh(run)
    return run


def execute(code: str, user_id: uuid.UUID) -> dict:
    """Runs one test. No database session may be open in the caller."""
    test, kit, error = TESTS[code], Kit(user_id), ""
    began, started = now(), time.perf_counter()
    try:
        actual, status = test.run(kit), "PASS"
    except NotPossible as reason:
        actual, status = str(reason), reason.status
    except Failed as problem:
        actual, status, error = str(problem), "FAIL", str(problem)
    except LedgerUnavailable as problem:
        actual, status = str(problem), "PENDING"
    except HTTPException as problem:
        actual, status, error = "The test stopped", "FAIL", f"{problem.status_code}: {problem.detail}"
    except Exception as problem:
        actual, status, error = "The test stopped", "FAIL", f"{type(problem).__name__}: {str(problem)[:300]}"
    finally:
        kit.close()
    return {"code": code, "category": CATEGORIES[code[0]], "name": test.name, "about": test.about, "expected": test.expected, "actual": actual, "status": status, "error": error,
            "duration_ms": round((time.perf_counter() - started) * 1000), "at": began.isoformat()}


def out(run: TestRun) -> dict:
    totals = {status: sum(r["status"] == status for r in run.results) for status in ("PASS", "FAIL", "SKIPPED", "PENDING")}
    return {"id": run.id, "reference": run.reference, "planned": len(run.planned), "results": run.results, "totals": totals, "environment": run.environment, "user": run.user.full_name,
            "created_at": run.created_at, "finished_at": run.finished_at, "next": next((c for c in run.planned if c not in {r["code"] for r in run.results}), None)}


def catalogue() -> list[dict]:
    return [{"code": t.code, "category": t.code[0], "name": t.name, "about": t.about, "expected": t.expected} for t in TESTS.values()]
