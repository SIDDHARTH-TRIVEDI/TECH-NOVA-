import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import out
from ..access import get_incident, get_room, visible_rooms
from ..audit import audit, next_number
from ..db import Db
from ..deps import allow, get_or_404
from ..fields import Body, Line, Text, Title
from ..models import EmergencyRoom, Organization, ResponseTask, RoomMember, RoomUpdate, User, now
from ..permissions import can
from ..services import incidents as incident_service
from ..services.system import notify
from .incidents import incident_tasks

router = APIRouter(prefix="/api/rooms", tags=["Emergency coordination"])


class MemberIn(BaseModel):
    org_id: uuid.UUID
    responsibility: Annotated[Line, Field(max_length=300)] = ""


class RoomIn(BaseModel):
    name: Title
    objective: Text = ""
    incident_id: uuid.UUID
    members: list[MemberIn] = Field(min_length=1, max_length=50)


class UpdateIn(BaseModel):
    text: Body


def manageable(session, user: User, room_id) -> EmergencyRoom:
    room = get_room(session, user, room_id)
    if not can(user.role, "room.manage"):
        raise HTTPException(403, "Only administrators and police investigators can manage rooms")
    return room


def activity(room: EmergencyRoom, user: User, text: str) -> None:
    room.updates.append(RoomUpdate(user=user, kind="activity", text=text))


def tell_members(session, room: EmergencyRoom, user: User, title: str, body: str) -> None:
    orgs = [m.org_id for m in room.members]
    people = [u for u in session.scalars(select(User).where(User.org_id.in_(orgs))) if can(u.role, "room.view")]
    notify(session, people, title, body, f"/app/emergency/{room.id}", skip=user)


@router.get("")
def list_rooms(session: Db, user: allow("room.view")):
    rooms = session.scalars(select(EmergencyRoom).where(visible_rooms(user)).order_by(EmergencyRoom.number.desc())).unique()
    return [out.room(r, incident_tasks(session, r.incident_id)) for r in rooms if r.incident.origin != "test"]


@router.post("", status_code=201)
def open_room(body: RoomIn, session: Db, user: allow("room.manage")):
    incident = get_incident(session, user, body.incident_id)
    if session.scalar(select(EmergencyRoom.id).where(EmergencyRoom.incident_id == incident.id, EmergencyRoom.status == "active").limit(1)):
        raise HTTPException(409, "This incident already has an active room")
    chosen = {m.org_id: m.responsibility for m in body.members}
    chosen.setdefault(user.org_id, "Coordinates the response")
    chosen.setdefault(incident.org_id, "Affected organization")
    orgs = session.scalars(select(Organization).where(Organization.id.in_(chosen), Organization.active)).all()
    if len(orgs) != len(chosen):
        raise HTTPException(422, "One of the selected organizations is not available")
    room = EmergencyRoom(number=next_number(session, EmergencyRoom), name=body.name, objective=body.objective, incident=incident,
                         created_by=user, members=[RoomMember(org=o, responsibility=chosen[o.id]) for o in orgs])
    session.add(room)
    activity(room, user, "Opened the room with " + ", ".join(o.name for o in orgs))
    incident_service.add_event(incident, user, f"Opened emergency room {room.reference}")
    session.flush()
    tell_members(session, room, user, f"Emergency room opened: {room.reference}", room.name)
    audit(session, user, "room.open", room.reference, room.name, entity=room)
    session.commit()
    return out.room(room, incident_tasks(session, incident.id))


@router.get("/{room_id}")
def read_room(room_id: uuid.UUID, session: Db, user: allow("room.view")):
    room = get_room(session, user, room_id)
    tasks = incident_tasks(session, room.incident_id)
    return out.room(room, tasks) | {
        "tasks": [out.task(t) for t in tasks],
        "updates": [{"id": u.id, "kind": u.kind, "text": u.text, "user": out.person(u.user), "created_at": u.created_at} for u in room.updates],
        "can_manage": can(user.role, "room.manage"), "can_post": room.status == "active",
    }


@router.post("/{room_id}/updates", status_code=201)
def post_update(room_id: uuid.UUID, body: UpdateIn, session: Db, user: allow("room.view")):
    room = get_room(session, user, room_id)
    if room.status != "active":
        raise HTTPException(409, "This room is closed")
    room.updates.append(RoomUpdate(user=user, text=body.text))
    session.commit()
    return {"ok": True}


@router.put("/{room_id}/members", summary="Add an organization or change its responsibility")
def set_member(room_id: uuid.UUID, body: MemberIn, session: Db, user: allow("room.manage")):
    room = manageable(session, user, room_id)
    if room.status != "active":
        raise HTTPException(409, "This room is closed")
    org = get_or_404(session, Organization, body.org_id, "Organization")
    member = next((m for m in room.members if m.org_id == org.id), None)
    if member:
        member.responsibility = body.responsibility
        activity(room, user, f"{org.name}: {body.responsibility or 'no responsibility set'}")
    else:
        room.members.append(RoomMember(org=org, responsibility=body.responsibility))
        activity(room, user, f"Added {org.name}")
        session.flush()
        tell_members(session, room, user, f"Your organization joined {room.reference}", room.name)
    audit(session, user, "room.member", room.reference, org.name, entity=room)
    session.commit()
    return {"ok": True}


@router.delete("/{room_id}/members/{org_id}")
def remove_member(room_id: uuid.UUID, org_id: uuid.UUID, session: Db, user: allow("room.manage")):
    room = manageable(session, user, room_id)
    member = next((m for m in room.members if m.org_id == org_id), None)
    if member is None:
        raise HTTPException(404, "This organization is not in the room")
    if org_id in (room.incident.org_id, room.created_by.org_id):
        raise HTTPException(409, "The affected organization and the coordinator stay in the room")
    if session.scalar(select(ResponseTask.id).where(ResponseTask.incident_id == room.incident_id, ResponseTask.org_id == org_id, ResponseTask.status != "done").limit(1)):
        raise HTTPException(409, "This organization still has open tasks. Finish or move them first")
    room.members.remove(member)
    activity(room, user, f"Removed {member.org.name}")
    audit(session, user, "room.member_remove", room.reference, member.org.name, entity=room)
    session.commit()
    return {"ok": True}


@router.post("/{room_id}/close")
def close_room(room_id: uuid.UUID, session: Db, user: allow("room.manage")):
    room = manageable(session, user, room_id)
    if room.status == "closed":
        raise HTTPException(409, "This room is already closed")
    room.status, room.closed_at = "closed", now()
    done = incident_service.progress(incident_tasks(session, room.incident_id))
    activity(room, user, f"Closed the room with {done['done']} of {done['total']} tasks finished")
    incident_service.add_event(room.incident, user, f"Closed emergency room {room.reference}")
    audit(session, user, "room.close", room.reference, entity=room)
    session.commit()
    return {"ok": True}
