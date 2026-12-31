"""Turns records into JSON. Hidden incidents are reduced here to what everyone may know."""

from .access import can_edit
from .geo import locate
from .ledger import get_ledger
from .models import (
    Alert, CustodyEvent, CustodyTransfer, EmergencyRoom, Evidence, EvidenceVerification, ForensicReport, Incident,
    Investigation, Organization, ResponseTask, SharedIntel, ThreatAnalysis, User,
)
from .permissions import PERMISSIONS, ROLES
from .services.incidents import progress


def org(o: Organization | None) -> dict | None:
    return o and {"id": o.id, "name": o.name, "kind": o.kind, "state": o.state, "city": o.city, "is_demo": o.is_demo,
                  "generated": o.dataset_id is not None}


def person(u: User | None) -> dict | None:
    return u and {"id": u.id, "name": u.full_name, "title": u.title, "role": u.role, "role_label": ROLES[u.role][0],
                  "org": u.org.name, "org_id": u.org_id, "is_demo": u.is_demo}


def me(u: User) -> dict:
    return person(u) | {
        "email": u.email, "organization": org(u.org), "permissions": sorted(PERMISSIONS[u.role]),
        "onboarded": u.onboarded, "must_change_password": u.must_change_password, "public_key": u.public_key,
    }


def incident(i: Incident) -> dict:
    return {
        "id": i.id, "reference": i.reference, "title": i.title, "category": i.category, "severity": i.severity,
        "status": i.status, "visibility": i.visibility, "state": i.state, "city": i.city, "lat": i.lat, "lng": i.lng,
        "org": org(i.org), "assignee": person(i.assignee), "origin": i.origin, "occurred_at": i.occurred_at,
        "created_at": i.created_at, "redacted": False, "dataset_id": i.dataset_id,
    }


def redacted_incident(i: Incident) -> dict:
    """For the map and graph: category, severity, state and day only. No name, title or link."""
    # Placed around the middle of the state, so the marker does not give away the city.
    lat, lng = locate(i.state)
    lat, lng = lat + (i.number * 7 % 11 - 5) / 12, lng + (i.number * 5 % 11 - 5) / 12
    return {
        "id": None, "reference": "Restricted", "title": "Restricted incident", "category": i.category,
        "severity": i.severity, "status": i.status, "state": i.state, "city": "", "lat": lat, "lng": lng,
        "org": {"id": None, "name": f"Restricted ({i.org.kind.replace('_', ' ')})", "kind": i.org.kind}, "assignee": None,
        "origin": i.origin, "occurred_at": i.occurred_at.date().isoformat(), "redacted": True,
    }


def incident_detail(i: Incident, user: User) -> dict:
    return incident(i) | {
        "description": i.description, "reporter": person(i.reporter), "resolved_at": i.resolved_at,
        "campaign": i.campaign and {"id": i.campaign.id, "name": i.campaign.name, "description": i.campaign.description},
        "indicators": [{"id": n.id, "type": n.type, "value": n.value} for n in i.indicators],
        "events": [{"id": e.id, "kind": e.kind, "text": e.text, "user": person(e.user), "created_at": e.created_at} for e in i.events],
        "can_edit": can_edit(user, i),
    }


def task(t: ResponseTask) -> dict:
    return {
        "id": t.id, "phase": t.phase, "title": t.title, "detail": t.detail, "status": t.status, "org": org(t.org),
        "assignee": person(t.assignee), "completed_by": person(t.completed_by), "completed_at": t.completed_at,
    }


def ledger_info(mode: str | None, tx: str | None, block: int | None) -> dict:
    ledger = get_ledger(mode)
    return {"mode": mode, "label": ledger.label if mode else "Waiting for the ledger",
            "is_blockchain": bool(mode) and ledger.is_blockchain, "tx": tx, "block": block}


def evidence(e: Evidence) -> dict:
    return {
        "id": e.id, "reference": e.reference, "filename": e.filename, "kind": e.kind, "description": e.description,
        "source": e.source, "collected_at": e.collected_at, "size": e.size, "sha256": e.sha256,
        "uploader": person(e.uploader), "custodian": person(e.custodian), "status": e.status,
        "last_verified_at": e.last_verified_at, "origin": e.origin, "created_at": e.created_at,
        "ledger": ledger_info(e.ledger_mode, e.ledger_tx, e.ledger_block),
        "investigation": e.investigation and {"id": e.investigation.id, "reference": e.investigation.reference,
                                              "title": e.investigation.title, "status": e.investigation.status},
    }


def verification(v: EvidenceVerification) -> dict:
    return {
        "id": v.id, "method": v.method, "submitted_name": v.submitted_name, "computed_sha256": v.computed_sha256,
        "recorded_sha256": v.recorded_sha256, "ledger_sha256": v.ledger_sha256, "registry_sha256": v.registry_sha256,
        "outcome": v.outcome, "result": v.result,
        "explanation": v.explanation, "user": person(v.user), "created_at": v.created_at,
    }


def custody_event(e: CustodyEvent) -> dict:
    return {
        "id": e.id, "evidence_id": e.evidence_id, "number": e.number, "user_name": e.user_name,
        "user_role": ROLES[e.user_role][0], "org_name": e.org_name, "action": e.action, "detail": e.detail,
        "created_at": e.created_at, "previous_hash": e.previous_hash, "event_hash": e.event_hash,
        "signature": e.signature, "public_key": e.public_key,
        "ledger": ledger_info(e.ledger_mode, e.ledger_tx, e.ledger_block),
    }


def transfer(t: CustodyTransfer) -> dict:
    return {"id": t.id, "evidence": {"id": t.evidence.id, "reference": t.evidence.reference, "filename": t.evidence.filename},
            "from": person(t.from_user), "to": person(t.to_user), "reason": t.reason, "status": t.status,
            "created_at": t.created_at, "decided_at": t.decided_at}


def report(r: ForensicReport) -> dict:
    return {
        "id": r.id, "title": r.title, "methodology": r.methodology, "findings": r.findings, "conclusion": r.conclusion,
        "status": r.status, "author": person(r.author), "created_at": r.created_at, "finalized_at": r.finalized_at,
        "content_hash": r.content_hash, "signature": r.signature,
        "evidence": r.evidence and {"id": r.evidence.id, "reference": r.evidence.reference, "filename": r.evidence.filename},
    }


def investigation(i: Investigation) -> dict:
    return {
        "id": i.id, "reference": i.reference, "title": i.title, "summary": i.summary, "status": i.status,
        "lead": person(i.lead), "origin": i.origin, "created_at": i.created_at, "closed_at": i.closed_at,
        "conclusion": i.conclusion, "members": [person(m.user) for m in i.members],
        "evidence_count": len(i.evidence), "incident_count": len(i.incidents),
    }


def analysis(a: ThreatAnalysis) -> dict:
    return {"id": a.id, "input_type": a.input_type, "input_text": a.input_text, "engine": a.engine, "uses_ai": a.uses_ai,
            "result": a.result, "incident_id": a.incident_id, "user": person(a.user), "origin": a.origin, "created_at": a.created_at}


def intel(s: SharedIntel, user: User) -> dict:
    own = s.org_id == user.org_id or user.role == "admin"
    hidden = s.hide_source and not own
    result = {
        "id": s.id, "title": s.title, "summary": s.summary, "category": s.category, "severity": s.severity, "tlp": s.tlp,
        "scope": s.scope, "indicators": s.indicators, "redactions": s.redactions, "origin": s.origin,
        "created_at": s.created_at, "revoked_at": s.revoked_at, "own": s.org_id == user.org_id,
        "org": {"id": None, "name": "Source withheld", "kind": s.org.kind} if hidden else org(s.org),
        "hide_source": s.hide_source,
    }
    if own:
        result |= {
            "shared_by": person(s.user), "incident_id": s.incident_id,
            "recipients": [{"org": org(r.org), "revoked_at": r.revoked_at} for r in s.recipients],
            "accesses": [{"user": person(a.user), "created_at": a.created_at} for a in s.accesses[:50]],
        }
    return result


def alert(a: Alert, user: User, orgs: dict) -> dict:
    """Other organizations are only counted, unless the user's role covers all of them."""
    national = user.role in ("admin", "police", "analyst")
    names = [orgs[i].name for i in a.org_ids if i in orgs and (national or i == str(user.org_id))]
    return {
        "id": a.id, "rule": a.rule, "title": a.title, "observations": a.observations, "organizations": names,
        "other_organizations": len(a.org_ids) - len(names), "incident_count": len(a.incident_ids),
        "confidence": a.confidence, "confidence_basis": a.confidence_basis, "recommendations": a.recommendations,
        "status": a.status, "acknowledged_by": person(a.acknowledged_by) if national else None,
        "created_at": a.created_at, "updated_at": a.updated_at, "affects_you": str(user.org_id) in a.org_ids,
    }


def room(r: EmergencyRoom, tasks: list) -> dict:
    return {
        "id": r.id, "reference": r.reference, "name": r.name, "objective": r.objective, "status": r.status,
        "incident": {"id": r.incident.id, "reference": r.incident.reference, "title": r.incident.title,
                     "severity": r.incident.severity, "status": r.incident.status, "origin": r.incident.origin},
        "created_by": person(r.created_by), "created_at": r.created_at, "closed_at": r.closed_at,
        "members": [{"org": org(m.org), "responsibility": m.responsibility} for m in r.members],
        "progress": progress(tasks),
    }
