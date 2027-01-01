"""Creates datasets through the platform's own services, counts them, exports them and removes them again."""

import csv
import io
import json
import secrets
import threading
import uuid
import zipfile
from collections import defaultdict
from contextlib import contextmanager
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from .. import crypto
from ..access import visible_evidence, visible_incidents, visible_investigations
from ..audit import audit, next_number
from ..geo import NOT_STATED
from ..models import (
    Campaign, CustodyEvent, CustodyTransfer, Dataset, DatasetIndicator, DatasetRecord, Evidence, ForensicReport, Incident, IncidentIndicator, Indicator,
    IntelRecipient, Investigation, InvestigationMember, InvestigationNote, LabCopy, Notification, Organization, ResponseTask, RoomMember, TestRun, User, now,
)
from ..permissions import can
from ..security import hash_password
from ..services import correlation, early_warning, evidence, incidents, risk
from . import MARKER, ORIGIN, SYNTHETIC, content, quality

_job = threading.Lock()


@contextmanager
def one_job():
    """Generating is the heaviest thing this computer does here, so only one job runs at a time."""
    if not _job.acquire(blocking=False):
        raise HTTPException(409, "Another Data Lab job is still running. Wait until it is finished")
    try:
        yield
    finally:
        _job.release()


def start(session: Session, user: User, name: str, kind: str, label: str, **values) -> Dataset:
    dataset = Dataset(number=next_number(session, Dataset), name=name, kind=kind, label=label, created_by_id=user.id, created_by=user.full_name, **values)
    session.add(dataset)
    session.flush()
    return dataset


def service_account(session: Session, org: Organization, number: int, index: int, password_hash: str, title: str) -> User:
    """Reports need a reporter. This account belongs to the generated organization, is switched off and can never sign in."""
    user_id = uuid.uuid4()
    public_key, signing_key = crypto.new_signing_key(str(user_id))
    account = User(id=user_id, email=f"desk-{number}-{index}@synthetic.invalid", full_name=f"Security desk {org.name}"[:100], title=title, role="org_officer", org=org,
                   password_hash=password_hash, public_key=public_key, signing_key=signing_key, active=False, is_demo=True, onboarded=True)
    session.add(account)
    return account


def add_org(session: Session, dataset: Dataset, name: str, kind: str, state: str, city: str, profile: dict) -> Organization:
    slug = "".join(c if c.isalnum() else "-" for c in name.lower())[:40].strip("-")
    org = Organization(name=name[:120], kind=kind, state=state, city=city, contact_email=f"security@{slug}.example", is_demo=True, profile=profile, dataset_id=dataset.id)
    session.add(org)
    session.flush()
    return org


def demo_staff(session: Session, role: str) -> list[User]:
    found = list(session.scalars(select(User).where(User.role == role, User.active, User.is_demo).order_by(User.created_at)))
    if not found:
        raise HTTPException(409, f"This needs a demo account with the role {role.replace('_', ' ')}. Reset the demo data first")
    return found


def describe_indicators(session: Session, dataset: Dataset, made: list[Incident], source: str, unverified=False) -> None:
    """Records what the dataset says about each indicator. Repeated reports raise the confidence a little."""
    uses = defaultdict(list)
    for incident in made:
        for indicator in incident.indicators:
            uses[indicator.id].append(incident)
    for incident in made:
        for indicator in incident.indicators:
            group = uses[indicator.id]
            confidence = 50 if unverified else min(95, content.CONFIDENCE[indicator.type] + 5 * (len(group) - 1))
            note = f"Listed in {source}. Not checked by this platform, and never opened." if unverified else content.EXPLAIN.get(indicator.type, "Named in the report.")
            if len(group) > 1:
                note += f" {len(group)} incidents of this dataset name it."
            session.add(DatasetIndicator(
                dataset_id=dataset.id, incident_id=incident.id, indicator_id=indicator.id, category=incident.category, severity=incident.severity, confidence=confidence,
                source=source[:200], explanation=note, first_seen=min(i.occurred_at for i in group), last_seen=max(i.occurred_at for i in group)))
    session.flush()


def finish(session: Session, dataset: Dataset, user: User, action: str) -> Dataset:
    dataset.status = "ready"
    session.flush()
    dataset.quality = quality.check(session, dataset)
    numbers = counts(session, dataset.id)
    audit(session, user, action, dataset.reference, f"{dataset.label}: {numbers['incidents']} incidents, {numbers['evidence']} evidence files, {numbers['records']} imported rows", entity=dataset)
    session.commit()
    return dataset


def build(session: Session, user: User, dataset: Dataset, plan: dict) -> Dataset:
    """Evidence is saved in steps of its own, so a failure half way removes what was already made."""
    dataset_id = dataset.id
    try:
        _build(session, user, dataset, plan)
        return finish(session, dataset, user, "datalab.generate")
    except BaseException:
        session.rollback()
        if left := session.get(Dataset, dataset_id):
            remove(session, left)
            session.commit()
        raise


def _build(session: Session, user: User, dataset: Dataset, plan: dict) -> None:
    police = demo_staff(session, "police")
    lead = user if user.role == "police" else police[0]
    password = hash_password(secrets.token_hex(24))  # random and thrown away
    orgs, desks = {}, {}
    for index, item in enumerate(plan["orgs"]):
        org = add_org(session, dataset, f"{item['name']} (Synthetic {dataset.number})", item["kind"], item["state"], item["city"], item["profile"])
        orgs[item["key"]], desks[item["key"]] = org, service_account(session, org, dataset.number, index, password, item["profile"]["contact_role"])
    session.flush()
    campaign = None
    if plan["campaign"]:
        name, text = plan["campaign"]
        campaign = Campaign(name=f"{name} (Synthetic {dataset.number})", description=text)
        session.add(campaign)
    made: dict[str, Incident] = {}
    for item in plan["incidents"]:
        org, desk = orgs[item["org"]], desks[item["org"]]
        incident = incidents.create(session, desk, {
            "title": item["title"], "description": f"{item['description']}\n\n[Synthetic record. This never happened.]", "category": item["category"], "severity": item["severity"],
            "state": org.state, "city": org.city, "visibility": "investigators", "occurred_at": item["occurred_at"], "created_at": item["created_at"], "status": item["status"],
            "dataset_id": dataset.id,
        }, origin="synthetic", quiet=True, link=False)
        if item["status"] != "open":
            incident.assignee = police[len(made) % len(police)]
            incidents.add_event(incident, lead, f"Assigned to {incident.assignee.full_name}", at=item["created_at"] + timedelta(minutes=5))
        if item["status"] == "resolved":
            incident.resolved_at = min(item["created_at"] + item["resolved_after"], now())
        made[item["key"]] = incident
    everything = list(made.values())
    for incident in everything:
        incident.campaign = campaign
        done = {"open": 0, "investigating": 0.3, "contained": 0.6, "resolved": 1}[incident.status]
        tasks = list(session.scalars(select(ResponseTask).where(ResponseTask.incident_id == incident.id)))
        for index, task in enumerate(tasks):
            if index < round(len(tasks) * done):
                task.status, task.completed_by, task.completed_at = "done", incident.assignee, min(incident.created_at + timedelta(hours=1, minutes=20 * index), now())
            elif index < round(len(tasks) * done) + 2 and incident.assignee:
                task.assignee = incident.assignee
    correlation.refresh_many(session, everything)
    describe_indicators(session, dataset, everything, f"{dataset.reference} (generated)")
    session.commit()

    forensic, legal = demo_staff(session, "forensic"), demo_staff(session, "legal")
    for item in plan["investigations"]:
        members = [lead, forensic[0], legal[0]]
        case = Investigation(number=next_number(session, Investigation), title=item["title"], summary=item["summary"], lead=lead, status="active", origin="synthetic",
                             dataset_id=dataset.id, members=[InvestigationMember(user=m) for m in members])
        session.add(case)
        session.flush()
        evidence.log_activity(session, case, lead, f"Opened by the Data Lab for {dataset.reference}")
        for key in item["incidents"]:
            case.incidents.append(made[key])
            incidents.add_event(made[key], lead, f"Linked to investigation {case.reference}")
        if item["note"]:
            session.add(InvestigationNote(investigation_id=case.id, user=lead, kind="observation", text=item["note"]))
        audit(session, user, "investigation.create", case.reference, f"{case.title} ({dataset.reference})", entity=case)
        session.commit()
        first = None
        for (name, data, about), happened in item["files"]:
            saved = evidence.create(session, lead, case, io.BytesIO(data), len(data), name, about, f"{SYNTHETIC}: {dataset.reference}",
                                    min(happened + timedelta(hours=2), now()), origin="synthetic", dataset_id=dataset.id)
            first = first or saved
        if first and item["transfer"]:
            transfer = evidence.request_transfer(session, first, lead, forensic[0].id, "Examination in the laboratory")
            evidence.decide_transfer(session, transfer, forensic[0], "accepted")
    early_warning.run(session, notify=False)


# --- Counting and showing ---

def _count(session: Session, model, *conditions) -> int:
    return session.scalar(select(func.count()).select_from(model).where(*conditions)) or 0


def counts(session: Session, dataset_id=None) -> dict:
    """Counted from the records themselves. Without an id: everything that belongs to any dataset."""
    def mine(column):
        return column == dataset_id if dataset_id else column.is_not(None)

    items = select(Evidence.id).where(mine(Evidence.dataset_id))
    links = select(func.count(DatasetIndicator.indicator_id.distinct()))
    return {
        "organizations": _count(session, Organization, mine(Organization.dataset_id)), "incidents": _count(session, Incident, mine(Incident.dataset_id)),
        "indicators": session.scalar(links.where(mine(DatasetIndicator.dataset_id))) or 0, "evidence": _count(session, Evidence, mine(Evidence.dataset_id)),
        "investigations": _count(session, Investigation, mine(Investigation.dataset_id)), "custody_events": _count(session, CustodyEvent, CustodyEvent.evidence_id.in_(items)),
        "records": _count(session, DatasetRecord, mine(DatasetRecord.dataset_id)),
    }


def summary(session: Session, dataset: Dataset) -> dict:
    return {
        "id": dataset.id, "reference": dataset.reference, "name": dataset.name, "kind": dataset.kind, "label": dataset.label, "status": dataset.status, "scenario": dataset.scenario,
        "seed": dataset.seed, "options": dataset.options, "source": dataset.source, "created_by": dataset.created_by, "created_at": dataset.created_at,
        "counts": counts(session, dataset.id), "quality": dataset.quality and {"passed": dataset.quality["passed"], "total": dataset.quality["total"]},
    }


def related_counts(session: Session, ids: list) -> dict:
    """How many possibly related incidents each of these has."""
    from ..models import ThreatRelationship

    found = dict.fromkeys(ids, 0)
    if ids:
        for a, b in session.execute(select(ThreatRelationship.a_id, ThreatRelationship.b_id).where(or_(ThreatRelationship.a_id.in_(ids), ThreatRelationship.b_id.in_(ids)))):
            for key in (a, b):
                if key in found:
                    found[key] += 1
    return found


def content_for(session: Session, dataset: Dataset, user: User) -> dict:
    """The records of a dataset that this person may see. The normal access rules decide, not the Data Lab."""
    shown = session.scalars(select(Incident).where(Incident.dataset_id == dataset.id, visible_incidents(user)).order_by(Incident.number)).all()
    ids = {i.id for i in shown}
    links = related_counts(session, list(ids))
    marks = [m for m in session.scalars(select(DatasetIndicator).where(DatasetIndicator.dataset_id == dataset.id)) if m.incident_id in ids]
    references = {i.id: i.reference for i in shown}
    grouped: dict = {}
    for mark in marks:
        entry = grouped.setdefault(mark.indicator_id, {
            "id": mark.indicator_id, "type": mark.indicator.type, "value": mark.indicator.value, "category": mark.category, "severity": mark.severity, "confidence": mark.confidence,
            "first_seen": mark.first_seen, "last_seen": mark.last_seen, "source": mark.source, "explanation": mark.explanation, "incidents": []})
        entry["incidents"].append({"id": mark.incident_id, "reference": references[mark.incident_id]})
    orgs = session.scalars(select(Organization).where(Organization.dataset_id == dataset.id).order_by(Organization.name)).all()
    items = session.scalars(select(Evidence).where(Evidence.dataset_id == dataset.id, visible_evidence(user)).order_by(Evidence.number)).all() if can(user.role, "evidence.view") else []
    investigations = session.scalars(select(Investigation).where(Investigation.dataset_id == dataset.id, visible_investigations(user)).order_by(Investigation.number)).all() \
        if can(user.role, "investigation.view") else []
    return {
        "organizations": [{"id": o.id, "name": o.name, "kind": o.kind, "city": o.city, "state": o.state, "created_at": o.created_at, "label": dataset.label} | (o.profile or {}) for o in orgs],
        "incidents": [{
            "id": i.id, "reference": i.reference, "title": i.title, "description": i.description, "organization": i.org.name, "category": i.category, "severity": i.severity,
            "status": i.status, "detected_at": i.occurred_at, "reported_at": i.created_at, "resolved_at": i.resolved_at, "assigned_to": i.assignee.full_name if i.assignee else None,
            "indicators": len(i.indicators), "related": links[i.id], "risk": risk.score(i.severity, i.status, len(i.indicators), links[i.id]), "label": dataset.label,
        } for i in shown],
        "indicators": sorted(grouped.values(), key=lambda g: (-len(g["incidents"]), g["type"], g["value"])),
        "investigations": [{"id": i.id, "reference": i.reference, "title": i.title, "summary": i.summary, "status": i.status, "lead": i.lead.full_name, "created_at": i.created_at} for i in investigations],
        "evidence": [{
            "id": e.id, "reference": e.reference, "filename": e.filename, "kind": e.kind, "size": e.size, "sha256": e.sha256, "status": e.status, "custodian": e.custodian.full_name,
            "collected_at": e.collected_at, "ledger": {"mode": e.ledger_mode, "tx": e.ledger_tx, "block": e.ledger_block}, "label": dataset.label} for e in items],
    }


def records(session: Session, dataset: Dataset, limit: int) -> list[dict]:
    query = select(DatasetRecord).where(DatasetRecord.dataset_id == dataset.id).order_by(DatasetRecord.row)
    return [{"row": r.row, "data": r.data, "mapped": r.mapped} for r in session.scalars(query.limit(limit))]


# --- Export ---

def safe_cell(value) -> str:
    """A leading = + - @ would run as a formula in a spreadsheet."""
    if isinstance(value, dict | list):
        value = json.dumps(value, default=str, ensure_ascii=False)
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def table(rows: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    if rows:
        writer.writerow(rows[0])
        writer.writerows([safe_cell(v) for v in row.values()] for row in rows)
    return "\ufeff" + buffer.getvalue()


def export(session: Session, dataset: Dataset, user: User, form: str) -> tuple[bytes, str, str]:
    """Returns content, type and file name. Evidence files themselves are not included, only their hashes."""
    parts = content_for(session, dataset, user)
    head = {
        "format": "sentinel-dataset", "version": 1, "label": dataset.label, "notice": MARKER if dataset.label == SYNTHETIC else "Records from an external source. They do not describe attacks on any organization here.",
        "dataset": {"reference": dataset.reference, "name": dataset.name, "kind": dataset.kind, "scenario": dataset.scenario, "seed": dataset.seed, "options": dataset.options,
                    "source": dataset.source, "created_at": dataset.created_at},
    }
    imported = records(session, dataset, 5000)
    audit(session, user, "datalab.export", dataset.reference, form, entity=dataset)
    if form == "json":
        body = json.dumps(head | parts | {"records": [r["data"] for r in imported]}, default=str, ensure_ascii=False, indent=2)
        return body.encode(), "application/json", f"{dataset.reference}.json"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", f"{dataset.reference}: {dataset.name}\nLabel: {dataset.label}\n{head['notice']}\nSource: {json.dumps(dataset.source, default=str) if dataset.source else 'generated'}\n")
        for name, rows in (parts | {"records": [r["data"] | {"data_label": dataset.label} for r in imported]}).items():
            if rows:
                archive.writestr(f"{name}.csv", table(rows))
    return buffer.getvalue(), "application/zip", f"{dataset.reference}-csv.zip"


# --- Removing ---

def blockers(session: Session, dataset: Dataset) -> list[str]:
    """Things people added themselves. They are never deleted together with a dataset."""
    cases = select(Investigation.id).where(Investigation.dataset_id == dataset.id)
    orgs = select(Organization.id).where(Organization.dataset_id == dataset.id)
    own = or_(Evidence.dataset_id.is_(None), Evidence.dataset_id != dataset.id)
    found = [f"evidence {e.reference} ({e.filename}) was added by {e.uploader.full_name}" for e in session.scalars(select(Evidence).where(Evidence.investigation_id.in_(cases), own))]
    found += [f"account {u.email} belongs to one of its organizations" for u in session.scalars(select(User).where(User.org_id.in_(orgs), User.active))]
    return found


def remove(session: Session, dataset: Dataset) -> dict:
    """Deletes exactly the records of this dataset. Hashes on the ledger stay: a blockchain cannot forget."""
    key, removed = dataset.id, counts(session, dataset.id)
    items = list(session.scalars(select(Evidence.id).where(Evidence.dataset_id == key)))
    copies = list(session.scalars(select(LabCopy.id).where(LabCopy.evidence_id.in_(items)))) if items else []
    cases = list(session.scalars(select(Investigation.id).where(Investigation.dataset_id == key)))
    made = list(session.scalars(select(Incident.id).where(Incident.dataset_id == key)))
    orgs = list(session.scalars(select(Organization.id).where(Organization.dataset_id == key)))
    campaigns = list(session.scalars(select(Incident.campaign_id).where(Incident.dataset_id == key, Incident.campaign_id.is_not(None)).distinct()))
    indicators = list(session.scalars(select(DatasetIndicator.indicator_id).where(DatasetIndicator.dataset_id == key).distinct()))
    links = [f"/app/incidents/{i}" for i in made] + [f"/app/investigations/{i}" for i in cases] + [f"/app/evidence/{i}" for i in items]
    session.execute(delete(ForensicReport).where(or_(ForensicReport.evidence_id.in_(items), ForensicReport.investigation_id.in_(cases))))
    session.execute(delete(CustodyTransfer).where(CustodyTransfer.evidence_id.in_(items)))
    session.execute(delete(Evidence).where(Evidence.id.in_(items)))
    session.execute(delete(Investigation).where(Investigation.id.in_(cases)))
    session.execute(delete(DatasetRecord).where(DatasetRecord.dataset_id == key))
    session.execute(delete(Incident).where(Incident.id.in_(made)))
    session.execute(delete(Campaign).where(Campaign.id.in_(campaigns), Campaign.id.not_in(select(Incident.campaign_id).where(Incident.campaign_id.is_not(None)))))
    session.execute(delete(Indicator).where(Indicator.id.in_(indicators), Indicator.id.not_in(select(IncidentIndicator.indicator_id))))
    session.execute(delete(RoomMember).where(RoomMember.org_id.in_(orgs)))
    session.execute(delete(IntelRecipient).where(IntelRecipient.org_id.in_(orgs)))
    session.execute(update(ResponseTask).where(ResponseTask.org_id.in_(orgs)).values(org_id=None))
    session.execute(delete(Notification).where(Notification.link.in_(links)))
    session.execute(delete(User).where(User.org_id.in_(orgs)))
    session.execute(delete(Organization).where(Organization.id.in_(orgs)))
    session.execute(delete(Dataset).where(Dataset.id == key))
    session.expire_all()
    early_warning.run(session, notify=False)
    session.commit()
    for item in [*items, *copies]:  # only after the database agreed
        crypto.discard(str(item))
    return removed


def reset(session: Session, user: User, ids: list[uuid.UUID]) -> list[dict]:
    chosen = list(session.scalars(select(Dataset).where(Dataset.id.in_(ids)).order_by(Dataset.number.desc())))
    if len(chosen) != len(set(ids)):
        raise HTTPException(404, "One of the selected datasets no longer exists")
    kept = [f"{d.reference}: {problem}" for d in chosen for problem in blockers(session, d)]
    if kept:
        raise HTTPException(409, f"Nothing was deleted. {'; '.join(kept[:3])}. Move or remove that first")
    result = []
    for dataset in chosen:
        dataset_id, reference, name = dataset.id, dataset.reference, dataset.name
        removed = remove(session, dataset)
        audit(session, user, "datalab.reset", reference, f"Removed “{name}”: {removed['incidents']} incidents, {removed['evidence']} evidence files", entity=("datasets", dataset_id))
        session.commit()
        result.append({"reference": reference, "name": name, "removed": removed})
    return result


def distribution(session: Session) -> dict:
    rows = session.execute(select(Incident.category, Incident.severity, func.count()).where(Incident.dataset_id.is_not(None)).group_by(Incident.category, Incident.severity)).all()
    by_category, by_severity = defaultdict(int), defaultdict(int)
    for category, severity, number in rows:
        by_category[category] += number
        by_severity[severity] += number
    return {"categories": [{"key": k, "count": n} for k, n in by_category.items()], "severities": [{"key": s, "count": by_severity[s]} for s in ("critical", "high", "medium", "low")]}


def import_org(session: Session, dataset: Dataset, name: str) -> tuple[Organization, User]:
    """Imported rows name no organization here, so they belong to one that stands for the dataset."""
    ending = f" (Synthetic {dataset.number})" if dataset.label == SYNTHETIC else f" ({dataset.label.replace('_', ' ').lower()} {dataset.number})"
    org = add_org(session, dataset, name[: 118 - len(ending)] + ending, "private", NOT_STATED, "", {
        "department": "Imported records", "contact_role": "None", "risk_level": "not rated", "risk_factors": ["Stands for a dataset, not for a real organization"]})
    desk = service_account(session, org, dataset.number, 0, hash_password(secrets.token_hex(24)), "Data Lab import")
    session.flush()
    return org, desk


def label_origin(dataset: Dataset) -> str:
    return ORIGIN[dataset.label]


def finished_runs(session: Session) -> int:
    return _count(session, TestRun, TestRun.finished_at.is_not(None))
