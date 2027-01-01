"""Organizations, users, audit log and settings."""

import csv
import io
import json
import secrets
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .. import out
from ..ai import providers
from ..audit import DETAILS, audit, check_chain
from ..config import settings
from ..crypto import new_signing_key
from ..db import Db
from ..deps import CurrentUser, allow, get_or_404
from ..fields import Email, Line, Name, NewPassword, OrgKind, RoleKey, State, Visibility
from ..ledger import get_ledger
from ..models import AuditLog, Incident, Organization, User, now
from ..permissions import PERMISSIONS, ROLES, can
from ..security import hash_password
from ..services import google
from ..services.system import get_settings, save_settings

router = APIRouter(prefix="/api", tags=["Administration"])
# Accounts of these organizations may hold the national roles.
ROLE_ORGS = {"admin": {"government"}, "police": {"police", "government"}, "forensic": {"forensic_lab", "police", "government"}, "legal": {"judiciary", "government"}}


class OrgIn(BaseModel):
    name: Annotated[Name, Field(max_length=120)]
    kind: OrgKind
    state: State
    city: Annotated[Line, Field(max_length=60)] = ""
    contact_email: Email | None = None


class OrgPatch(BaseModel):
    name: Name | None = None
    state: State | None = None
    city: Annotated[Line, Field(max_length=60)] | None = None
    contact_email: Email | None = None
    active: bool | None = None


class UserIn(BaseModel):
    email: Email
    full_name: Name
    title: Annotated[Line, Field(max_length=100)] = ""
    role: RoleKey
    org_id: uuid.UUID
    password: NewPassword | None = None  # not needed for somebody who signs in with Google


class UserPatch(BaseModel):
    full_name: Name | None = None
    title: Annotated[Line, Field(max_length=100)] | None = None
    role: RoleKey | None = None
    active: bool | None = None
    password: NewPassword | None = None


class SettingsIn(BaseModel):
    max_upload_mb: Annotated[int, Field(ge=1, le=500)] | None = None
    auto_response_plan: bool | None = None
    default_visibility: Visibility | None = None
    announcement: Annotated[Line, Field(max_length=200)] | None = None


@router.get("/organizations")
def list_orgs(session: Db, user: CurrentUser):
    detailed = can(user.role, "org.manage")
    people = dict(session.execute(select(User.org_id, func.count()).where(User.active).group_by(User.org_id)).all())
    incidents = dict(session.execute(select(Incident.org_id, func.count()).where(Incident.origin != "test").group_by(Incident.org_id)).all())
    return [
        out.org(o) | {"active": o.active} | ({"contact_email": o.contact_email, "users": people.get(o.id, 0), "incidents": incidents.get(o.id, 0)}
                                             if detailed or o.id == user.org_id else {})
        for o in session.scalars(select(Organization).order_by(Organization.name)) if o.active or detailed
    ]


@router.post("/organizations", status_code=201)
def create_org(body: OrgIn, session: Db, user: allow("org.manage")):
    if session.scalar(select(Organization.id).where(func.lower(Organization.name) == body.name.lower())):
        raise HTTPException(409, "An organization with this name already exists")
    org = Organization(**body.model_dump(exclude={"contact_email"}), contact_email=body.contact_email or "")
    session.add(org)
    audit(session, user, "org.create", body.name, entity=org)
    session.commit()
    return out.org(org)


@router.patch("/organizations/{org_id}")
def update_org(org_id: uuid.UUID, body: OrgPatch, session: Db, user: allow("org.manage")):
    org = get_or_404(session, Organization, org_id, "Organization")
    changes = body.model_dump(exclude_none=True)
    if changes.get("active") is False and org.id == user.org_id:
        raise HTTPException(400, "You cannot deactivate your own organization")
    if "name" in changes and session.scalar(select(Organization.id).where(func.lower(Organization.name) == changes["name"].lower(), Organization.id != org.id)):
        raise HTTPException(409, "An organization with this name already exists")
    for field, value in changes.items():
        setattr(org, field, value)
    audit(session, user, "org.update", org.name, ", ".join(changes), entity=org)
    session.commit()
    return out.org(org) | {"active": org.active}


def account(u: User) -> dict:
    return out.person(u) | {"email": u.email, "active": u.active, "created_at": u.created_at, "must_change_password": u.must_change_password, "google": bool(u.google_sub)}


def check_role(role: str, org: Organization) -> None:
    if org.kind not in ROLE_ORGS.get(role, {org.kind}):
        kinds = " or ".join(sorted(k.replace("_", " ") for k in ROLE_ORGS[role]))
        raise HTTPException(422, f"The role {ROLES[role][0]} is only for organizations of type {kinds}")


@router.get("/users")
def list_users(session: Db, user: allow("user.manage")):
    return [account(u) for u in session.scalars(select(User).order_by(User.full_name))]


@router.post("/users", status_code=201)
def create_user(body: UserIn, session: Db, user: allow("user.manage")):
    org = get_or_404(session, Organization, body.org_id, "Organization")
    if org.dataset_id:
        raise HTTPException(422, "This organization belongs to a Data Lab dataset and disappears with it. Choose another one")
    check_role(body.role, org)
    if not body.password and not google.enabled():
        raise HTTPException(422, "Enter a first password")
    if session.scalar(select(User.id).where(User.email == body.email)):
        raise HTTPException(409, "This email already has an account")
    person_id = uuid.uuid4()
    public_key, signing_key = new_signing_key(str(person_id))
    person = User(id=person_id, email=body.email, full_name=body.full_name, title=body.title, role=body.role, org=org,
                  password_hash=hash_password(body.password or secrets.token_hex(32)), must_change_password=bool(body.password), public_key=public_key, signing_key=signing_key)
    session.add(person)
    audit(session, user, "user.create", body.email, f"{body.role}, {org.name}", entity=person)
    session.commit()
    return account(person)


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: UserPatch, session: Db, user: allow("user.manage")):
    if user_id == user.id:
        raise HTTPException(400, "You cannot change your own account here")  # so one active administrator always remains
    person = get_or_404(session, User, user_id, "User")
    if person.is_demo and settings.demo_mode and (body.password or body.role or body.active is False):
        raise HTTPException(403, "Demo accounts stay fixed, so every evaluator can sign in. Create a new user to try this")
    changes = body.model_dump(exclude_none=True)
    if body.role:
        check_role(body.role, person.org)
    if password := changes.pop("password", None):
        person.password_hash, person.must_change_password = hash_password(password), True
    for field, value in changes.items():
        setattr(person, field, value)
    if password or body.active is False or body.role:
        person.session_version += 1
    audit(session, user, "user.update", person.email, ", ".join([*changes, *(["password"] if password else [])]), entity=person)
    session.commit()
    return account(person)


@router.get("/roles")
def roles(user: CurrentUser):
    return [{"key": key, "label": label, "description": text, "permissions": sorted(PERMISSIONS[key])} for key, (label, text, _) in ROLES.items()]


def audit_query(q: str, action: str, outcome: str, days: int):
    query = select(AuditLog).order_by(AuditLog.id.desc())
    if q := q.replace("\0", "").strip():
        text = f"%{q}%"
        query = query.where(AuditLog.user_label.ilike(text) | AuditLog.target.ilike(text) | AuditLog.detail.ilike(text))
    if action:
        query = query.where(AuditLog.action.startswith(action, autoescape=True))
    if outcome:
        query = query.where(AuditLog.outcome == outcome)
    if days:
        query = query.where(AuditLog.created_at >= now() - timedelta(days=days))
    return query


Filter = Annotated[str, Query(max_length=100)]


@router.get("/audit")
def audit_log(session: Db, user: allow("audit.view"), q: Filter = "", action: Filter = "", outcome: Filter = "",
              days: Annotated[int, Query(ge=0, le=3650)] = 0, page: Annotated[int, Query(ge=1)] = 1):
    query = audit_query(q, action, outcome, days)
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    items = session.scalars(query.offset((page - 1) * 50).limit(50))
    return {"total": total, "page": page, "pages": max(1, -(-total // 50)), "items": [
        {"id": a.id, "user": a.user_label, "action": a.action, "outcome": a.outcome, "target": a.target, "detail": a.detail,
         "ip": a.ip, "created_at": a.created_at, "entry_hash": a.entry_hash} | {name: getattr(a, name) for name in DETAILS} for a in items]}


@router.get("/audit/check", summary="Check that no earlier entry was changed or removed")
def audit_check(session: Db, user: allow("audit.view")):
    return check_chain(session)


@router.get("/audit/export.csv")
def audit_export(session: Db, user: allow("audit.view"), q: Filter = "", action: Filter = "", outcome: Filter = "", days: int = 0):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ID", "Time (UTC)", "User", "Action", "Outcome", "Target", "Detail", "IP", "Hash", "Module", "Entity type", "Entity ID", "Changes", "Request ID", "Transaction"])
    for a in session.scalars(audit_query(q, action, outcome, days).limit(10_000)):
        row = [str(a.id), a.created_at.isoformat(), a.user_label, a.action, a.outcome, a.target, a.detail, a.ip, a.entry_hash, a.module or "", a.entity_type or "", a.entity_id or "",
               json.dumps(a.changes, ensure_ascii=False) if a.changes else "", a.request_id or "", a.tx_hash or ""]
        writer.writerow(["'" + c if c[:1] in ("=", "+", "-", "@", "\t", "\r") else c for c in row])
    return Response("\ufeff" + buffer.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="sentinel-audit.csv"'})


@router.get("/settings")
def read_settings(session: Db, user: CurrentUser):
    ledger = get_ledger()
    general = get_settings(session)
    return {
        "general": general if can(user.role, "settings.manage") else {k: general[k] for k in ("max_upload_mb", "default_visibility", "announcement")},
        "ai": providers.describe(),
        "ledger": {"mode": ledger.mode, "label": ledger.label, "is_blockchain": ledger.is_blockchain} | ledger.status(session),
        "database": {"d1": "Cloudflare D1", "postgres": "PostgreSQL", "sqlite": "SQLite (local development)"}[settings.database_backend],
        "storage": "Local vault, AES-256-GCM encrypted", "demo_mode": settings.demo_mode, "session_hours": settings.session_hours,
    }


@router.patch("/settings")
def update_settings(body: SettingsIn, session: Db, user: allow("settings.manage")):
    changes = body.model_dump(exclude_none=True)
    result = save_settings(session, changes)
    audit(session, user, "settings.update", detail=", ".join(f"{k}={v}" for k, v in changes.items()))
    session.commit()
    return result
