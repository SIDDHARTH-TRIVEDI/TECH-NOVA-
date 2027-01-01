import hashlib
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import indicators as ioc
from ..audit import audit, next_number
from ..geo import locate
from ..models import Incident, IncidentEvent, ResponsePlan, ResponseTask, User, now
from ..text import plural
from . import correlation, early_warning, playbooks
from .system import get_settings, notify


def add_event(incident: Incident, user: User, text: str, kind="change", at: datetime | None = None) -> None:
    incident.events.append(IncidentEvent(user=user, kind=kind, text=text, created_at=at or now()))


def make_plan(session: Session, incident: Incident, user: User) -> ResponsePlan:
    content = playbooks.build(incident)
    plan = ResponsePlan(
        incident=incident, assessment=content["assessment"], teams=content["teams"],
        engine="Response playbooks (rule-based, no AI model)", uses_ai=False,
    )
    session.add(plan)
    session.add_all(ResponseTask(incident=incident, org_id=incident.org_id, **task) for task in content["tasks"])
    add_event(incident, user, f"Generated a response plan with {len(content['tasks'])} tasks")
    session.flush()
    return plan


def create(session: Session, user: User, data: dict, extra_indicators: list[dict] = (), origin="live", quiet=False, extract=True, link=True, plan=True) -> Incident:
    """Save an incident, then link indicators, look for related incidents and prepare the response.
    extract=False takes only the given indicators. link=False leaves the comparison to correlation.refresh_many. plan=False prepares no response."""
    fields = dict(data)
    created_at = fields.pop("created_at", None) or now()
    org = fields.pop("org", None) or user.org
    incident = Incident(
        number=next_number(session, Incident), reporter=user, org=org, origin=origin,
        created_at=created_at, updated_at=created_at, **fields,
    )
    lat, lng = locate(incident.state, incident.city)
    # A small fixed offset keeps markers in the same city apart. Positions are approximate by design.
    spread = hashlib.sha256(f"{incident.number}{incident.city}".encode()).digest()
    incident.lat = round(lat + (spread[0] / 255 - 0.5) * 0.7, 4)
    incident.lng = round(lng + (spread[1] / 255 - 0.5) * 0.7, 4)
    session.add(incident)
    add_event(incident, user, f"Reported the incident with {incident.severity} severity", at=created_at)
    session.flush()

    text = f"{incident.title}\n{incident.description}"
    added = correlation.attach(session, incident, [*extra_indicators, *(ioc.extract(text) if extract else ())])
    if added:
        add_event(incident, user, f"Recorded {plural(len(added), 'indicator')}", at=created_at)
    links = correlation.refresh(session, incident) if link else ()
    if links:
        add_event(incident, user, f"Found {plural(len(links), 'possibly related incident')}", at=created_at)
    if plan and get_settings(session)["auto_response_plan"]:
        make_plan(session, incident, user)
    if not quiet:
        if incident.severity in ("high", "critical") and origin != "test":
            query = select(User).where(User.role.in_(("admin", "police")))
            people = session.scalars(query) if incident.visibility != "organization" else session.scalars(query.where(User.role == "admin"))
            notify(session, people, f"{incident.severity.title()} incident: {incident.reference}", incident.title,
                   f"/app/incidents/{incident.id}", skip=user)
        if origin == "live":
            early_warning.run(session)
        audit(session, user, "incident.create", incident.reference, incident.title, entity=incident)
    session.flush()
    return incident


def add_indicators(session: Session, incident: Incident, user: User, items: list[dict]) -> int:
    added = correlation.attach(session, incident, items)
    if added:
        add_event(incident, user, "Added indicators: " + ", ".join(ioc.defang(i.value) for i in added)[:800])
        correlation.refresh(session, incident)
        if incident.origin == "live":
            early_warning.run(session)
    return len(added)


def set_task_status(session: Session, task: ResponseTask, user: User, status: str) -> None:
    if status == task.status:
        return
    task.status = status
    done = status == "done"
    task.completed_by, task.completed_at = (user, now()) if done else (None, None)
    label = {"done": "Completed", "in_progress": "Started", "pending": "Reopened"}[status]
    add_event(task.incident, user, f"{label} task: {task.title}")
    if done and task.incident.status == "open":
        task.incident.status = "investigating"
        add_event(task.incident, user, "Changed status from open to investigating")


def progress(tasks: list[ResponseTask]) -> dict:
    done = sum(t.status == "done" for t in tasks)
    return {"done": done, "total": len(tasks), "percent": round(100 * done / len(tasks)) if tasks else 0}
