"""AI copilot, relationship graph, intelligence sharing and early warning."""

import re
import uuid
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .. import out
from ..access import can_edit, get_incident, visible_ids, visible_intel
from ..ai import indicators as ioc
from ..ai import providers
from ..audit import audit
from ..db import Db, read_session
from ..deps import CurrentUser, allow, get_or_404
from ..fields import Category, Line, Severity, Title
from ..models import (
    Alert, Incident, IntelAccess, IntelRecipient, Organization, SharedIntel, ThreatAnalysis, ThreatRelationship, User, now,
)
from ..security import ai_limit
from ..services import correlation, early_warning, pdf
from ..services import incidents as incident_service
from ..services.system import notify
from ..text import plural

router = APIRouter(prefix="/api", tags=["Threat intelligence"])

InputType = Literal["url", "email", "sms", "ip", "hash", "incident", "report"]


class AnalysisIn(BaseModel):
    input_type: InputType
    text: Annotated[str, Field(min_length=3, max_length=20_000, pattern=r"^[^\x00]*$")]
    incident_id: uuid.UUID | None = None


@router.get("/copilot/engine", summary="Which engine analyses text")
def engine_info(user: CurrentUser):
    return providers.describe()


@router.post("/copilot/analyses", status_code=201)
def analyze(body: AnalysisIn, session: Db, user: allow("copilot.use")):
    """Text only: links are never opened and addresses are never contacted."""
    if not ai_limit.allow(str(user.id)):
        raise HTTPException(429, "Too many analyses. Wait a minute and try again.")
    if body.incident_id:
        get_incident(session, user, body.incident_id)
    text = body.text.strip()
    if body.input_type in ("url", "ip", "hash") and not ioc.normalize(body.input_type, text):
        example = {"url": "https://example.test/login", "ip": "203.0.113.10", "hash": "a 32, 40 or 64 character hash"}
        raise HTTPException(422, f"This is not a valid {body.input_type}. Expected something like {example[body.input_type]}")
    session.commit()  # frees the database while a model works
    with read_session() as reader:
        seen = correlation.sightings(reader, ioc.extract(text), body.incident_id)
    result, label, uses_ai = providers.analyze(text, body.input_type, seen)
    analysis = ThreatAnalysis(user_id=user.id, input_type=body.input_type, input_text=text, engine=label,
                              uses_ai=uses_ai, result=result, incident_id=body.incident_id)
    session.add(analysis)
    audit(session, user, "copilot.analyze", body.input_type, f"{result['category']}, {result['risk_score']}/100, {label}", entity=analysis)
    session.commit()
    session.refresh(analysis)
    return out.analysis(analysis)


@router.get("/copilot/analyses")
def list_analyses(session: Db, user: allow("copilot.use")):
    query = select(ThreatAnalysis).where(ThreatAnalysis.user_id == user.id).order_by(ThreatAnalysis.created_at.desc())
    return [out.analysis(a) for a in session.scalars(query.limit(30))]


@router.get("/copilot/analyses/{analysis_id}/report.pdf")
def analysis_report(analysis_id: uuid.UUID, session: Db, user: allow("copilot.use")):
    a = get_or_404(session, ThreatAnalysis, analysis_id, "Analysis")
    if a.user_id != user.id:
        raise HTTPException(404, "Analysis not found")
    r = a.result
    content = pdf.build("Threat intelligence report", f"Prepared for {user.full_name}, {user.org.name}", [
        ("Assessment", {"Classification": r["category"].replace("_", " ").title(), "Risk": f"{r['risk_score']}/100 ({r['risk_level']})",
                        "Confidence": f"{r['confidence']}. {r['confidence_basis']}", "Analysed by": a.engine,
                        "AI model used": "Yes" if a.uses_ai else "No", "Date": pdf.when(a.created_at)}),
        ("Summary", r["summary"]),
        ("Findings", r["findings"] and [["Signal", "Evidence", "Why it matters"]] + [[f["label"], ioc.defang(f["evidence"]), f["explanation"]] for f in r["findings"]]),
        ("Indicators (made unclickable)", r["indicators"] and [["Type", "Value", "Seen on platform"]] + [
            [i["type"], i["defanged"], plural(i["sightings"]["incidents"], "incident") if i["sightings"] else "No"] for i in r["indicators"]]),
        ("Recommended actions", r["actions"]),
        ("Submitted text", ioc.defang(a.input_text[:3000])),
    ])
    return Response(content, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="threat-report.pdf"'})


@router.get("/graph", summary="Organizations, incidents, indicators and campaigns, with their connections")
def graph(session: Db, user: CurrentUser, focus: uuid.UUID | None = None,
          days: Annotated[int, Query(ge=1, le=3650)] = 90, linked_only: bool = True):
    mine = visible_ids(session, user)
    test_focus = False
    if focus:
        test_focus = get_incident(session, user, focus).origin == "test"
    query = select(Incident).options(selectinload(Incident.indicators))
    query = query.where(Incident.origin == "test") if test_focus else query.where(
        Incident.origin != "test", Incident.occurred_at >= now() - timedelta(days=days))
    incidents = {i.id: i for i in session.scalars(query)}
    links = [link for link in session.scalars(select(ThreatRelationship)) if link.a_id in incidents and link.b_id in incidents]
    # Only connections that touch an incident the user can read are shown.
    links = [link for link in links if link.a_id in mine or link.b_id in mine]
    if focus:
        links = [link for link in links if focus in (link.a_id, link.b_id)]
        keep = {focus} | {i for link in links for i in (link.a_id, link.b_id)}
    else:
        keep = {i for link in links for i in (link.a_id, link.b_id)}
        if not linked_only:
            keep |= mine & incidents.keys()
    keep &= incidents.keys()

    nodes, edges = {}, []
    # Hidden incidents get a name that only works within this response.
    names = {i: f"incident:{i}" if i in mine else f"hidden:{n}" for n, i in enumerate(sorted(keep, key=str))}
    use = {}
    for key in keep:
        for indicator in incidents[key].indicators:
            use.setdefault(indicator.id, set()).add(key)
    for key in keep:
        incident, name, full = incidents[key], names[key], key in mine
        data = out.incident(incident) if full else out.redacted_incident(incident)
        nodes[name] = {"id": name, "type": "incident", "label": data["reference"], "data": data}
        org_name = f"org:{incident.org_id}" if full else f"{name}:org"
        nodes[org_name] = {"id": org_name, "type": "organization", "label": data["org"]["name"], "data": data["org"]}
        edges.append({"source": org_name, "target": name, "kind": "reported", "label": "reported"})
        if full and incident.campaign:
            campaign = f"campaign:{incident.campaign_id}"
            nodes[campaign] = {"id": campaign, "type": "campaign", "label": incident.campaign.name,
                               "data": {"name": incident.campaign.name, "description": incident.campaign.description}}
            edges.append({"source": name, "target": campaign, "kind": "campaign", "label": "possible campaign"})
        for indicator in incident.indicators:
            others = use[indicator.id]
            # An indicator only seen in hidden incidents stays hidden.
            if not (others & mine) or (len(others) < 2 and key != focus):
                continue
            node = f"indicator:{indicator.id}"
            nodes[node] = {"id": node, "type": "indicator", "label": indicator.value,
                           "data": {"kind": indicator.type, "value": indicator.value, "incidents": len(others),
                                    "first_seen": indicator.first_seen, "last_seen": indicator.last_seen}}
            edges.append({"source": name, "target": node, "kind": "indicator", "label": "contains"})
    relationships = [
        {"source": names[link.a_id], "target": names[link.b_id], "a": nodes[names[link.a_id]]["label"],
         "b": nodes[names[link.b_id]]["label"], "strength": link.strength, "reasons": link.reasons}
        for link in sorted(links, key=lambda link: -link.strength)
    ]
    return {"nodes": list(nodes.values()), "edges": edges, "relationships": relationships}


REDACTORS = {
    "email": (ioc.EMAIL, "[email removed]"),
    "phone": (re.compile(r"(?<!\d)(?:\+91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"), "[phone removed]"),
    "aadhaar": (re.compile(r"(?<!\d)\d{4}[\s-]\d{4}[\s-]\d{4}(?!\d)"), "[ID number removed]"),
    "account": (re.compile(r"(?<![\d.])\d{11,18}(?![\d.])"), "[account number removed]"),
    "pan": (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[PAN removed]"),
}


def redact(text: str, terms: list[str]) -> tuple[str, int]:
    total = 0
    for term in sorted({t for t in terms if len(t) >= 2}, key=len, reverse=True):
        text, count = re.subn(re.escape(term), "[removed]", text, flags=re.I)
        total += count
    for pattern, replacement in REDACTORS.values():
        text, count = pattern.subn(replacement, text)
        total += count
    return text, total


class RedactIn(BaseModel):
    text: Annotated[str, Field(max_length=20_000, pattern=r"^[^\x00]*$")]
    terms: list[Line] = Field(default=[], max_length=30)


class IntelIn(RedactIn):
    title: Title
    category: Category
    severity: Severity
    tlp: Literal["clear", "green", "amber", "red"] = "amber"
    scope: Literal["all", "selected"]
    org_ids: list[uuid.UUID] = Field(default=[], max_length=100)
    hide_source: bool = False
    indicators: list[Line] = Field(default=[], max_length=50)
    incident_id: uuid.UUID | None = None


@router.post("/intel/redact", summary="Preview what recipients would see")
def preview_redaction(body: RedactIn, user: allow("intel.share")):
    text, count = redact(body.text, body.terms)
    return {"text": text, "removed": count}


@router.get("/intel")
def list_intel(session: Db, user: CurrentUser):
    query = select(SharedIntel).where(visible_intel(user), SharedIntel.origin != "test").order_by(SharedIntel.created_at.desc())
    # The list shows titles only. Opening an item is what gets recorded.
    keep = ("id", "title", "category", "severity", "tlp", "scope", "org", "own", "origin", "created_at", "revoked_at", "accesses", "recipients")
    return [{k: v for k, v in out.intel(s, user).items() if k in keep} for s in session.scalars(query.limit(200)).unique()]


@router.post("/intel", status_code=201)
def share_intel(body: IntelIn, session: Db, user: allow("intel.share")):
    if body.scope == "all" and body.tlp in ("amber", "red"):
        raise HTTPException(422, "TLP:AMBER and TLP:RED can only go to selected organizations")
    orgs = []
    if body.scope == "selected":
        orgs = session.scalars(select(Organization).where(Organization.id.in_(body.org_ids), Organization.active, Organization.id != user.org_id)).all()
        if not orgs:
            raise HTTPException(422, "Choose at least one recipient organization")
    if body.incident_id:
        incident = get_incident(session, user, body.incident_id)
        if incident.org_id != user.org_id and user.role not in ("admin", "police"):
            raise HTTPException(403, "Only the reporting organization can share this incident")
    indicators = []
    for value in body.indicators:
        found = ioc.extract(value)
        if not found:
            raise HTTPException(422, f"Not a valid indicator: {value}")
        indicators += [i for i in found if i not in indicators]
    title, in_title = redact(body.title, body.terms)
    summary, in_text = redact(body.text, body.terms)
    if not summary.strip():
        raise HTTPException(422, "Write a short summary for the recipients")
    intel = SharedIntel(title=title, summary=summary, category=body.category, severity=body.severity, tlp=body.tlp,
                        scope=body.scope, hide_source=body.hide_source, indicators=indicators, redactions=in_title + in_text,
                        org=user.org, user=user, incident_id=body.incident_id, recipients=[IntelRecipient(org=o) for o in orgs])
    session.add(intel)
    session.flush()
    readers = select(User).where(User.active, User.org_id != user.org_id, User.role.in_(("org_officer", "police", "analyst")))
    if orgs:
        readers = readers.where(User.org_id.in_([o.id for o in orgs]))
    notify(session, session.scalars(readers), f"New shared intelligence: {title}", "From " + ("a member organization" if body.hide_source else user.org.name), "/app/sharing")
    audit(session, user, "intel.share", str(intel.id)[:8], f"{title}, TLP:{body.tlp}, " + (", ".join(o.name for o in orgs) or "all organizations"), entity=intel)
    session.commit()
    return out.intel(intel, user)


@router.post("/intel/{intel_id}/open", summary="Read an item. Other organizations' access is recorded")
def open_intel(intel_id: uuid.UUID, session: Db, user: CurrentUser):
    intel = session.scalar(select(SharedIntel).where(SharedIntel.id == intel_id, visible_intel(user)))
    if intel is None:
        raise HTTPException(404, "This item was not shared with you, or access was revoked")
    if intel.org_id != user.org_id:
        session.add(IntelAccess(intel_id=intel.id, user_id=user.id))
        audit(session, user, "intel.open", str(intel.id)[:8], intel.title, entity=intel)
        session.commit()
        session.refresh(intel)
    return out.intel(intel, user)


@router.post("/intel/{intel_id}/revoke", summary="End future access. Copies already made cannot be recalled")
def revoke_intel(intel_id: uuid.UUID, session: Db, user: allow("intel.share"), org_id: uuid.UUID | None = None):
    intel = get_or_404(session, SharedIntel, intel_id, "Item")
    if intel.org_id != user.org_id:
        raise HTTPException(404, "Item not found")
    if org_id:
        recipient = next((r for r in intel.recipients if r.org_id == org_id and not r.revoked_at), None)
        if recipient is None:
            raise HTTPException(409, "This organization has no access to revoke")
        recipient.revoked_at = now()
        detail = f"For {recipient.org.name}"
    else:
        if intel.revoked_at:
            raise HTTPException(409, "Access was already revoked")
        intel.revoked_at, detail = now(), "For everyone"
    audit(session, user, "intel.revoke", str(intel.id)[:8], detail, entity=intel)
    session.commit()
    return out.intel(intel, user)


@router.get("/alerts")
def list_alerts(session: Db, user: allow("alert.view")):
    orgs = {str(o.id): o for o in session.scalars(select(Organization))}
    alerts = [out.alert(a, user, orgs) for a in session.scalars(select(Alert).order_by(Alert.updated_at.desc()))]
    national = user.role in ("admin", "police", "analyst")
    # Organizations get their own alerts, plus the general ones about whole categories.
    return [a for a in alerts if national or a["affects_you"] or a["rule"] in ("emerging_category", "rising_trend")]


@router.post("/alerts/scan", summary="Look for patterns now")
def scan(session: Db, user: allow("alert.manage")):
    result = early_warning.run(session)
    audit(session, user, "alert.scan", detail=f"{result['created']} new, {result['active']} active")
    session.commit()
    return result


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge(alert_id: uuid.UUID, session: Db, user: allow("alert.manage")):
    alert = get_or_404(session, Alert, alert_id, "Alert")
    if alert.status != "active":
        raise HTTPException(409, "This alert is no longer active")
    alert.status, alert.acknowledged_by = "acknowledged", user
    audit(session, user, "alert.acknowledge", detail=alert.title, entity=alert)
    session.commit()
    return {"status": alert.status}


@router.post("/copilot/analyses/{analysis_id}/attach", summary="Add an analysis' indicators to an incident")
def attach_analysis(analysis_id: uuid.UUID, incident_id: uuid.UUID, session: Db, user: allow("copilot.use")):
    analysis = get_or_404(session, ThreatAnalysis, analysis_id, "Analysis")
    incident = get_incident(session, user, incident_id)
    if analysis.user_id != user.id or not can_edit(user, incident):
        raise HTTPException(403, "You cannot change this incident")
    count = incident_service.add_indicators(session, incident, user, analysis.result["indicators"])
    analysis.incident_id = incident.id
    incident_service.add_event(incident, user, f"Attached an analysis by {analysis.engine}: {analysis.result['summary']}", "analysis")
    audit(session, user, "copilot.attach", incident.reference, f"{plural(count, 'indicator')} added", entity=incident)
    session.commit()
    return {"added": count, "incident": out.incident(incident)}
