import hashlib
import json
import logging
from contextvars import ContextVar

from sqlalchemy import Text, event, inspect, select, text
from sqlalchemy.orm import Session

from .db import IS_SQLITE
from .models import AuditLog, User, now

logger = logging.getLogger(__name__)
client_ip: ContextVar[str] = ContextVar("client_ip", default="")
request_id: ContextVar[str] = ContextVar("request_id", default="")
FIRST = "0" * 64
MODULES = {
    "auth": "authentication", "user": "administration", "org": "administration", "settings": "administration", "copilot": "intelligence",
    "intel": "intelligence", "alert": "intelligence", "incident": "incidents", "response": "incidents", "task": "incidents",
    "investigation": "investigations", "report": "investigations", "evidence": "evidence", "lab": "evidence", "custody": "evidence",
    "chain": "blockchain", "wallet": "blockchain", "room": "emergency", "datalab": "data_lab", "demo": "demo",
}
DETAILS = ("module", "entity_type", "entity_id", "changes", "request_id", "tx_hash")
# Only the fact that these changed is written down, never a value.
SECRET = {"password_hash", "signing_key", "google_sub"}
UNIMPORTANT = {"updated_at", "session_version"}
MAX_OBJECTS, MAX_VALUE = 20, 200


def _shown(column, value):
    """Short values as they are. Long texts can hold confidential case content, so only their length is noted."""
    if column.name in SECRET:
        return "(hidden)"
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, dict | list):
        text_value = json.dumps(value, default=str, ensure_ascii=False)
        return text_value if len(text_value) <= MAX_VALUE else f"({len(text_value)} characters)"
    if isinstance(column.type, Text):
        return f"({len(value)} characters)"
    return (value.isoformat() if hasattr(value, "isoformat") else str(value))[:MAX_VALUE]


@event.listens_for(Session, "after_flush")
def _collect_changes(session: Session, _) -> None:
    """Remembers previous and new values until the next audit entry of the same transaction."""
    for item in session.dirty:
        state = inspect(item)
        fields = {}
        for attribute in state.mapper.column_attrs:
            history, column = state.attrs[attribute.key].history, attribute.columns[0]
            if history.has_changes() and column.name not in UNIMPORTANT:
                fields[column.name] = [_shown(column, side[0]) if side else None for side in (history.deleted, history.added)]
        if fields:
            earlier = session.info.setdefault("changes", {}).setdefault((item.__tablename__, state.identity), {})
            for name, (old, new) in fields.items():
                earlier[name] = [earlier[name][0] if name in earlier else old, new]


@event.listens_for(Session, "after_commit")
@event.listens_for(Session, "after_rollback")
def _forget_changes(session: Session) -> None:
    session.info.pop("changes", None)


def _identity(entity) -> tuple[str, str]:
    if isinstance(entity, tuple):
        return entity[0], str(entity[1])
    return entity.__tablename__, "/".join(str(part) for part in inspect(entity).identity)


def take_turns(session: Session, name: str) -> None:
    """Serialize numbering across transactions. SQLite writers already take turns."""
    if not IS_SQLITE:
        key = int.from_bytes(hashlib.sha256(name.encode()).digest()[:7], "big")
        session.execute(text("select pg_advisory_xact_lock(:key)"), {"key": key})


def next_number(session: Session, model) -> int:
    take_turns(session, model.__tablename__)
    return (session.scalar(select(model.number).order_by(model.number.desc()).limit(1)) or 0) + 1


def compute_hash(entry: AuditLog) -> str:
    content = [
        entry.id, str(entry.user_id), entry.user_label, str(entry.org_id), entry.action, entry.outcome,
        entry.target, entry.detail, entry.ip, entry.created_at.isoformat(timespec="microseconds"), entry.previous_hash,
    ]
    if details := {name: value for name in DETAILS if (value := getattr(entry, name)) is not None}:
        content.append(json.dumps(details, sort_keys=True))
    return hashlib.sha256(json.dumps(content).encode()).hexdigest()


def audit(session: Session, user: User | None, action: str, target="", detail="", outcome="success", label="", entity=None, tx: str | None = None) -> None:
    """Add an entry to the caller's transaction. Call it last, just before committing.

    `entity` is the record it is about (or its table and ID), `tx` the hash of its blockchain transaction.
    """
    session.flush()
    changed = session.info.pop("changes", {})
    changes = [{"type": table, "id": "/".join(map(str, key)), "fields": fields} for (table, key), fields in list(changed.items())[:MAX_OBJECTS]]
    if len(changed) > MAX_OBJECTS:
        changes.append({"more": len(changed) - MAX_OBJECTS})
    entity_type, entity_id = _identity(entity) if entity is not None else (None, None)
    take_turns(session, "audit_logs")
    last = session.execute(select(AuditLog.id, AuditLog.entry_hash).order_by(AuditLog.id.desc()).limit(1)).first()
    entry = AuditLog(
        id=last.id + 1 if last else 1,
        user_id=user.id if user else None,
        user_label=f"{user.full_name} ({user.role})" if user else label[:200] or "Anonymous",
        org_id=user.org_id if user else None,
        action=action,
        outcome=outcome,
        target=str(target)[:120],
        detail=detail[:1000],
        ip=client_ip.get(),
        created_at=now(),
        previous_hash=last.entry_hash if last else FIRST,
        module=MODULES.get(action.split(".")[0], action.split(".")[0])[:20],
        entity_type=entity_type,
        entity_id=entity_id,
        changes=changes or None,
        request_id=request_id.get() or None,
        tx_hash=tx,
    )
    entry.entry_hash = compute_hash(entry)
    session.add(entry)
    session.flush()


def _broken(entries: int, problem: str) -> dict:
    logger.critical("The audit log is damaged: %s", problem)
    return {"intact": False, "entries": entries, "problem": problem}


def check_chain(session: Session) -> dict:
    previous, count = FIRST, 0
    for entry in session.scalars(select(AuditLog).order_by(AuditLog.id).execution_options(yield_per=500)):
        count += 1
        if entry.id != count:
            return _broken(count - 1, f"Entry {count} is missing")
        if entry.previous_hash != previous or entry.entry_hash != compute_hash(entry):
            return _broken(count, f"Entry {entry.id} was changed")
        previous = entry.entry_hash
    return {"intact": True, "entries": count, "problem": None}
