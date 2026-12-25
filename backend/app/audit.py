import hashlib
import json
from contextvars import ContextVar

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .db import IS_SQLITE
from .models import AuditLog, User, now

client_ip: ContextVar[str] = ContextVar("client_ip", default="")
FIRST = "0" * 64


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
    return hashlib.sha256(json.dumps(content).encode()).hexdigest()


def audit(session: Session, user: User | None, action: str, target="", detail="", outcome="success", label="") -> None:
    """Add an entry to the caller's transaction. Call it last, just before committing."""
    session.flush()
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
    )
    entry.entry_hash = compute_hash(entry)
    session.add(entry)
    session.flush()


def check_chain(session: Session) -> dict:
    previous, count = FIRST, 0
    for entry in session.scalars(select(AuditLog).order_by(AuditLog.id).execution_options(yield_per=500)):
        count += 1
        if entry.id != count:
            return {"intact": False, "entries": count - 1, "problem": f"Entry {count} is missing"}
        if entry.previous_hash != previous or entry.entry_hash != compute_hash(entry):
            return {"intact": False, "entries": count, "problem": f"Entry {entry.id} was changed"}
        previous = entry.entry_hash
    return {"intact": True, "entries": count, "problem": None}
