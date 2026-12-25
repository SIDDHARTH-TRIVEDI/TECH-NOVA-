"""Settings that administrators can change while the system runs."""

from sqlalchemy.orm import Session

from ..config import settings
from ..models import Notification, SystemSetting, User

DEFAULTS = {
    "max_upload_mb": settings.max_upload_mb,
    "auto_response_plan": True,
    "default_visibility": "investigators",
    "announcement": "",
}


def get_settings(session: Session) -> dict:
    row = session.get(SystemSetting, "general")
    return DEFAULTS | (row.value if row else {})


def save_settings(session: Session, changes: dict) -> dict:
    row = session.get(SystemSetting, "general")
    if row is None:
        row = SystemSetting(key="general", value={})
        session.add(row)
    row.value = row.value | changes  # a new object, so the change is noticed
    session.flush()
    return get_settings(session)


def notify(session: Session, users, title: str, body="", link="", skip=None) -> None:
    for user in {u.id: u for u in users if u and u.active}.values():
        if skip is None or user.id != skip.id:
            session.add(Notification(user_id=user.id, title=title[:200], body=body[:500], link=link))


def display_name(user: User) -> str:
    return f"{user.full_name}, {user.org.name}"
