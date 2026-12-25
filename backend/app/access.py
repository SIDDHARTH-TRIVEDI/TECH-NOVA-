"""Which records a user may see. Organization isolation lives here and nowhere else."""

from fastapi import HTTPException
from sqlalchemy import or_, select, true
from sqlalchemy.orm import Session

from .models import (
    EmergencyRoom,
    Evidence,
    Incident,
    Investigation,
    InvestigationIncident,
    InvestigationMember,
    IntelRecipient,
    RoomMember,
    SharedIntel,
    User,
)
from .permissions import can


def visible_incidents(user: User):
    """SQL condition for incidents the user may read in full."""
    if user.role == "admin":
        return true()
    allowed = [
        Incident.org_id == user.org_id,
        Incident.visibility == "shared",
        Incident.id.in_(
            select(EmergencyRoom.incident_id).join(RoomMember).where(RoomMember.org_id == user.org_id)
        ),
        Incident.id.in_(
            select(InvestigationIncident.incident_id)
            .join(InvestigationMember, InvestigationMember.investigation_id == InvestigationIncident.investigation_id)
            .where(InvestigationMember.user_id == user.id)
        ),
    ]
    if user.role in ("police", "analyst"):
        allowed.append(Incident.visibility == "investigators")
    return or_(*allowed)


def visible_ids(session: Session, user: User) -> set:
    return set(session.scalars(select(Incident.id).where(visible_incidents(user))))


def get_incident(session: Session, user: User, incident_id) -> Incident:
    incident = session.scalar(select(Incident).where(Incident.id == incident_id, visible_incidents(user)))
    if incident is None:  # the same answer whether it is hidden or does not exist
        raise HTTPException(404, "Incident not found, or not shared with you")
    return incident


def can_edit(user: User, incident: Incident) -> bool:
    if not can(user.role, "incident.manage"):
        return False
    return user.role in ("admin", "police") or incident.org_id == user.org_id


def get_editable_incident(session: Session, user: User, incident_id) -> Incident:
    incident = get_incident(session, user, incident_id)
    if not can_edit(user, incident):
        raise HTTPException(403, "Only the reporting organization or an investigator can change this incident")
    return incident


def visible_investigations(user: User):
    if user.role == "admin":
        return true()
    return Investigation.id.in_(
        select(InvestigationMember.investigation_id).where(InvestigationMember.user_id == user.id)
    )


def get_investigation(session: Session, user: User, investigation_id) -> Investigation:
    found = session.scalar(
        select(Investigation).where(Investigation.id == investigation_id, visible_investigations(user))
    )
    if found is None or not can(user.role, "investigation.view"):
        raise HTTPException(404, "Investigation not found, or you are not assigned to it")
    return found


def visible_evidence(user: User):
    if user.role == "admin":
        return true()
    lab = Evidence.investigation_id.is_(None) & (Evidence.uploader_id == user.id)
    if not can(user.role, "evidence.view"):
        return lab  # the integrity lab is open to everyone, for their own files
    return lab | Evidence.investigation_id.in_(
        select(InvestigationMember.investigation_id).where(InvestigationMember.user_id == user.id)
    )


def get_evidence(session: Session, user: User, evidence_id) -> Evidence:
    found = session.scalar(select(Evidence).where(Evidence.id == evidence_id, visible_evidence(user)))
    if found is None:
        raise HTTPException(404, "Evidence not found, or you are not authorized to see it")
    return found


def visible_intel(user: User):
    if user.role == "admin":
        return true()
    shared = SharedIntel.revoked_at.is_(None) & (
        (SharedIntel.scope == "all")
        | SharedIntel.id.in_(
            select(IntelRecipient.intel_id).where(
                IntelRecipient.org_id == user.org_id, IntelRecipient.revoked_at.is_(None)
            )
        )
    )
    return (SharedIntel.org_id == user.org_id) | shared


def visible_rooms(user: User):
    if user.role == "admin":
        return true()
    return (EmergencyRoom.created_by_id == user.id) | EmergencyRoom.id.in_(
        select(RoomMember.room_id).where(RoomMember.org_id == user.org_id)
    )


def get_room(session: Session, user: User, room_id) -> EmergencyRoom:
    found = session.scalar(select(EmergencyRoom).where(EmergencyRoom.id == room_id, visible_rooms(user)))
    if found is None:
        raise HTTPException(404, "Room not found, or your organization is not part of it")
    return found
