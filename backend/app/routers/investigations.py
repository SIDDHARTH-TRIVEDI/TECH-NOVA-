import hashlib
import json
import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import out
from ..access import get_incident, get_investigation, visible_ids, visible_investigations
from ..audit import audit, next_number
from ..crypto import sign, signature_valid
from ..db import Db
from ..deps import CurrentUser, allow, get_or_404
from ..fields import Body, Text, Title
from ..models import (
    ForensicReport, Incident, Investigation, InvestigationMember, InvestigationNote, User, now,
)
from ..permissions import ROLES, can
from ..services import correlation, custody, pdf
from ..services import incidents as incident_service
from ..services.evidence import log_activity
from ..services.system import notify

router = APIRouter(prefix="/api/investigations", tags=["Investigations"])


class InvestigationIn(BaseModel):
    title: Title
    summary: Text = ""
    incident_ids: list[uuid.UUID] = Field(default=[], max_length=50)
    member_ids: list[uuid.UUID] = Field(default=[], max_length=50)


class InvestigationPatch(BaseModel):
    title: Title | None = None
    summary: Text | None = None
    status: Literal["open", "active", "review", "closed"] | None = None
    conclusion: Text | None = None


class NoteIn(BaseModel):
    kind: Literal["note", "observation"] = "note"
    text: Body


class ReportIn(BaseModel):
    title: Title
    methodology: Body
    findings: Body
    conclusion: Body
    evidence_id: uuid.UUID | None = None


def member_candidates(session) -> list[User]:
    users = session.scalars(select(User).where(User.active).order_by(User.full_name))
    return [u for u in users if can(u.role, "investigation.view") and u.role != "admin"]


def manageable(session, user: User, investigation_id) -> Investigation:
    investigation = get_investigation(session, user, investigation_id)
    if not can(user.role, "investigation.manage"):
        raise HTTPException(403, "Only police investigators can manage an investigation")
    return investigation


def require_open(investigation: Investigation) -> None:
    if investigation.status == "closed":
        raise HTTPException(409, "The investigation is closed. Reopen it to make changes")


def link_incident(session, investigation: Investigation, incident: Incident, user: User) -> None:
    investigation.incidents.append(incident)
    log_activity(session, investigation, user, f"Linked {incident.reference}: {incident.title}")
    incident_service.add_event(incident, user, f"Linked to investigation {investigation.reference}")
    if incident.status == "open":
        incident.status = "investigating"


@router.get("")
def list_investigations(session: Db, user: allow("investigation.view")):
    query = select(Investigation).where(visible_investigations(user), Investigation.origin != "test")
    return [out.investigation(i) for i in session.scalars(query.order_by(Investigation.number.desc()))]


@router.get("/people", summary="People who can be assigned to investigations")
def people(session: Db, user: allow("investigation.manage")):
    return [out.person(u) for u in member_candidates(session)]


@router.post("", status_code=201)
def create(body: InvestigationIn, session: Db, user: allow("investigation.manage")):
    allowed = {u.id: u for u in member_candidates(session)}
    if any(i not in allowed for i in body.member_ids):
        raise HTTPException(422, "One of the selected people cannot join investigations")
    incidents = [get_incident(session, user, i) for i in dict.fromkeys(body.incident_ids)]
    investigation = Investigation(number=next_number(session, Investigation), title=body.title, summary=body.summary, lead=user,
                                  members=[InvestigationMember(user=allowed[i]) for i in {user.id, *body.member_ids}])
    session.add(investigation)
    session.flush()
    log_activity(session, investigation, user, "Opened the investigation")
    for incident in incidents:
        link_incident(session, investigation, incident, user)
    notify(session, [m.user for m in investigation.members], f"Added to investigation {investigation.reference}", investigation.title,
           f"/app/investigations/{investigation.id}", skip=user)
    audit(session, user, "investigation.create", investigation.reference, investigation.title, entity=investigation)
    session.commit()
    return out.investigation(investigation)


@router.get("/{investigation_id}")
def read(investigation_id: uuid.UUID, session: Db, user: CurrentUser):
    investigation = get_investigation(session, user, investigation_id)
    linked = {i.id for i in investigation.incidents}
    mine, suggestions = visible_ids(session, user), {}
    for incident in investigation.incidents:
        for other, link in correlation.related(session, incident.id):
            if other.id not in linked and other.id in mine:
                best = suggestions.get(other.id)
                if best is None or best["strength"] < link.strength:
                    suggestions[other.id] = {"incident": out.incident(other), "strength": link.strength,
                                             "reasons": link.reasons, "through": incident.reference}
    is_open = investigation.status != "closed"
    manage = can(user.role, "investigation.manage")
    return out.investigation(investigation) | {
        "incidents": [out.incident(i) for i in investigation.incidents],
        "suggested_incidents": sorted(suggestions.values(), key=lambda s: -s["strength"]),
        "evidence": [out.evidence(e) for e in investigation.evidence],
        "timeline": [{"id": n.id, "kind": n.kind, "text": n.text, "user": out.person(n.user), "created_at": n.created_at} for n in investigation.notes],
        "reports": [out.report(r) for r in investigation.reports if r.status == "final" or r.author_id == user.id],
        "can": {"manage": manage, "note": is_open and user.role in ("police", "forensic"),
                "upload": is_open and can(user.role, "evidence.upload"), "report": is_open and can(user.role, "report.write")},
    }


@router.patch("/{investigation_id}")
def update(investigation_id: uuid.UUID, body: InvestigationPatch, session: Db, user: allow("investigation.manage")):
    investigation = manageable(session, user, investigation_id)
    if body.status in (None, "closed"):
        require_open(investigation)
    if body.conclusion is not None:
        investigation.conclusion = body.conclusion
    for field in ("title", "summary"):
        value = getattr(body, field)
        if value is not None and value != getattr(investigation, field):
            setattr(investigation, field, value)
            log_activity(session, investigation, user, f"Changed the {field}")
    if body.status and body.status != investigation.status:
        old = investigation.status
        if body.status == "closed":
            if not investigation.conclusion.strip():
                raise HTTPException(422, "Write a conclusion before closing the investigation")
            if any(r.status == "draft" for r in investigation.reports):
                raise HTTPException(409, "A forensic report is still a draft. It must be finalized or deleted first")
        investigation.status = body.status
        investigation.closed_at = now() if body.status == "closed" else None
        log_activity(session, investigation, user, f"Changed status from {old} to {body.status}")
        for evidence in investigation.evidence:
            if body.status == "closed":
                custody.append(session, evidence, user, "investigation_closed", f"{investigation.reference} closed")
            elif old == "closed":
                custody.append(session, evidence, user, "investigation_reopened", f"{investigation.reference} reopened")
        audit(session, user, "investigation.status", investigation.reference, f"{old} → {body.status}", entity=investigation)
    session.commit()
    return out.investigation(investigation)


@router.post("/{investigation_id}/notes", status_code=201)
def add_note(investigation_id: uuid.UUID, body: NoteIn, session: Db, user: CurrentUser):
    investigation = get_investigation(session, user, investigation_id)
    require_open(investigation)
    if user.role not in ("police", "forensic"):
        raise HTTPException(403, "Your role can read this investigation but not add to it")
    session.add(InvestigationNote(investigation_id=investigation.id, user=user, kind=body.kind, text=body.text))
    session.commit()
    return {"ok": True}


@router.post("/{investigation_id}/members/{user_id}", status_code=201)
def add_member(investigation_id: uuid.UUID, user_id: uuid.UUID, session: Db, user: allow("investigation.manage")):
    investigation = manageable(session, user, investigation_id)
    require_open(investigation)
    person = next((u for u in member_candidates(session) if u.id == user_id), None)
    if person is None:
        raise HTTPException(422, "This person cannot join investigations")
    if any(m.user_id == user_id for m in investigation.members):
        raise HTTPException(409, "This person is already assigned")
    investigation.members.append(InvestigationMember(user=person))
    log_activity(session, investigation, user, f"Assigned {person.full_name} ({ROLES[person.role][0]})")
    notify(session, [person], f"Added to investigation {investigation.reference}", investigation.title, f"/app/investigations/{investigation.id}")
    audit(session, user, "investigation.assign", investigation.reference, person.full_name, entity=investigation)
    session.commit()
    return out.investigation(investigation)


@router.delete("/{investigation_id}/members/{user_id}")
def remove_member(investigation_id: uuid.UUID, user_id: uuid.UUID, session: Db, user: allow("investigation.manage")):
    investigation = manageable(session, user, investigation_id)
    require_open(investigation)
    member = next((m for m in investigation.members if m.user_id == user_id), None)
    if member is None:
        raise HTTPException(404, "This person is not assigned")
    if user_id == investigation.lead_id:
        raise HTTPException(409, "The lead investigator cannot be removed")
    if any(e.custodian_id == user_id for e in investigation.evidence):
        raise HTTPException(409, "This person holds evidence. Transfer its custody first")
    investigation.members.remove(member)
    log_activity(session, investigation, user, f"Removed {member.user.full_name}")
    audit(session, user, "investigation.unassign", investigation.reference, member.user.full_name, entity=investigation)
    session.commit()
    return out.investigation(investigation)


@router.post("/{investigation_id}/incidents/{incident_id}", status_code=201)
def add_incident(investigation_id: uuid.UUID, incident_id: uuid.UUID, session: Db, user: allow("investigation.manage")):
    investigation = manageable(session, user, investigation_id)
    require_open(investigation)
    incident = get_incident(session, user, incident_id)
    if incident in investigation.incidents:
        raise HTTPException(409, "This incident is already linked")
    link_incident(session, investigation, incident, user)
    audit(session, user, "investigation.link", investigation.reference, incident.reference, entity=investigation)
    session.commit()
    return out.investigation(investigation)


def report_hash(r: ForensicReport) -> str:
    content = [str(r.id), str(r.investigation_id), str(r.evidence_id), str(r.author_id), r.title, r.methodology, r.findings, r.conclusion]
    return hashlib.sha256(json.dumps(content).encode()).hexdigest()


@router.post("/{investigation_id}/reports", status_code=201)
def write_report(investigation_id: uuid.UUID, body: ReportIn, session: Db, user: allow("report.write")):
    investigation = get_investigation(session, user, investigation_id)
    require_open(investigation)
    evidence = next((e for e in investigation.evidence if e.id == body.evidence_id), None)
    if body.evidence_id and evidence is None:
        raise HTTPException(422, "This evidence is not part of the investigation")
    report = ForensicReport(investigation_id=investigation.id, author=user, evidence=evidence, title=body.title,
                            methodology=body.methodology, findings=body.findings, conclusion=body.conclusion, created_at=now())
    session.add(report)
    if evidence:
        custody.append(session, evidence, user, "examined", f"Examination recorded: {body.title}")
    log_activity(session, investigation, user, f"Drafted a forensic report: {body.title}")
    audit(session, user, "report.draft", investigation.reference, body.title, entity=report)
    session.commit()
    return out.report(report)


def own_draft(session, user: User, report_id) -> ForensicReport:
    report = get_or_404(session, ForensicReport, report_id, "Report")
    if report.author_id != user.id:
        raise HTTPException(404, "Report not found")
    if report.status == "final":
        raise HTTPException(409, "A signed report can no longer be changed")
    return report


@router.post("/reports/{report_id}/finalize", summary="Sign a report. It can no longer be changed")
def finalize(report_id: uuid.UUID, session: Db, user: allow("report.write")):
    report = own_draft(session, user, report_id)
    investigation = get_investigation(session, user, report.investigation_id)
    require_open(investigation)
    report.content_hash = report_hash(report)
    report.signature = sign(user.signing_key, str(user.id), report.content_hash)
    report.status, report.finalized_at = "final", now()
    log_activity(session, investigation, user, f"Signed the forensic report: {report.title}")
    notify(session, [investigation.lead], f"Forensic report signed: {investigation.reference}", report.title, f"/app/investigations/{investigation.id}", skip=user)
    audit(session, user, "report.finalize", investigation.reference, report.title, entity=report)
    session.commit()
    return out.report(report)


@router.delete("/reports/{report_id}", status_code=204)
def delete_draft(report_id: uuid.UUID, session: Db, user: allow("report.write")):
    report = own_draft(session, user, report_id)
    investigation = get_investigation(session, user, report.investigation_id)
    log_activity(session, investigation, user, f"Deleted the draft report: {report.title}")
    audit(session, user, "report.delete", investigation.reference, report.title, entity=report)
    session.delete(report)
    session.commit()


CAVEAT = (
    "A matching SHA-256 hash shows that a file is identical to the one recorded at intake. It does not show that the file was genuine "
    "when it was collected. A ledger record supports a tamper-evident history. It does not by itself make evidence admissible in court."
)


@router.post("/{investigation_id}/report.pdf", summary="Final investigation report. Generating it is recorded")
def final_report(investigation_id: uuid.UUID, session: Db, user: CurrentUser):
    inv = get_investigation(session, user, investigation_id)
    rows, chains = [["Evidence", "File", "SHA-256", "Status", "Custodian"]], [["Evidence", "Event", "By", "Time", "Ledger"]]
    problems = []
    for e in inv.evidence:
        rows.append([e.reference, e.filename, e.sha256, e.status, e.custodian.full_name])
        events = custody.load(session, e.id)
        result = custody.check(session, e.id, events)
        if result["status"] == "tampered":
            problems.append(f"{e.reference}: {result['problem']}")
        for event in events:
            place = out.ledger_info(event.ledger_mode, event.ledger_tx, event.ledger_block)
            chains.append([e.reference, f"{event.number}. {event.action.replace('_', ' ')}", f"{event.user_name} ({ROLES[event.user_role][0]})",
                           pdf.when(event.created_at), f"{place['label']} #{event.ledger_block or '-'}"])
    sections = [
        ("Overview", {"Reference": inv.reference, "Status": inv.status, "Lead": f"{inv.lead.full_name}, {inv.lead.org.name}",
                      "Opened": pdf.when(inv.created_at), "Closed": pdf.when(inv.closed_at),
                      "Assigned": ", ".join(f"{m.user.full_name} ({ROLES[m.user.role][0]})" for m in inv.members)}),
        ("Summary", inv.summary), ("Conclusion", inv.conclusion or "No conclusion has been recorded yet."),
        ("Incidents", inv.incidents and [["Reference", "Title", "Organization", "Severity", "Date"]] + [
            [i.reference, i.title, i.org.name, i.severity, pdf.when(i.occurred_at)] for i in inv.incidents]),
        ("Evidence", len(rows) > 1 and rows), ("Custody problems found", problems),
    ]
    for r in inv.reports:
        if r.status == "final":
            valid = report_hash(r) == r.content_hash and signature_valid(r.author.public_key, r.signature, r.content_hash)
            sections.append((f"Forensic report: {r.title}", {
                "Author": f"{r.author.full_name}, {r.author.org.name}", "Evidence": r.evidence.reference if r.evidence else "-",
                "Method": r.methodology, "Findings": r.findings, "Conclusion": r.conclusion,
                "Signature": f"{'Valid' if valid else 'NOT VALID'} Ed25519, signed {pdf.when(r.finalized_at)}"}))
    sections += [("Chain of custody", len(chains) > 1 and chains), ("Important", CAVEAT)]
    content = pdf.build(f"{inv.reference}: {inv.title}", "Investigation report", sections, demo=inv.origin != "live")
    digest = hashlib.sha256(content).hexdigest()
    log_activity(session, inv, user, "Generated the investigation report")
    audit(session, user, "investigation.report", inv.reference, f"PDF SHA-256 {digest}", entity=inv)
    session.commit()
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{inv.reference}-report.pdf"', "X-Report-SHA256": digest})

