import csv
import io
import uuid
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from .. import out
from ..access import can_edit, get_editable_incident, get_incident, visible_ids, visible_incidents
from ..ai import indicators as ioc
from ..audit import audit
from ..db import Db
from ..deps import CurrentUser, allow, get_or_404
from ..fields import Body, Category, IndicatorType, Line, Severity, State, Status, Text, Title, Visibility
from ..geo import CITIES, STATES
from ..models import (
    EmergencyRoom, Incident, IncidentIndicator, Indicator, Investigation, InvestigationIncident, ResponsePlan,
    ResponseTask, RoomMember, User, now,
)
from ..permissions import can
from ..services import correlation, playbooks, risk
from ..services import incidents as service
from ..services.system import get_settings, notify

router = APIRouter(prefix="/api/incidents", tags=["Incidents and response"])
tasks_router = APIRouter(prefix="/api/tasks", tags=["Incidents and response"])


class IndicatorIn(BaseModel):
    type: IndicatorType
    value: Line


class IncidentIn(BaseModel):
    title: Title
    description: Body
    category: Category
    severity: Severity
    state: State
    city: Annotated[Line, Field(max_length=60)] = ""
    visibility: Visibility | None = None
    occurred_at: AwareDatetime
    indicators: list[IndicatorIn] = Field(default=[], max_length=50)


class IncidentPatch(BaseModel):
    title: Title | None = None
    description: Body | None = None
    severity: Severity | None = None
    status: Status | None = None
    visibility: Visibility | None = None
    assignee_id: uuid.UUID | None = None  # sending null removes the assignee


class NoteIn(BaseModel):
    text: Body


class TaskIn(BaseModel):
    phase: Literal[playbooks.PHASES]
    title: Title
    detail: Text = ""
    org_id: uuid.UUID | None = None


class TaskPatch(BaseModel):
    status: Literal["pending", "in_progress", "done"] | None = None
    assignee_id: uuid.UUID | None = None
    org_id: uuid.UUID | None = None


Search = Annotated[str, Query(max_length=100)]


def filtered(user, q="", state="", category="", severity="", status="", days=0, origin=""):
    query = select(Incident).where(visible_incidents(user))
    for column, value in ((Incident.state, state), (Incident.category, category), (Incident.severity, severity),
                          (Incident.status, status), (Incident.origin, origin)):
        if value:
            query = query.where(column == value)
    if not origin:
        query = query.where(Incident.origin != "test")
    if days:
        query = query.where(Incident.occurred_at >= now() - timedelta(days=days))
    if q := q.replace("\0", "").strip():
        text = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        matches = [Incident.title.ilike(text, escape="\\"), Incident.description.ilike(text, escape="\\"),
                   Incident.city.ilike(text, escape="\\"),
                   Incident.id.in_(select(IncidentIndicator.incident_id).join(Indicator).where(Indicator.value.ilike(text, escape="\\")))]
        digits = q.upper().removeprefix("INC-")
        if digits.isdigit() and len(digits) < 9:
            matches.append(Incident.number == int(digits))
        query = query.where(or_(*matches))
    return query.order_by(Incident.occurred_at.desc())


@router.get("/options", summary="Choices for the incident forms")
def options(user: CurrentUser):
    return {"states": sorted(STATES), "cities": sorted(c.title() for c in CITIES)}


@router.get("")
def list_incidents(session: Db, user: CurrentUser, q: Search = "", state: Search = "", category: Search = "",
                   severity: Search = "", status: Search = "", days: Annotated[int, Query(ge=0, le=3650)] = 0,
                   origin: Search = "", limit: Annotated[int, Query(ge=1, le=500)] = 200):
    query = filtered(user, q, state, category, severity, status, days, origin)
    return [out.incident(i) for i in session.scalars(query.limit(limit))]


@router.get("/export.csv")
def export(session: Db, user: CurrentUser, q: Search = "", state: Search = "", category: Search = "",
           severity: Search = "", status: Search = "", days: Annotated[int, Query(ge=0, le=3650)] = 0):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Reference", "Data", "Title", "Category", "Severity", "Status", "Organization", "State", "City", "Occurred (UTC)"])
    for i in session.scalars(filtered(user, q, state, category, severity, status, days)):
        row = [i.reference, i.origin, i.title, i.category, i.severity, i.status, i.org.name, i.state, i.city, i.occurred_at.isoformat()]
        # A leading = + - @ would run as a formula in a spreadsheet.
        writer.writerow(["'" + cell if cell[:1] in ("=", "+", "-", "@", "\t", "\r") else cell for cell in row])
    return Response("\ufeff" + buffer.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="sentinel-incidents.csv"'})


@router.post("", status_code=201)
def create_incident(body: IncidentIn, session: Db, user: allow("incident.create")):
    if body.occurred_at > now() + timedelta(minutes=10):
        raise HTTPException(422, "The incident cannot be in the future")
    data = body.model_dump(exclude={"indicators"})
    data["visibility"] = body.visibility or get_settings(session)["default_visibility"]
    invalid = [i.value for i in body.indicators if ioc.normalize(i.type, i.value) is None]
    if invalid:
        raise HTTPException(422, f"Not a valid indicator: {invalid[0]}")
    incident = service.create(session, user, data, [i.model_dump() for i in body.indicators])
    session.commit()
    return out.incident_detail(incident, user)


@router.get("/{incident_id}")
def read_incident(incident_id: uuid.UUID, session: Db, user: CurrentUser):
    incident = get_incident(session, user, incident_id)
    result = out.incident_detail(incident, user)
    mine = visible_ids(session, user)
    result["related"] = [
        {"incident": out.incident(other) if other.id in mine else out.redacted_incident(other),
         "strength": link.strength, "reasons": link.reasons}
        for other, link in correlation.related(session, incident.id)
    ]
    result["risk"] = risk.score(incident.severity, incident.status, len(incident.indicators), len(result["related"]))
    plan = session.scalar(select(ResponsePlan).where(ResponsePlan.incident_id == incident.id))
    result["plan"] = plan and {"assessment": plan.assessment, "teams": plan.teams, "engine": plan.engine,
                               "uses_ai": plan.uses_ai, "created_at": plan.created_at}
    tasks = incident_tasks(session, incident.id)
    result["tasks"], result["progress"] = [out.task(t) for t in tasks], service.progress(tasks)
    investigations = session.scalars(
        select(Investigation).join(InvestigationIncident).where(InvestigationIncident.incident_id == incident.id)
    )
    member = user.role == "admin"
    result["investigations"] = [
        {"id": i.id, "reference": i.reference, "title": i.title, "status": i.status}
        for i in investigations if member or any(m.user_id == user.id for m in i.members)
    ]
    rooms = session.scalars(select(EmergencyRoom).where(EmergencyRoom.incident_id == incident.id)).unique()
    result["rooms"] = [{"id": r.id, "reference": r.reference, "name": r.name, "status": r.status} for r in rooms]
    return result


@router.patch("/{incident_id}")
def update_incident(incident_id: uuid.UUID, body: IncidentPatch, session: Db, user: allow("incident.manage")):
    incident = get_editable_incident(session, user, incident_id)
    changes = []
    for field in ("severity", "status", "visibility"):
        old, new = getattr(incident, field), getattr(body, field)
        if new and new != old:
            if field == "visibility" and incident.org_id != user.org_id and user.role != "admin":
                raise HTTPException(403, "Only the reporting organization decides who can see this incident")
            setattr(incident, field, new)
            changes.append(f"Changed {field} from {old} to {new}")
            if field == "status":
                incident.resolved_at = now() if new in ("resolved", "closed") else None
    if body.title and body.title != incident.title:
        changes.append(f"Renamed the incident from “{incident.title}”")
        incident.title = body.title
    if body.description and body.description != incident.description:
        incident.description = body.description
        changes.append("Edited the description")
        correlation.attach(session, incident, ioc.extract(body.description))
        correlation.refresh(session, incident)
    if "assignee_id" in body.model_fields_set and body.assignee_id != incident.assignee_id:
        person = None
        if body.assignee_id:
            person = session.get(User, body.assignee_id)
            if person is None or not person.active or not can_edit(person, incident):
                raise HTTPException(422, "This person cannot work on the incident")
            notify(session, [person], f"Incident assigned to you: {incident.reference}", incident.title,
                   f"/app/incidents/{incident.id}", skip=user)
        incident.assignee = person
        changes.append(f"Assigned to {person.full_name}" if person else "Removed the assignee")
    for text in changes:
        service.add_event(incident, user, text)
    if changes:
        audit(session, user, "incident.update", incident.reference, "; ".join(changes), entity=incident)
    session.commit()
    return out.incident_detail(incident, user)


@router.post("/{incident_id}/notes", status_code=201)
def add_note(incident_id: uuid.UUID, body: NoteIn, session: Db, user: allow("incident.manage")):
    incident = get_editable_incident(session, user, incident_id)
    service.add_event(incident, user, body.text, "note")
    session.commit()
    return out.incident_detail(incident, user)


@router.post("/{incident_id}/indicators", status_code=201)
def add_indicators(incident_id: uuid.UUID, body: list[IndicatorIn], session: Db, user: allow("incident.manage")):
    incident = get_editable_incident(session, user, incident_id)
    if not body or len(body) > 50:
        raise HTTPException(422, "Send between 1 and 50 indicators")
    if invalid := [i.value for i in body if ioc.normalize(i.type, i.value) is None]:
        raise HTTPException(422, f"Not a valid indicator: {invalid[0]}")
    count = service.add_indicators(session, incident, user, [i.model_dump() for i in body])
    if not count:
        raise HTTPException(409, "The incident already has this indicator")
    audit(session, user, "incident.indicators", incident.reference, f"Added {count}", entity=incident)
    session.commit()
    return out.incident_detail(incident, user)


def assignable(session, incident: Incident) -> list[User]:
    """Everyone who may work on this incident: its organization, its rooms, and investigators."""
    orgs = select(RoomMember.org_id).join(EmergencyRoom).where(EmergencyRoom.incident_id == incident.id)
    users = session.scalars(select(User).where(
        User.active, or_(User.org_id == incident.org_id, User.org_id.in_(orgs), User.role == "police")
    ).order_by(User.full_name))
    return [u for u in users if u.role not in ("legal", "analyst")]


@router.get("/{incident_id}/people", summary="People who can be given work on this incident")
def people(incident_id: uuid.UUID, session: Db, user: CurrentUser):
    incident = get_incident(session, user, incident_id)
    return [out.person(u) | {"can_lead": can_edit(u, incident)} for u in assignable(session, incident)]


def incident_tasks(session, incident_id) -> list[ResponseTask]:
    tasks = session.scalars(select(ResponseTask).where(ResponseTask.incident_id == incident_id)).all()
    return sorted(tasks, key=lambda t: (playbooks.PHASES.index(t.phase), t.position, t.created_at))


@router.post("/{incident_id}/plan", status_code=201, summary="Generate the response plan")
def generate_plan(incident_id: uuid.UUID, session: Db, user: allow("incident.manage")):
    incident = get_editable_incident(session, user, incident_id)
    if session.scalar(select(ResponsePlan).where(ResponsePlan.incident_id == incident.id)):
        raise HTTPException(409, "This incident already has a response plan")
    service.make_plan(session, incident, user)
    audit(session, user, "response.plan", incident.reference, entity=incident)
    session.commit()
    return read_incident(incident_id, session, user)


@router.post("/{incident_id}/tasks", status_code=201)
def add_task(incident_id: uuid.UUID, body: TaskIn, session: Db, user: allow("task.manage")):
    incident = get_editable_incident(session, user, incident_id)
    if body.org_id and not in_response(session, incident, body.org_id):
        raise HTTPException(422, "Add this organization to the emergency room first")
    task = ResponseTask(incident=incident, phase=body.phase, title=body.title, detail=body.detail,
                        org_id=body.org_id or incident.org_id, position=99)
    session.add(task)
    service.add_event(incident, user, f"Added task: {body.title}")
    session.commit()
    return out.task(task)


def in_response(session, incident: Incident, org_id) -> bool:
    return org_id == incident.org_id or session.scalar(
        select(RoomMember.org_id).join(EmergencyRoom)
        .where(EmergencyRoom.incident_id == incident.id, RoomMember.org_id == org_id).limit(1)
    ) is not None


@tasks_router.get("", summary="Response tasks you can see")
def list_tasks(session: Db, user: CurrentUser, mine: bool = False, status: Search = ""):
    query = select(ResponseTask).join(Incident).where(visible_incidents(user), Incident.origin != "test")
    if mine:
        query = query.where(ResponseTask.assignee_id == user.id)
    if status:
        query = query.where(ResponseTask.status == status)
    tasks = session.scalars(query.options(selectinload(ResponseTask.incident)).order_by(ResponseTask.created_at.desc()).limit(500))
    return [out.task(t) | {"incident": out.incident(t.incident)} for t in tasks]


@tasks_router.patch("/{task_id}")
def update_task(task_id: uuid.UUID, body: TaskPatch, session: Db, user: CurrentUser):
    task = get_or_404(session, ResponseTask, task_id, "Task")
    incident = get_incident(session, user, task.incident_id)
    manager = can(user.role, "task.manage") and can_edit(user, incident)
    owner = task.assignee_id == user.id or (task.org_id == user.org_id and can(user.role, "task.manage"))
    if not (manager or owner):
        raise HTTPException(403, "Only the assigned person or a response manager can change this task")
    if "org_id" in body.model_fields_set and body.org_id != task.org_id:
        if not manager:
            raise HTTPException(403, "Only a response manager can move a task to another organization")
        if body.org_id and not in_response(session, incident, body.org_id):
            raise HTTPException(422, "Add this organization to the emergency room first")
        task.org_id = body.org_id
        task.assignee_id = None
    if "assignee_id" in body.model_fields_set and body.assignee_id != task.assignee_id:
        person = None
        if body.assignee_id:
            person = next((u for u in assignable(session, incident) if u.id == body.assignee_id), None)
            if person is None:
                raise HTTPException(422, "This person is not part of the response")
            notify(session, [person], f"Task assigned to you: {task.title}", incident.reference, f"/app/incidents/{incident.id}?tab=response", skip=user)
        task.assignee = person
        service.add_event(incident, user, f"Assigned “{task.title}” to {person.full_name}" if person else f"Unassigned “{task.title}”")
    if body.status:
        service.set_task_status(session, task, user, body.status)
    audit(session, user, "task.update", incident.reference, f"{task.title}: {task.status}", entity=task)
    session.commit()
    session.refresh(task)
    return out.task(task)

