"""The six checks of the Demo & Testing Centre. They run the platform's real code on synthetic records."""

import hashlib
import io
import time
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import crypto
from ..ai import providers
from ..ledger import get_ledger
from ..models import (
    CustodyTransfer, DemoRun, Evidence, ForensicReport, Incident, Investigation, InvestigationMember, LabCopy, ResponseTask, User, now,
)
from ..audit import audit, next_number
from . import correlation, custody, evidence, twin
from . import incidents as incident_service

ORIGINAL = b"DEMO DATA: synthetic server log\n10:00:01 login user=test result=ok\n10:04:19 export rows=1200\n"
PHISHING = """From: Bank Support <alert@demo-netbank-kyc-verify.example>
Reply-To: collect@another-mailbox.example
Subject: URGENT: account will be blocked

Dear Customer, your account will be suspended within 24 hours.
Verify your KYC details now: hxxps://demo-netbank-kyc-verify[.]example/login/verify
(DEMO DATA: synthetic message)"""


@dataclass(frozen=True)
class Test:
    key: str
    name: str
    description: str
    input: str
    expected: str


TESTS = [
    Test("integrity", "Evidence integrity", "Register a file, change one byte in a copy, and compare the hashes.",
         "A synthetic log file, and a copy with one changed byte", "The original passes, the changed copy fails, and the original stays untouched"),
    Test("intelligence", "Threat intelligence", "Analyse a synthetic phishing email.",
         "A synthetic phishing email with one link and a mismatched reply address", "Classified as phishing with a high or critical risk, and the domain is extracted"),
    Test("correlation", "Threat correlation", "Create two incidents that share one indicator.",
         "Two synthetic incidents from different organizations, both naming the same domain", "The incidents are linked, and the shared domain is named as the reason"),
    Test("custody", "Chain of custody", "Submit, transfer and verify evidence, then check its history.",
         "A synthetic file, an investigator and a forensic expert", "Every event is recorded in order, signed, and confirmed by the ledger check"),
    Test("response", "Incident response", "Create an incident, generate its plan, then assign and finish the tasks.",
         "A synthetic ransomware incident", "A plan is generated and progress reaches 100%"),
    Test("twin", "Attack digital twin", "Run the simulated phishing attack, pause it and reset it.",
         "The simulation without defences, and again with all defences on", "Every stage plays in order, pause holds the position, reset returns to the start, and defences reduce the damage"),
]
BY_KEY = {test.key: test for test in TESTS}


class Failed(Exception):
    pass


class Run:
    def __init__(self):
        self.started, self.logs = time.perf_counter(), []

    def log(self, text: str, level="info") -> None:
        self.logs.append({"ms": round((time.perf_counter() - self.started) * 1000), "level": level, "text": text})

    def check(self, condition: bool, text: str) -> None:
        self.log(f"{'PASS' if condition else 'FAIL'}: {text}", "pass" if condition else "fail")
        if not condition:
            raise Failed(text)


def actors(session: Session, *roles: str) -> list[User]:
    found = []
    for role in roles:
        user = session.scalar(select(User).where(User.role == role, User.active, User.is_demo).order_by(User.created_at).limit(1))
        if user is None:
            raise Failed(f"This test needs the demo account for the role “{role}”. Reset the demo data first.")
        found.append(user)
    return found


def test_integrity(session: Session, user: User, run: Run) -> str:
    original = evidence.create(session, user, None, io.BytesIO(ORIGINAL), len(ORIGINAL), "integrity-test.log", "Automated test", origin="test")
    run.log(f"Registered {original.reference}: SHA-256 {original.sha256}")
    run.check(original.sha256 == hashlib.sha256(ORIGINAL).hexdigest(), "The recorded hash equals an independent calculation")
    if get_ledger().mode == "besu":
        run.log("Waiting for the blockchain to confirm the record")
        deadline = time.monotonic() + 30
        while original.ledger_mode is None and time.monotonic() < deadline:
            session.rollback()
            time.sleep(0.5)
            session.refresh(original)
    first = evidence.verify(session, original, user)
    run.check(first.result == "pass", f"The original verifies: {first.explanation}")
    content = b"".join(crypto.read(str(original.id)))
    changed = content[:40] + bytes([content[40] ^ 1]) + content[41:]
    digest = hashlib.sha256(changed).hexdigest()
    run.log(f"Changed one bit in a copy: SHA-256 {digest}")
    second = evidence.verify(session, original, user, ("integrity-test-copy.log", digest))
    run.check(second.result == "fail", f"The copy is rejected: {second.explanation}")
    run.check(crypto.hash_stored(str(original.id)) == original.sha256, "The stored original is unchanged")
    return f"Original: PASS. Changed copy: MISMATCH ({original.sha256[:12]}… vs {digest[:12]}…). Recorded on: {get_ledger().label}"


def test_intelligence(session: Session, user: User, run: Run) -> str:
    result, label, uses_ai = providers.analyze(PHISHING, "email", {})
    run.log(f"Analysed by: {label}. AI model used: {'yes' if uses_ai else 'no'}")
    for finding in result["findings"]:
        run.log(f"Signal: {finding['label']} — “{finding['evidence']}”")
    domains = [i["value"] for i in result["indicators"] if i["type"] == "domain"]
    run.check("demo-netbank-kyc-verify.example" in domains, f"Extracted domains: {', '.join(domains)}")
    run.check(result["category"] == "phishing", f"Classified as {result['category']}")
    run.check(result["risk_level"] in ("high", "critical"), f"Risk {result['risk_score']}/100 ({result['risk_level']})")
    return f"{result['category'].title()}, risk {result['risk_score']}/100, {len(result['indicators'])} indicators, by {label}"


def new_incident(session: Session, user: User, title: str, description: str, category: str) -> Incident:
    data = {"title": title, "description": description, "category": category, "severity": "high", "state": user.org.state,
            "city": user.org.city, "visibility": "investigators", "occurred_at": now()}
    return incident_service.create(session, user, data, origin="test")


def test_correlation(session: Session, user: User, run: Run) -> tuple[str, str]:
    officer, police = actors(session, "org_officer", "police")
    domain = f"shared-{now():%H%M%S%f}.example"
    first = new_incident(session, officer, "TEST: suspicious sign-in page", f"Customers received a link to {domain}. Synthetic test record.", "phishing")
    second = new_incident(session, police, "TEST: email imitating IT support", f"Staff of another organization were sent to {domain}. Synthetic test record.", "phishing")
    session.commit()
    run.log(f"{first.reference} by {officer.org.name}")
    run.log(f"{second.reference} by {police.org.name}")
    links = [link for other, link in correlation.related(session, first.id) if other.id == second.id]
    run.check(len(links) == 1, "The two incidents are linked")
    for reason in links[0].reasons:
        run.log(f"Reason: {reason['text']}" + (f" ({reason['value']})" if "value" in reason else ""))
    run.check(any(r.get("value") == domain for r in links[0].reasons), f"The shared domain {domain} is given as a reason")
    return f"Linked with strength {links[0].strength}/100 through {domain}. This does not prove the same attacker.", str(first.id)


def test_custody(session: Session, user: User, run: Run) -> str:
    police, forensic = actors(session, "police", "forensic")
    run.log(f"Acting as {police.full_name} and {forensic.full_name} (demo accounts)")
    case = Investigation(number=next_number(session, Investigation), title="TEST: custody check", lead=police, origin="test",
                         members=[InvestigationMember(user=police), InvestigationMember(user=forensic)])
    session.add(case)
    session.flush()
    item = evidence.create(session, police, case, io.BytesIO(ORIGINAL), len(ORIGINAL), "custody-test.log", "Automated test", origin="test")
    transfer = evidence.request_transfer(session, item, police, forensic.id, "Automated custody test")
    evidence.decide_transfer(session, transfer, forensic, "accepted")
    run.check(item.custodian_id == forensic.id, f"Custody moved to {forensic.full_name}")
    evidence.verify(session, item, forensic)
    events = custody.load(session, item.id)
    for event in events:
        run.log(f"{event.number}. {event.action.replace('_', ' ')} by {event.user_name}, hash {event.event_hash[:16]}…")
    actions = [e.action for e in events]
    wanted = ["submitted", "hash_generated", "integrity_registered", "transfer_requested", "transfer_accepted", "verified"]
    run.check(actions == wanted, "All six events are recorded in order")
    result = custody.check(session, item.id, events)
    run.check(result["status"] in ("intact", "waiting"), f"History check: {result['status']}")
    events[2].detail = "changed by the test, in memory only"
    broken = custody.check(session, item.id, events)
    session.expire(events[2])
    run.check(broken["status"] == "tampered", f"A changed event is noticed: {broken['problem']}")
    state = "confirms them" if result["status"] == "intact" else "is still confirming them"
    return f"{len(events)} signed events are in order, and the ledger {state}: {get_ledger().label}"


def test_response(session: Session, user: User, run: Run) -> str:
    [police] = actors(session, "police")
    incident = new_incident(session, police, "TEST: encrypted files on a workstation", "Files were encrypted and a ransom note appeared. Synthetic test record.", "ransomware")
    tasks = list(session.scalars(select(ResponseTask).where(ResponseTask.incident_id == incident.id)))
    if not tasks:
        run.log("Automatic plans are switched off, so the plan is generated now")
        incident_service.make_plan(session, incident, police)
        tasks = list(session.scalars(select(ResponseTask).where(ResponseTask.incident_id == incident.id)))
    run.check(len(tasks) >= 6, f"{incident.reference} has a plan with {len(tasks)} tasks in {len({t.phase for t in tasks})} phases")
    half = len(tasks) // 2
    for index, task in enumerate(tasks):
        task.assignee = police
        incident_service.set_task_status(session, task, police, "done")
        if index + 1 == half:
            run.log(f"Progress after {half} tasks: {incident_service.progress(tasks)['percent']}%")
    session.commit()
    final = incident_service.progress(tasks)
    run.check(final["percent"] == 100, f"Progress is {final['percent']}%")
    run.check(incident.status == "investigating", "Finishing work moved the incident from open to investigating")
    return f"{final['done']} of {final['total']} tasks finished, progress 100%"


def test_twin(session: Session, user: User, run: Run) -> str:
    steps = twin.build({})
    position = 0
    while position < 4:
        position += 1
        run.log(f"T+{steps[position - 1]['minute']} min: {steps[position - 1]['title']}")
    paused = twin.state_at(steps, position)
    run.check(twin.state_at(twin.build({}), position) == paused, "Paused: the state holds")
    for step in steps[position:]:
        run.log(f"T+{step['minute']} min: {step['title']}")
    stages = list(dict.fromkeys(s["stage"] for s in steps))
    wanted = ["attack", "compromise", "spread", "detection", "reporting", "response", "evidence", "investigation"]
    run.check(stages == wanted, "All stages played in order")
    run.check(set(twin.state_at(steps, 0).values()) == {"normal"}, "Reset: every system is back to normal")
    open_, defended = twin.outcome({}), twin.outcome(dict.fromkeys(twin.CONTROLS, True))
    run.check(defended["compromised"] < open_["compromised"], f"Systems compromised: {open_['compromised']} without defences, {defended['compromised']} with")
    return f"{len(steps)} steps played. Compromised systems: {open_['compromised']} without defences, {defended['compromised']} with all of them"


CHECKS = {"integrity": test_integrity, "intelligence": test_intelligence, "correlation": test_correlation,
          "custody": test_custody, "response": test_response, "twin": test_twin}


def remove_old(session: Session) -> None:
    """Earlier test records are removed after an hour. Case records are never touched."""
    old = now() - timedelta(hours=1)
    items = session.execute(select(Evidence.id).where(Evidence.origin == "test", Evidence.created_at < old)).scalars().all()
    copies = session.scalars(select(LabCopy.id).where(LabCopy.evidence_id.in_(items))).all() if items else []
    session.execute(delete(ForensicReport).where(ForensicReport.evidence_id.in_(items)))
    session.execute(delete(CustodyTransfer).where(CustodyTransfer.evidence_id.in_(items)))
    session.execute(delete(Evidence).where(Evidence.id.in_(items)))
    session.execute(delete(Investigation).where(Investigation.origin == "test", Investigation.created_at < old))
    session.execute(delete(Incident).where(Incident.origin == "test", Incident.created_at < old))
    session.commit()
    session.expire_all()
    for key in [*items, *copies]:
        crypto.discard(str(key))


def execute(session: Session, user: User, key: str) -> tuple[DemoRun, str | None]:
    """Returns the saved run, and an incident to show in the graph if there is one."""
    test, run, focus = BY_KEY[key], Run(), None
    remove_old(session)
    run.log(f"Started “{test.name}”")
    try:
        actual, status = CHECKS[key](session, user, run), "passed"
        if isinstance(actual, tuple):
            actual, focus = actual
    except Failed as error:
        actual, status = str(error), "failed"
    except Exception as error:
        session.rollback()
        actual, status = f"The test stopped: {getattr(error, 'detail', None) or type(error).__name__}", "error"
        run.log(actual, "fail")
    run.log(f"Finished: {status}")
    record = DemoRun(test_key=key, status=status, input=test.input, expected=test.expected, actual=actual,
                     duration_ms=round((time.perf_counter() - run.started) * 1000), logs=run.logs, user_id=user.id)
    session.add(record)
    audit(session, user, "demo.test", key, f"{status}: {actual}", entity=record)
    session.commit()
    session.refresh(record)
    return record, focus
