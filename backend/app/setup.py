"""The first administrator, created on the website or on the command line."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .audit import audit
from .config import settings
from .crypto import new_signing_key
from .models import Organization, User
from .security import hash_password


def needed(session: Session) -> bool:
    """Only outside demo mode, and only until a real account exists."""
    return not settings.demo_mode and session.scalar(select(User.id).where(User.is_demo.is_(False)).limit(1)) is None


def create_administrator(session: Session, email: str, password: str, name: str, org_name: str, state: str = "Delhi", city: str = "", source: str = "Command line") -> User:
    org = session.scalar(select(Organization).where(Organization.name == org_name))
    if org is None:
        org = Organization(name=org_name, kind="government", state=state, city=city, contact_email=email)
    user_id = uuid.uuid4()
    public_key, signing_key = new_signing_key(str(user_id))
    user = User(id=user_id, email=email, full_name=name, title="Administrator", role="admin", org=org, password_hash=hash_password(password),
                public_key=public_key, signing_key=signing_key)
    session.add(user)
    audit(session, None, "auth.create_admin", email, label=source, entity=user)
    return user
