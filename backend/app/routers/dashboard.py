"""Overview, radar, analytics, live activity, notifications and search. All numbers are counted from records."""

from collections import Counter
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select, update

from .. import out
from ..access import visible_evidence, visible_ids, visible_incidents, visible_intel, visible_investigations, visible_rooms
from ..db import Db
from ..deps import CurrentUser, allow
from ..geo import NOT_STATED
from ..models import (
    CATEGORIES, EXTERNAL_ORIGINS, SEVERITIES, CustodyEvent, EmergencyRoom, Evidence, Incident, IncidentEvent, Indicator, IncidentIndicator,
    Investigation, InvestigationNote, Notification, ResponseTask, RoomUpdate, SharedIntel, now,
)
from ..permissions import can
from ..services.incidents import progress
from .incidents import filtered

router = APIRouter(prefix="/api", tags=["Overview and analytics"])
Search = Annotated[str, Query(max_length=100)]


def count(session, model, *conditions) -> int:
    return session.scalar(select(func.count()).select_from(model).where(*conditions)) or 0


def daily(incidents: list, days: int) -> list[dict]:
    today = now().date()
    counts = Counter(i.occurred_at.date() for i in incidents)
    critical = Counter(i.occurred_at.date() for i in incidents if i.severity == "critical")
    dates = [today - timedelta(days=n) for n in range(days - 1, -1, -1)]
    return [{"date": d.isoformat(), "incidents": counts[d], "critical": critical[d]} for d in dates]


@router.get("/overview")
def overview(session: Db, user: CurrentUser):
    incidents = session.scalars(select(Incident).where(visible_incidents(user), Incident.origin != "test")).all()
    evidence_scope = (visible_evidence(user), Evidence.investigation_id.is_not(None), Evidence.origin != "test")
    sees_evidence = can(user.role, "evidence.view")
    ids = [i.id for i in incidents]
    tasks = session.scalars(select(ResponseTask).where(ResponseTask.incident_id.in_(ids))).all() if ids else []
    by_incident: dict = {}
    for t in tasks:
        by_incident.setdefault(t.incident_id, []).append(t)
    active = [i for i in incidents if i.status not in ("resolved", "closed") and by_incident.get(i.id)]
    active.sort(key=lambda i: (-SEVERITIES.index(i.severity), -i.occurred_at.timestamp()))
    statuses = dict(session.execute(select(Evidence.status, func.count()).where(*evidence_scope).group_by(Evidence.status)).all()) if sees_evidence else {}
    intel = session.scalars(select(SharedIntel).where(visible_intel(user), SharedIntel.origin != "test").order_by(SharedIntel.created_at.desc()).limit(5)).unique()
    return {
        "scope": {"admin": "All organizations", "police": "All incidents open to investigators", "analyst": "All incidents open to analysts",
                  "org_officer": f"{user.org.name} and incidents shared with it"}.get(user.role, "Incidents in your investigations, or shared with everyone"),
        "metrics": {
            "incidents": len(incidents), "critical": sum(i.severity == "critical" and i.status not in ("resolved", "closed") for i in incidents),
            "investigations": count(session, Investigation, visible_investigations(user), Investigation.status != "closed", Investigation.origin != "test") if can(user.role, "investigation.view") else None,
            "evidence": sum(statuses.values()) if sees_evidence else None, "verified": statuses.get("verified", 0) if sees_evidence else None,
            "pending_tasks": sum(t.status != "done" for t in tasks), "my_tasks": sum(t.status != "done" and t.assignee_id == user.id for t in tasks),
            "open_incidents": sum(i.status not in ("resolved", "closed") for i in incidents),
        },
        "categories": [{"key": c, "count": sum(i.category == c for i in incidents)} for c in CATEGORIES],
        "severities": [{"key": s, "count": sum(i.severity == s for i in incidents)} for s in reversed(SEVERITIES)],
        "trend": daily(incidents, 30),
        "evidence_status": [{"key": s, "count": statuses.get(s, 0)} for s in ("verified", "unverified", "mismatch")] if sees_evidence else None,
        "intel": [{"id": s.id, "title": s.title, "category": s.category, "severity": s.severity, "tlp": s.tlp, "origin": s.origin, "created_at": s.created_at} for s in intel],
        "operations": [out.incident(i) | {"progress": progress(by_incident[i.id])} for i in active[:6]],
    }


@router.get("/radar", summary="Incidents for the map. Those not shared with you show category, severity and state only")
def radar(session: Db, user: CurrentUser, state: Search = "", category: Search = "", severity: Search = "",
          days: Annotated[int, Query(ge=0, le=3650)] = 0):
    query = select(Incident).where(Incident.origin.not_in(("test", *EXTERNAL_ORIGINS)), Incident.state != NOT_STATED)
    for column, value in ((Incident.state, state), (Incident.category, category), (Incident.severity, severity)):
        if value:
            query = query.where(column == value)
    if days:
        query = query.where(Incident.occurred_at >= now() - timedelta(days=days))
    mine = visible_ids(session, user)
    items = [out.incident(i) if i.id in mine else out.redacted_incident(i)
             for i in session.scalars(query.order_by(Incident.occurred_at.desc()).limit(1000))]
    states = Counter(i["state"] for i in items)
    return {"incidents": items, "states": dict(states), "total": len(items), "critical": sum(i["severity"] == "critical" for i in items),
            "states_affected": len(states), "restricted": sum(i["redacted"] for i in items)}


@router.get("/analytics")
def analytics(session: Db, user: allow("analytics.view"), days: Annotated[int, Query(ge=7, le=365)] = 30):
    since = now() - timedelta(days=days)
    incidents = session.scalars(select(Incident).where(visible_incidents(user), Incident.origin != "test", Incident.occurred_at >= since)).all()
    before = count(session, Incident, visible_incidents(user), Incident.origin != "test", Incident.occurred_at < since, Incident.occurred_at >= since - timedelta(days=days))
    resolved = [i for i in incidents if i.resolved_at]
    hours = sorted((i.resolved_at - i.created_at).total_seconds() / 3600 for i in resolved)
    ids = [i.id for i in incidents]
    top = session.execute(
        select(Indicator.type, Indicator.value, func.count(IncidentIndicator.incident_id).label("n"))
        .join(IncidentIndicator, IncidentIndicator.indicator_id == Indicator.id).where(IncidentIndicator.incident_id.in_(ids), Indicator.type != "url")
        .group_by(Indicator.type, Indicator.value).order_by(func.count(IncidentIndicator.incident_id).desc(), Indicator.value).limit(8)
    ).all() if ids else []
    tasks = session.scalars(select(ResponseTask).where(ResponseTask.incident_id.in_(ids))).all() if ids else []
    kinds = Counter(i.org.kind for i in incidents)
    return {
        "days": days, "total": len(incidents), "previous": before, "resolved": len(resolved),
        "median_resolution_hours": round(hours[len(hours) // 2], 1) if hours else None, "tasks": progress(tasks),
        "trend": daily(incidents, days),
        "category_severity": [{"key": c} | {s: sum(i.category == c and i.severity == s for i in incidents) for s in SEVERITIES} for c in CATEGORIES if any(i.category == c for i in incidents)],
        "states": [{"key": k, "count": n} for k, n in Counter(i.state for i in incidents).most_common(8)],
        "sectors": [{"key": k, "count": n} for k, n in kinds.most_common()],
        "statuses": [{"key": s, "count": sum(i.status == s for i in incidents)} for s in ("open", "investigating", "contained", "resolved", "closed")],
        "indicators": [{"type": t, "value": v, "count": n} for t, v, n in top],
    }


@router.get("/activity", summary="Latest actions you are allowed to see, newest first")
def activity(session: Db, user: CurrentUser, limit: Annotated[int, Query(ge=1, le=50)] = 15):
    items = []

    def add(kind, key, at, who, text, reference, link):
        items.append({"id": f"{kind}-{key}", "kind": kind, "created_at": at, "user": who, "text": text, "reference": reference, "link": link})

    for event, incident in session.execute(
        select(IncidentEvent, Incident).join(Incident, Incident.id == IncidentEvent.incident_id)
        .where(visible_incidents(user), Incident.origin != "test").order_by(IncidentEvent.created_at.desc(), IncidentEvent.id.desc()).limit(limit)
    ).unique():
        add("incident", event.id, event.created_at, event.user.full_name, event.text[:160], incident.reference, f"/app/incidents/{incident.id}")
    if can(user.role, "evidence.view"):
        for event, e in session.execute(
            select(CustodyEvent, Evidence).join(Evidence, Evidence.id == CustodyEvent.evidence_id)
            .where(visible_evidence(user), Evidence.investigation_id.is_not(None), Evidence.origin != "test").order_by(CustodyEvent.created_at.desc()).limit(limit)
        ).unique():
            add("custody", event.id, event.created_at, event.user_name, f"{event.action.replace('_', ' ').capitalize()}: {e.filename}", e.reference, f"/app/evidence/{e.id}")
    if can(user.role, "investigation.view"):
        for note, inv in session.execute(
            select(InvestigationNote, Investigation).join(Investigation, Investigation.id == InvestigationNote.investigation_id)
            .where(visible_investigations(user), Investigation.origin != "test").order_by(InvestigationNote.id.desc()).limit(limit)
        ).unique():
            add("investigation", note.id, note.created_at, note.user.full_name, note.text[:160], inv.reference, f"/app/investigations/{inv.id}")
    if can(user.role, "room.view"):
        for item, room in session.execute(
            select(RoomUpdate, EmergencyRoom).join(EmergencyRoom, EmergencyRoom.id == RoomUpdate.room_id)
            .where(visible_rooms(user)).order_by(RoomUpdate.id.desc()).limit(limit)
        ).unique():
            add("room", item.id, item.created_at, item.user.full_name, item.text[:160], room.reference, f"/app/emergency/{room.id}")
    return sorted(items, key=lambda i: i["created_at"], reverse=True)[:limit]


@router.get("/notifications")
def notifications(session: Db, user: CurrentUser):
    items = session.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc()).limit(30))
    return {"unread": count(session, Notification, Notification.user_id == user.id, Notification.read.is_(False)),
            "items": [{"id": n.id, "title": n.title, "body": n.body, "link": n.link, "read": n.read, "created_at": n.created_at} for n in items]}


@router.post("/notifications/read", summary="Mark one notification, or all, as read")
def mark_read(session: Db, user: CurrentUser, id: int | None = None):
    query = update(Notification).where(Notification.user_id == user.id)
    session.execute((query.where(Notification.id == id) if id else query).values(read=True))
    session.commit()
    return {"ok": True}


@router.get("/search")
def search(session: Db, user: CurrentUser, q: Annotated[str, Query(min_length=2, max_length=100)]):
    needle, results = q.strip().lower(), []

    def add(kind, title, detail, link):
        results.append({"kind": kind, "title": title, "detail": detail, "link": link})

    for i in session.scalars(filtered(user, q).limit(6)):
        add("Incident", f"{i.reference}: {i.title}", f"{i.org.name}, {i.state}", f"/app/incidents/{i.id}")
    if can(user.role, "investigation.view"):
        for i in session.scalars(select(Investigation).where(visible_investigations(user), Investigation.origin != "test")):
            if needle in i.title.lower() or needle in i.reference.lower():
                add("Investigation", f"{i.reference}: {i.title}", i.status, f"/app/investigations/{i.id}")
    if can(user.role, "evidence.view"):
        for e in session.scalars(select(Evidence).where(visible_evidence(user), Evidence.investigation_id.is_not(None), Evidence.origin != "test")):
            if needle in e.filename.lower() or needle in e.reference.lower() or (len(needle) >= 6 and needle in e.sha256):
                add("Evidence", f"{e.reference}: {e.filename}", e.sha256[:16] + "…", f"/app/evidence/{e.id}")
    for s in session.scalars(select(SharedIntel).where(visible_intel(user), SharedIntel.origin != "test")).unique():
        if needle in s.title.lower() or any(needle in i["value"].lower() for i in s.indicators):
            add("Intelligence", s.title, f"TLP:{s.tlp.upper()}", "/app/sharing")
    return results[:20]

