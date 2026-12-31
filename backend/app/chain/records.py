"""What can be registered on the blockchain: how it is hashed, who may do it, and how it is read back.

Only hashes, random-looking keys and wallet addresses leave the platform. Hashes of readable content include a secret
random value, because without it anybody could test guesses against the public hash.
"""

import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import UTC

from eth_utils import to_checksum_address
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..access import can_edit
from ..ledger import LedgerUnavailable
from ..models import ChainEntry, ChainTransaction, CustodyEvent, Evidence, Incident, InvestigationIncident, SharedIntel, User
from ..permissions import can
from ..services import custody
from . import contracts
from .contracts import CUSTODY, EVIDENCE, INCIDENT, INTEL

CUSTODY_TYPES = ("Registered", "Accessed", "Transferred", "Reviewed", "Verified", "Status updated")
TYPE_OF_ACTION = {
    "wallet_registered": 0, "accessed": 1, "transfer_requested": 2, "transfer_accepted": 2, "transfer_rejected": 2,
    "transfer_cancelled": 2, "examined": 3, "verified": 4, "verification_failed": 4, "investigation_closed": 5, "investigation_reopened": 5,
}
SHARING_TYPES = ("Shared", "Access ended")
EVENTS = {
    "evidence": ("EvidenceRegistered",), "custody": ("CustodyEventRecorded",), "incident": ("IncidentRegistered", "IncidentUpdated"),
    "intel": ("ThreatReportRegistered",), "intel_sharing": ("ReportSharingRecorded",),
}
MAX_EVENTS = 50


@dataclass
class Item:
    """One record of a transaction."""

    subject_id: object
    key: bytes
    content_hash: str
    version: int = 1
    snapshot: dict | None = None


@dataclass
class Plan:
    """A transaction that somebody may sign."""

    kind: str
    role: str
    contract: str
    method: str
    args: tuple
    items: list[Item]
    label: str
    link: str


def digest(snapshot: dict) -> str:
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def without_salt(snapshot: dict) -> dict:
    return {k: v for k, v in snapshot.items() if k != "salt"}


def salted(content: dict) -> dict:
    return content | {"salt": secrets.token_hex(32)}


def when(value) -> str | None:
    return value and value.astimezone(UTC).isoformat(timespec="microseconds")


# --- Evidence ---


def may_register(evidence: Evidence, user: User) -> bool:
    return can(user.role, "chain.evidence") and user.id in (evidence.uploader_id, evidence.custodian_id) and evidence.origin != "test"


def plan_evidence(session: Session, evidence: Evidence, user: User) -> Plan:
    if not may_register(evidence, user):
        raise HTTPException(403, "Only the investigator who added the evidence, or who holds it now, can register it")
    key = custody.evidence_key(evidence.id)
    return Plan("evidence", "evidence", EVIDENCE, "registerEvidence", (key, bytes.fromhex(evidence.sha256)),
                [Item(evidence.id, key, evidence.sha256)], evidence.reference, f"/app/evidence/{evidence.id}")


# --- Chain of custody ---


def signable(event: CustodyEvent, user: User) -> bool:
    """People sign what they did themselves. Nobody can sign for somebody else."""
    return event.user_id == user.id and event.action in TYPE_OF_ACTION and can(user.role, "chain.custody")


def plan_custody(session: Session, evidence: Evidence, user: User, event_ids: list | None) -> Plan:
    events = custody.load(session, evidence.id)
    if custody.check(session, evidence.id, events)["status"] == "tampered":
        raise HTTPException(409, "This history was changed after it was recorded, so it cannot be signed")
    taken = set(session.scalars(select(ChainEntry.subject_id).where(ChainEntry.kind == "custody", ChainEntry.active, ChainEntry.subject_id.in_([e.id for e in events]))))
    chosen = [e for e in events if (event_ids is None or e.id in event_ids) and signable(e, user) and e.id not in taken][:MAX_EVENTS]
    if not chosen or (event_ids is not None and len(chosen) != len(set(event_ids))):
        raise HTTPException(409, "There is nothing here that you still have to sign. You can only sign events that you did yourself, once")
    key = custody.evidence_key(evidence.id)
    types, hashes = [TYPE_OF_ACTION[e.action] for e in chosen], [bytes.fromhex(e.event_hash) for e in chosen]
    method, args = ("recordCustodyEvent", (key, types[0], hashes[0])) if len(chosen) == 1 else ("recordCustodyEvents", (key, types, hashes))
    numbers = f"event {chosen[0].number}" if len(chosen) == 1 else f"{len(chosen)} events"
    return Plan("custody", "custody", CUSTODY, method, args, [Item(e.id, key, e.event_hash) for e in chosen],
                f"{evidence.reference}, {numbers}", f"/app/evidence/{evidence.id}")


# --- Incidents ---


INCIDENT_FIELDS = {
    "title": "Title", "description": "Description", "category": "Category", "severity": "Severity", "status": "Status",
    "visibility": "Visibility", "place": "Place", "occurred_at": "Time", "assignee_id": "Assigned person",
    "indicators": "Indicators", "evidence": "Linked evidence",
}


def linked_evidence(session: Session, incident: Incident) -> list[Evidence]:
    query = select(Evidence).join(InvestigationIncident, InvestigationIncident.investigation_id == Evidence.investigation_id)
    return list(session.scalars(query.where(InvestigationIncident.incident_id == incident.id).order_by(Evidence.number)).unique())


def incident_content(session: Session, incident: Incident) -> dict:
    return {
        "record": "incident", "id": str(incident.id), "reference": incident.reference, "organization_id": str(incident.org_id),
        "reporter_id": str(incident.reporter_id), "created_at": when(incident.created_at), "title": incident.title,
        "description": incident.description, "category": incident.category, "severity": incident.severity, "status": incident.status,
        "visibility": incident.visibility, "place": [incident.state, incident.city], "occurred_at": when(incident.occurred_at),
        "assignee_id": incident.assignee_id and str(incident.assignee_id),
        "indicators": sorted([i.type, i.value] for i in incident.indicators),
        "evidence": [[str(e.id), e.sha256] for e in linked_evidence(session, incident)],
    }


def confirmed(session: Session, kind: str, subject_id) -> list[ChainEntry]:
    query = select(ChainEntry).join(ChainTransaction).where(
        ChainEntry.kind == kind, ChainEntry.subject_id == subject_id, ChainTransaction.status == "confirmed")
    return list(session.scalars(query.order_by(ChainEntry.version)).unique())


def changed_fields(content: dict, entry: ChainEntry) -> list[str]:
    old = without_salt(entry.snapshot or {})
    return [label for name, label in INCIDENT_FIELDS.items() if old.get(name) != content.get(name)]


def plan_incident(session: Session, incident: Incident, user: User) -> Plan:
    if not can_edit(user, incident) or not can(user.role, "chain.incident"):
        raise HTTPException(403, "Only the reporting organization or an investigator can register this incident")
    if incident.origin == "test":
        raise HTTPException(409, "Records of the testing centre are not registered")
    key, content = custody.evidence_key(incident.id), incident_content(session, incident)
    count, known = len(contracts.read(session, INCIDENT, "getIncidentHistory", key)), confirmed(session, "incident", incident.id)
    if known and known[-1].version == count and without_salt(known[-1].snapshot) == content:
        raise HTTPException(409, f"Nothing changed since version {count} was recorded")
    snapshot = salted(content)
    sha256 = digest(snapshot)
    return Plan("incident", "incident", INCIDENT, "recordIncidentUpdate" if count else "registerIncident", (key, bytes.fromhex(sha256)),
                [Item(incident.id, key, sha256, count + 1, snapshot)], f"{incident.reference}, version {count + 1}", f"/app/incidents/{incident.id}")


# --- Threat intelligence ---


def intel_content(intel: SharedIntel) -> dict:
    return {
        "record": "threat_report", "id": str(intel.id), "organization_id": str(intel.org_id), "author_id": str(intel.user_id),
        "created_at": when(intel.created_at), "title": intel.title, "summary": intel.summary, "category": intel.category,
        "severity": intel.severity, "tlp": intel.tlp, "indicators": intel.indicators,
    }


def sharing_events(intel: SharedIntel) -> list[dict]:
    """Who got access and when it ended, each with a stable name. The names of the recipients stay in the database."""
    names = [r.org.name for r in intel.recipients]
    events = [{"subject_id": intel.id, "version": 1, "type": 0, "at": intel.created_at,
               "text": f"Shared with {', '.join(names) if intel.scope == 'selected' else 'all organizations'}",
               "content": {"scope": intel.scope, "recipients": sorted(str(r.org_id) for r in intel.recipients)}}]
    for r in intel.recipients:
        if r.revoked_at:
            subject = hashlib.sha256(intel.id.bytes + r.org_id.bytes).digest()[:16]
            events.append({"subject_id": type(intel.id)(bytes=subject), "version": 2, "type": 1, "at": r.revoked_at,
                           "text": f"Access of {r.org.name} ended", "content": {"recipient": str(r.org_id)}})
    if intel.revoked_at:
        events.append({"subject_id": intel.id, "version": 2, "type": 1, "at": intel.revoked_at, "text": "Access ended for everyone", "content": {"recipient": "all"}})
    return events


def _own_report(intel: SharedIntel, user: User) -> None:
    if intel.org_id != user.org_id or not can(user.role, "chain.intel"):
        raise HTTPException(403, "Only the organization that shared this report can register it")
    if intel.origin == "test":
        raise HTTPException(409, "Records of the testing centre are not registered")


def plan_intel(session: Session, intel: SharedIntel, user: User) -> Plan:
    _own_report(intel, user)
    key, snapshot = custody.evidence_key(intel.id), salted(intel_content(intel))
    sha256 = digest(snapshot)
    return Plan("intel", "intel", INTEL, "registerThreatReport", (key, bytes.fromhex(sha256)),
                [Item(intel.id, key, sha256, 1, snapshot)], report_name(intel), f"/app/sharing?open={intel.id}")


def report_name(intel: SharedIntel) -> str:
    return f"Threat report {str(intel.id)[:8]}"


def plan_sharing(session: Session, intel: SharedIntel, user: User, subject_id, version: int) -> Plan:
    _own_report(intel, user)
    event = next((e for e in sharing_events(intel) if e["subject_id"] == subject_id and e["version"] == version), None)
    if event is None:
        raise HTTPException(404, "This sharing event does not exist")
    snapshot = salted({"record": "sharing", "report_id": str(intel.id), "type": SHARING_TYPES[event["type"]], "at": when(event["at"])} | event["content"])
    key, sha256 = custody.evidence_key(intel.id), digest(snapshot)
    return Plan("intel_sharing", "intel", INTEL, "recordSharingEvent", (key, event["type"], bytes.fromhex(sha256)),
                [Item(subject_id, key, sha256, version, snapshot)], f"{report_name(intel)}: {SHARING_TYPES[event['type']].lower()}", f"/app/sharing?open={intel.id}")


# --- Reading back ---


def on_chain(session: Session, tx: ChainTransaction, entry: ChainEntry) -> bool:
    """Asks the contract itself whether it holds exactly this record from exactly this wallet."""
    key, content = bytes.fromhex(entry.chain_key), bytes.fromhex(entry.content_hash)
    match tx.kind:
        case "evidence" | "intel":
            method = "getEvidence" if tx.kind == "evidence" else "getThreatReport"
            found = [contracts.read(session, tx.contract_name, method, key)]
        case "custody":
            found = [e for e in contracts.read(session, CUSTODY, "getCustodyHistory", key) if e[0] == content]
        case "incident":
            found = contracts.read(session, INCIDENT, "getIncidentHistory", key)[entry.version - 1 : entry.version]
        case _:
            found = [e for e in contracts.read(session, INTEL, "getSharingHistory", key) if e[0] == content]
    return any(r[0] == content and to_checksum_address(r[1]) == tx.sender and r[2] for r in found)


def has_event(logs: list[dict], tx: ChainTransaction, entry: ChainEntry) -> bool:
    """Whether the contract reported this record: right contract, right event, right item, right wallet and right hash."""
    interface = contracts.interface(tx.contract_name)
    names = {interface.topic(name) for name in EVENTS[tx.kind]}
    wallet = "0x" + tx.sender[2:].lower().rjust(64, "0")
    return any(
        log["address"].lower() == tx.contract.lower() and log["topics"][0] in names and log["topics"][1] == "0x" + entry.chain_key
        and wallet in log["topics"][2:] and entry.content_hash in "".join(log["topics"][2:]) + log["data"]
        for log in logs if len(log["topics"]) > 2
    )


def safely(function) -> dict:
    """A page stays usable while the blockchain is away. It says so instead of guessing."""
    try:
        return {"available": True, "problem": None} | function()
    except LedgerUnavailable as error:
        return {"available": False, "problem": str(error), "status": "error"}
