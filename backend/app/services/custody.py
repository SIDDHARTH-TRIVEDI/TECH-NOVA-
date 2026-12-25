"""Chain of custody: every event is hash-linked, signed by the person acting, and recorded on the ledger.

Editing, inserting or removing an event breaks a hash or a signature, or disagrees with the ledger.
"""

import hashlib
import json
import logging
import threading
from datetime import UTC
from uuid import uuid4

from sqlalchemy import event as sql_event
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..crypto import sign, signature_valid
from ..db import write_session
from ..ledger import LedgerUnavailable, get_ledger
from ..models import CustodyEvent, Evidence, User, now

logger = logging.getLogger(__name__)
FIRST = "0" * 64


def evidence_key(evidence_id) -> bytes:
    return evidence_id.bytes.rjust(32, b"\0")


def event_key(evidence_id, number: int) -> bytes:
    return hashlib.sha256(b"custody" + evidence_id.bytes + number.to_bytes(8, "big")).digest()


def compute_hash(event: CustodyEvent) -> str:
    content = {
        "event_id": str(event.id),
        "evidence_id": str(event.evidence_id),
        "number": event.number,
        "user_id": str(event.user_id),
        "user_name": event.user_name,
        "user_role": event.user_role,
        "org_name": event.org_name,
        "action": event.action,
        "detail": event.detail,
        "created_at": event.created_at.astimezone(UTC).isoformat(timespec="microseconds"),
        "previous_hash": event.previous_hash,
        "public_key": event.public_key,
    }
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def _anchor(session: Session, row, key: bytes, sha256: str) -> None:
    """The development ledger records at once. Besu needs seconds, so the recorder does it after the commit."""
    if settings.ledger_mode == "dev":
        [receipt] = get_ledger().record(session, [(key, sha256)])
        row.ledger_mode, row.ledger_tx, row.ledger_block = "dev", receipt.tx, receipt.block
    else:
        session.info["anchor"] = True


def register(session: Session, evidence: Evidence) -> None:
    _anchor(session, evidence, evidence_key(evidence.id), evidence.sha256)


def append(session: Session, evidence: Evidence, user: User, action: str, detail: str = "", at=None) -> CustodyEvent:
    session.flush()
    # Locking the evidence row makes simultaneous events take turns.
    session.execute(select(Evidence.id).where(Evidence.id == evidence.id).with_for_update())
    last = session.execute(
        select(CustodyEvent.number, CustodyEvent.event_hash)
        .where(CustodyEvent.evidence_id == evidence.id)
        .order_by(CustodyEvent.number.desc())
        .limit(1)
    ).first()
    event = CustodyEvent(
        id=uuid4(),
        evidence_id=evidence.id,
        number=last.number + 1 if last else 1,
        user_id=user.id,
        user_name=user.full_name,
        user_role=user.role,
        org_name=user.org.name,
        action=action,
        detail=detail,
        created_at=at or now(),
        previous_hash=last.event_hash if last else FIRST,
        public_key=user.public_key,
    )
    event.event_hash = compute_hash(event)
    event.signature = sign(user.signing_key, str(user.id), event.event_hash)
    session.add(event)
    _anchor(session, event, event_key(evidence.id, event.number), event.event_hash)
    session.flush()
    return event


def load(session: Session, evidence_id) -> list[CustodyEvent]:
    query = select(CustodyEvent).where(CustodyEvent.evidence_id == evidence_id).order_by(CustodyEvent.number)
    return list(session.scalars(query.execution_options(populate_existing=True)))


def _first_problem(events: list[CustodyEvent]) -> str | None:
    previous = FIRST
    for number, event in enumerate(events, 1):
        if event.number != number:
            return f"Event {number} is missing"
        if event.previous_hash != previous or event.event_hash != compute_hash(event):
            return f"Event {number} was changed after it was recorded"
        if not signature_valid(event.public_key, event.signature, event.event_hash):
            return f"The signature on event {number} is not valid"
        previous = event.event_hash
    return None


def check(session: Session, evidence_id, events: list[CustodyEvent]) -> dict:
    """intact, waiting (newest events not on the ledger yet), tampered, or unchecked (ledger offline)."""
    if problem := _first_problem(events):
        return {"status": "tampered", "recorded": 0, "problem": problem}
    recorded = 0
    try:
        for event in reversed(events):
            if event.ledger_mode is None:
                continue
            record = get_ledger(event.ledger_mode).lookup(session, event_key(evidence_id, event.number))
            if record is None or record.sha256 != event.event_hash:
                problem = f"Event {event.number} does not match the ledger"
                return {"status": "tampered", "recorded": 0, "problem": problem}
            # Each hash covers every event before it, so the newest recorded one proves the rest.
            recorded = event.number
            break
        ledger = get_ledger(events[-1].ledger_mode if events else None)
        if ledger.lookup(session, event_key(evidence_id, len(events) + 1)):
            problem = f"Events after number {len(events)} were removed"
            return {"status": "tampered", "recorded": recorded, "problem": problem}
    except LedgerUnavailable as error:
        return {"status": "unchecked", "recorded": 0, "problem": str(error)}
    return {"status": "intact" if recorded == len(events) else "waiting", "recorded": recorded, "problem": None}


class Recorder:
    """Puts pending hashes on the blockchain in the background, retrying until it succeeds."""

    RETRY_SECONDS = 10
    BATCH = 60

    def __init__(self):
        self._wake = threading.Event()
        self._stopping = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if settings.ledger_mode != "besu":
            return
        self._stopping = False
        self._wake.set()
        self._thread = threading.Thread(target=self._run, name="ledger-recorder", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=35)

    def notify(self) -> None:
        self._wake.set()

    def _run(self) -> None:
        while not self._stopping:
            self._wake.wait(self.RETRY_SECONDS)
            self._wake.clear()
            try:
                while not self._stopping and self.record_batch():
                    pass
            except LedgerUnavailable as error:
                logger.warning("Ledger recording postponed: %s", error)
            except Exception:
                logger.exception("Ledger recording failed, will retry")

    def record_batch(self) -> int:
        """Returns how many hashes were recorded."""
        items = []
        with write_session() as session:
            for evidence in session.scalars(
                select(Evidence).where(Evidence.ledger_mode.is_(None)).limit(self.BATCH)
            ):
                items.append((Evidence, evidence.id, evidence_key(evidence.id), evidence.sha256))
            pending = select(CustodyEvent.evidence_id).where(CustodyEvent.ledger_mode.is_(None)).distinct().limit(20)
            for evidence_id in session.scalars(pending).all():
                events = load(session, evidence_id)
                if problem := _first_problem(events):
                    # Never give a changed history the ledger's approval.
                    logger.critical("Custody of %s not recorded: %s", evidence_id, problem)
                    continue
                items += [
                    (CustodyEvent, e.id, event_key(evidence_id, e.number), e.event_hash)
                    for e in events if e.ledger_mode is None
                ]
            session.rollback()
        items = items[: self.BATCH]
        if not items:
            return 0
        receipts = get_ledger("besu").record(None, [(key, sha256) for _, _, key, sha256 in items])
        with write_session() as session:
            for (model, row_id, _, _), receipt in zip(items, receipts, strict=True):
                if row := session.get(model, row_id):
                    row.ledger_mode, row.ledger_tx, row.ledger_block = "besu", receipt.tx, receipt.block
            session.commit()
        return len(items)


recorder = Recorder()


def settle(session: Session, evidence: Evidence) -> None:
    """Besu confirms new evidence within seconds. Recording it now gives a definite answer to a check."""
    if evidence.ledger_mode or settings.ledger_mode != "besu":
        return
    session.commit()  # releases the database lock, which recording needs
    try:
        while evidence.ledger_mode is None and recorder.record_batch():
            session.refresh(evidence)
            session.commit()
    except LedgerUnavailable as error:
        logger.warning("Checking without the ledger: %s", error)


@sql_event.listens_for(Session, "after_commit")
def _after_commit(session: Session) -> None:
    if session.info.pop("anchor", False):
        recorder.notify()
