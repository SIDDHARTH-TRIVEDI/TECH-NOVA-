"""Evidence vault operations. Each one adds a custody event in the same transaction."""

import uuid
from datetime import datetime
from typing import BinaryIO

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import crypto
from ..audit import audit, next_number
from ..db import outcome_unknown
from ..ledger import LedgerUnavailable, get_ledger
from ..models import (
    CustodyTransfer,
    Evidence,
    EvidenceVerification,
    Investigation,
    InvestigationNote,
    Notification,
    User,
    now,
)
from ..permissions import can
from . import custody, files
from .system import get_settings


def log_activity(session: Session, investigation: Investigation | None, user: User, text: str) -> None:
    if investigation:
        session.add(InvestigationNote(investigation_id=investigation.id, user=user, kind="activity", text=text))


def create(
    session: Session, user: User, investigation: Investigation | None, stream: BinaryIO, size: int, name: str,
    description="", source="", collected_at: datetime | None = None, origin="live", dataset_id=None,
) -> Evidence:
    if investigation and investigation.status == "closed":
        raise HTTPException(409, "The investigation is closed, so evidence can no longer be added")
    name = files.safe_name(name)
    try:
        kind = files.check(name, stream, size, get_settings(session)["max_upload_mb"])
    except files.FileRejected as error:
        raise HTTPException(422, str(error)) from None
    number = next_number(session, Evidence)
    evidence_id = uuid.uuid4()
    sha256, stored = crypto.store(str(evidence_id), stream)
    try:
        evidence = Evidence(
            id=evidence_id, number=number, investigation_id=investigation.id if investigation else None,
            filename=name, kind=kind, description=description, source=source, collected_at=collected_at or now(),
            size=stored, sha256=sha256, uploader=user, custodian=user, origin=origin, dataset_id=dataset_id, created_at=now(),
        )
        session.add(evidence)
        session.flush()
        custody.append(session, evidence, user, "submitted", f"{name}, {stored:,} bytes")
        custody.append(session, evidence, user, "hash_generated", f"SHA-256 {sha256}")
        custody.register(session, evidence)
        custody.append(session, evidence, user, "integrity_registered", f"Sent to: {get_ledger().label}")
        log_activity(session, investigation, user, f"Added evidence {evidence.reference} ({name})")
        audit(session, user, "evidence.upload", evidence.reference, name, entity=evidence)
        session.commit()
    except BaseException as error:
        session.rollback()
        if not outcome_unknown(error):  # otherwise the record may exist, and it needs its file
            crypto.discard(str(evidence_id))
        raise
    return evidence


def _registry_hash(session: Session, evidence: Evidence) -> tuple[str | None, bool]:
    """The hash registered with a wallet, read from the smart contract, and whether it could not be read."""
    if not get_ledger().is_blockchain:
        return None, False
    from ..chain import contracts

    try:
        sha256, _, at = contracts.read(session, contracts.EVIDENCE, "getEvidence", custody.evidence_key(evidence.id))
    except contracts.NotReady:  # not deployed yet, so nothing can be registered there
        return None, False
    except LedgerUnavailable:
        return None, True
    return (sha256.hex() if at else None), False


def verify(session: Session, evidence: Evidence, user: User, submitted: tuple[str, str] | None = None) -> EvidenceVerification:
    """Compare a file with the hash recorded at intake: the stored original, or a file someone submitted."""
    custody.settle(session, evidence)
    problem = None
    if submitted:
        name, computed = submitted
    else:
        name = ""
        try:
            computed = crypto.hash_stored(str(evidence.id))
        except crypto.VaultError as error:
            computed, problem = None, str(error)
    on_ledger, offline = None, False
    if evidence.ledger_mode:
        try:
            record = get_ledger(evidence.ledger_mode).lookup(session, custody.evidence_key(evidence.id))
            on_ledger = record.sha256 if record else None
        except LedgerUnavailable:
            offline = True
    in_registry, registry_offline = _registry_hash(session, evidence)
    offline = offline or registry_offline

    if computed != evidence.sha256:
        result = "fail"
        explanation = f"{problem or 'The file is different from the one originally recorded'}. The hashes do not match."
    elif on_ledger and on_ledger != computed:
        result = "fail"
        explanation = "The file matches the database but not the ledger, so the database record may have been changed."
    elif in_registry and in_registry != computed:
        result = "fail"
        explanation = "The file matches the database but not the hash that an investigator registered with their wallet."
    elif on_ledger is None and in_registry is None:
        result = "unconfirmed"
        explanation = "The file matches the database record. " + (
            "The ledger could not be reached to confirm it." if offline else "The ledger has not confirmed this record yet."
        )
    else:
        result = "pass"
        explanation = "The file is identical to the one originally recorded. The database and ledger agree."
    outcome_on_chain = None
    if get_ledger().is_blockchain:  # a word about the blockchain only where one was asked
        outcome_on_chain = {"fail": "tampered", "pass": "verified"}.get(result, "error" if offline else "not_registered")

    verification = EvidenceVerification(
        evidence_id=evidence.id, user=user, method="submitted" if submitted else "stored", submitted_name=name[:200],
        computed_sha256=computed, recorded_sha256=evidence.sha256, ledger_sha256=on_ledger, result=result,
        registry_sha256=in_registry, outcome=outcome_on_chain,
        explanation=explanation, created_at=now(),
    )
    session.add(verification)
    if not submitted:  # a submitted copy says nothing about the original
        evidence.status = {"pass": "verified", "fail": "mismatch"}.get(result, evidence.status)
        evidence.last_verified_at = verification.created_at
    subject = f"Submitted file “{name}”" if submitted else "Stored original"
    outcome = {"pass": "integrity verified", "fail": "INTEGRITY MISMATCH", "unconfirmed": "matches, ledger not confirmed"}[result]
    custody.append(session, evidence, user, "verified" if result != "fail" else "verification_failed", f"{subject}: {outcome}")
    log_activity(session, evidence.investigation, user, f"Verified {evidence.reference}: {outcome}")
    audit(session, user, "evidence.verify", evidence.reference, outcome, "success" if result != "fail" else "alert", entity=evidence)
    session.commit()
    return verification


def open_file(session: Session, evidence: Evidence, user: User, purpose: str):
    """Log the access first, then hand out the decrypted content. A changed file is never handed out."""
    try:
        if crypto.hash_stored(str(evidence.id)) != evidence.sha256:
            raise crypto.VaultError("The stored file no longer matches its recorded hash")
    except crypto.VaultError as error:
        raise HTTPException(409, f"{error}. Run a verification to record this.") from None
    custody.append(session, evidence, user, "accessed", {"preview": "Previewed", "download": "Downloaded a copy"}[purpose])
    log_activity(session, evidence.investigation, user, f"Opened {evidence.reference}")
    audit(session, user, f"evidence.{purpose}", evidence.reference, entity=evidence)
    session.commit()
    return crypto.read(str(evidence.id))


def request_transfer(session: Session, evidence: Evidence, user: User, to_id, reason: str) -> CustodyTransfer:
    if evidence.custodian_id != user.id:
        raise HTTPException(403, f"Only the current custodian, {evidence.custodian.full_name}, can transfer this evidence")
    if evidence.investigation is None or evidence.investigation.status == "closed":
        raise HTTPException(409, "Evidence can only be transferred within an open investigation")
    recipient = next((m.user for m in evidence.investigation.members if m.user_id == to_id), None)
    if recipient is None or not recipient.active or not can(recipient.role, "custody.transfer") or recipient.id == user.id:
        raise HTTPException(422, "Choose another investigator or forensic expert assigned to this investigation")
    if session.scalar(select(CustodyTransfer).where(
        CustodyTransfer.evidence_id == evidence.id, CustodyTransfer.status == "pending"
    )):
        raise HTTPException(409, "A transfer of this evidence is already waiting for an answer")
    transfer = CustodyTransfer(evidence=evidence, from_user=user, to_user=recipient, reason=reason)
    session.add(transfer)
    custody.append(session, evidence, user, "transfer_requested", f"To {recipient.full_name}: {reason}")
    session.add(Notification(
        user_id=recipient.id, title=f"Custody transfer waiting: {evidence.reference}",
        body=f"{user.full_name}: {reason}", link=f"/app/evidence/{evidence.id}",
    ))
    audit(session, user, "custody.request", evidence.reference, f"To {recipient.full_name}", entity=evidence)
    session.commit()
    return transfer


def decide_transfer(session: Session, transfer: CustodyTransfer, user: User, decision: str) -> CustodyTransfer:
    allowed = transfer.from_id if decision == "cancelled" else transfer.to_id
    if user.id != allowed:
        raise HTTPException(403, "Only the recipient can answer, and only the sender can cancel")
    if transfer.status != "pending":
        raise HTTPException(409, "This transfer was already answered")
    evidence = transfer.evidence
    transfer.status, transfer.decided_at = decision, now()
    if decision == "accepted":
        evidence.custodian = user
    detail = {
        "accepted": f"{user.full_name} took custody from {transfer.from_user.full_name}",
        "rejected": f"{user.full_name} declined. {transfer.from_user.full_name} keeps custody",
        "cancelled": f"{user.full_name} cancelled the transfer",
    }[decision]
    custody.append(session, evidence, user, f"transfer_{decision}", detail)
    log_activity(session, evidence.investigation, user, f"{evidence.reference}: {detail}")
    if decision != "cancelled":
        session.add(Notification(
            user_id=transfer.from_id, title=f"Transfer {decision}: {evidence.reference}", body=detail,
            link=f"/app/evidence/{evidence.id}",
        ))
    audit(session, user, f"custody.{decision}", evidence.reference, detail, entity=evidence)
    session.commit()
    return transfer
