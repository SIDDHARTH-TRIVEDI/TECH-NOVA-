"""Evidence vault, chain of custody and the tamper-detection lab."""

import hashlib
import io
import uuid
from datetime import timedelta
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import or_, select

from .. import crypto, out
from ..access import get_evidence, get_investigation, visible_evidence
from ..audit import audit
from ..db import Db
from ..deps import CurrentUser, allow, get_or_404
from ..fields import Body, Line, Text
from ..models import CustodyEvent, CustodyTransfer, Evidence, EvidenceVerification, LabCopy, now
from ..permissions import can
from ..services import custody, files
from ..services import evidence as service
from ..services.system import get_settings

router = APIRouter(prefix="/api/evidence", tags=["Evidence and custody"])
custody_router = APIRouter(prefix="/api/custody", tags=["Evidence and custody"])
lab_router = APIRouter(prefix="/api/lab", tags=["Tamper detection lab"])


def download(content, name: str, size: int, inline_type: str | None = None) -> StreamingResponse:
    return StreamingResponse(content, media_type=inline_type or "application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}",
        "Content-Length": str(size),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
    })


@router.get("")
def list_evidence(session: Db, user: CurrentUser, q: Annotated[str, Query(max_length=100)] = "", kind: str = "", status: str = ""):
    query = select(Evidence).where(visible_evidence(user), Evidence.investigation_id.is_not(None), Evidence.origin != "test")
    if kind:
        query = query.where(Evidence.kind == kind)
    if status:
        query = query.where(Evidence.status == status)
    items = session.scalars(query.order_by(Evidence.number.desc()).limit(500))
    q = q.strip().lower()
    return [out.evidence(e) for e in items
            if not q or q in e.filename.lower() or q in e.reference.lower() or q in e.sha256 or q in e.description.lower()]


@router.post("", status_code=201)
def upload(session: Db, user: allow("evidence.upload"), file: UploadFile, investigation_id: Annotated[uuid.UUID, Form()],
           collected_at: Annotated[AwareDatetime, Form()], description: Annotated[Text, Form()] = "", source: Annotated[Line, Form()] = ""):
    investigation = get_investigation(session, user, investigation_id)
    if collected_at > now() + timedelta(minutes=10):
        raise HTTPException(422, "The collection time cannot be in the future")
    evidence = service.create(session, user, investigation, file.file, file.size or 0, file.filename or "", description, source, collected_at)
    return out.evidence(evidence)


@router.get("/{evidence_id}")
def read_evidence(evidence_id: uuid.UUID, session: Db, user: CurrentUser):
    evidence = get_evidence(session, user, evidence_id)
    events = custody.load(session, evidence.id)
    checks = session.scalars(select(EvidenceVerification).where(EvidenceVerification.evidence_id == evidence.id)
                             .order_by(EvidenceVerification.created_at.desc()).limit(50))
    pending = session.scalar(select(CustodyTransfer).where(CustodyTransfer.evidence_id == evidence.id, CustodyTransfer.status == "pending"))
    investigation = evidence.investigation
    recipients = [m.user for m in investigation.members if m.user.active and can(m.user.role, "custody.transfer") and m.user_id != user.id] if investigation else []
    is_open = investigation is not None and investigation.status != "closed"
    return out.evidence(evidence) | {
        "custody": [out.custody_event(e) for e in events], "custody_check": custody.check(session, evidence.id, events),
        "verifications": [out.verification(v) for v in checks], "pending_transfer": pending and out.transfer(pending),
        "transfer_recipients": [out.person(u) for u in recipients],
        "can": {"open": investigation is None or can(user.role, "evidence.open"), "verify": True,
                "transfer": is_open and evidence.custodian_id == user.id and can(user.role, "custody.transfer") and pending is None},
    }


@router.post("/{evidence_id}/verify", summary="Hash the stored original again and compare")
def verify_stored(evidence_id: uuid.UUID, session: Db, user: CurrentUser):
    return out.verification(service.verify(session, get_evidence(session, user, evidence_id), user))


@router.post("/{evidence_id}/verify-file", summary="Compare a file you have with the recorded hash")
def verify_file(evidence_id: uuid.UUID, file: UploadFile, session: Db, user: CurrentUser):
    evidence = get_evidence(session, user, evidence_id)
    if (file.size or 0) > get_settings(session)["max_upload_mb"] * 1024 * 1024:
        raise HTTPException(413, "The file is too large")
    digest = hashlib.file_digest(file.file, "sha256").hexdigest()  # hashed only, never stored
    return out.verification(service.verify(session, evidence, user, (files.safe_name(file.filename), digest)))


@router.post("/{evidence_id}/open", response_class=StreamingResponse, summary="Get the file. The access is recorded first")
def open_file(evidence_id: uuid.UUID, session: Db, user: CurrentUser, purpose: Literal["preview", "download"] = "download"):
    evidence = get_evidence(session, user, evidence_id)
    if evidence.investigation_id and not can(user.role, "evidence.open"):
        raise HTTPException(403, "Your role can see evidence records but not open the files")
    return download(service.open_file(session, evidence, user, purpose), evidence.filename, evidence.size)


class TransferIn(BaseModel):
    to_id: uuid.UUID
    reason: Annotated[Body, Field(max_length=500)]


@router.post("/{evidence_id}/transfer", status_code=201)
def transfer(evidence_id: uuid.UUID, body: TransferIn, session: Db, user: allow("custody.transfer")):
    evidence = get_evidence(session, user, evidence_id)
    return out.transfer(service.request_transfer(session, evidence, user, body.to_id, body.reason))


@custody_router.get("/transfers", summary="Transfers you sent or received")
def transfers(session: Db, user: CurrentUser):
    query = select(CustodyTransfer).where(or_(CustodyTransfer.from_id == user.id, CustodyTransfer.to_id == user.id))
    items = session.scalars(query.order_by(CustodyTransfer.created_at.desc()).limit(100))
    return [out.transfer(t) for t in items if t.evidence.origin != "test"]


@custody_router.post("/transfers/{transfer_id}")
def decide(transfer_id: uuid.UUID, decision: Literal["accepted", "rejected", "cancelled"], session: Db, user: allow("custody.transfer")):
    found = get_or_404(session, CustodyTransfer, transfer_id, "Transfer")
    get_evidence(session, user, found.evidence_id)
    return out.transfer(service.decide_transfer(session, found, user, decision))


@custody_router.get("/events", summary="Latest custody events you can see")
def events(session: Db, user: CurrentUser, limit: Annotated[int, Query(ge=1, le=200)] = 100):
    query = (select(CustodyEvent, Evidence).join(Evidence, Evidence.id == CustodyEvent.evidence_id)
             .where(visible_evidence(user), Evidence.investigation_id.is_not(None), Evidence.origin != "test")
             .order_by(CustodyEvent.created_at.desc(), CustodyEvent.number.desc()).limit(limit))
    return [out.custody_event(event) | {"evidence_reference": e.reference, "filename": e.filename} for event, e in session.execute(query).unique()]


# --- Tamper-detection lab: files here belong to the person testing and are not part of any case ---

SAMPLE = b"""SENTINEL CORE sample evidence (fictional)
Case note: transaction log extract
2026-01-14 10:02:11  transfer  INR 25,000  to account ending 4471  status=OK
2026-01-14 10:05:42  transfer  INR 90,000  to account ending 9917  status=HELD
2026-01-14 10:09:03  login     user=test.user  source=203.0.113.45  status=OK
"""


def copy_out(copy: LabCopy) -> dict:
    return {"id": copy.id, "modification": copy.modification, "filename": copy.filename, "size": copy.size,
            "sha256": copy.sha256, "created_at": copy.created_at}


def lab_item(session, user, evidence_id) -> Evidence:
    evidence = get_evidence(session, user, evidence_id)
    if evidence.investigation_id:
        raise HTTPException(409, "Case evidence cannot be used in the lab")
    return evidence


@lab_router.get("", summary="Your lab files")
def lab_list(session: Db, user: CurrentUser):
    query = select(Evidence).where(Evidence.investigation_id.is_(None), Evidence.uploader_id == user.id, Evidence.origin != "test")
    result = []
    for evidence in session.scalars(query.order_by(Evidence.number.desc()).limit(20)):
        copies = session.scalars(select(LabCopy).where(LabCopy.evidence_id == evidence.id).order_by(LabCopy.created_at))
        result.append(out.evidence(evidence) | {"copies": [copy_out(c) for c in copies]})
    return result


@lab_router.post("", status_code=201, summary="Register an original file, or the built-in sample")
def lab_create(session: Db, user: CurrentUser, file: UploadFile | None = None):
    stream = file.file if file else io.BytesIO(SAMPLE)
    size, name = ((file.size or 0), file.filename or "") if file else (len(SAMPLE), "sample-transaction-log.txt")
    evidence = service.create(session, user, None, stream, size, name, "Integrity lab original")
    return out.evidence(evidence) | {"copies": []}


MODIFICATIONS = {
    "flip_byte": "Changed one single byte",
    "append": "Added one line at the end",
    "edit_text": "Replaced a number in the text",
    "none": "Exact copy, nothing changed",
}


def modify(content: bytes, how: str) -> tuple[bytes, str]:
    label = MODIFICATIONS[how]
    if how == "flip_byte":
        at = len(content) // 2
        return content[:at] + bytes([content[at] ^ 1]) + content[at + 1 :], f"{label} (position {at:,})"
    if how == "append":
        return content + b"\n2026-01-14 10:11:59  entry added after collection\n", label
    if how == "edit_text":
        for old, new in ((b"90,000", b"10,000"), (b"1", b"7"), (b"e", b"a")):
            if old in content:
                return content.replace(old, new, 1), f"{label}: “{old.decode()}” became “{new.decode()}”"
        return modify(content, "flip_byte")
    return content, label


@lab_router.post("/{evidence_id}/copies", status_code=201, summary="Make a modified copy. The original is only read")
def make_copy(evidence_id: uuid.UUID, how: Literal["flip_byte", "append", "edit_text", "none"], session: Db, user: CurrentUser):
    evidence = lab_item(session, user, evidence_id)
    try:
        content = b"".join(crypto.read(str(evidence.id)))
    except crypto.VaultError as error:
        raise HTTPException(409, str(error)) from None
    changed, label = modify(content, how)
    copy_id = uuid.uuid4()
    sha256, size = crypto.store(str(copy_id), io.BytesIO(changed))
    stem, dot, extension = evidence.filename.rpartition(".")
    copy = LabCopy(id=copy_id, evidence_id=evidence.id, modification=label, filename=f"{stem}-copy{dot}{extension}"[:200], size=size, sha256=sha256)
    session.add(copy)
    audit(session, user, "lab.copy", evidence.reference, label, entity=evidence)
    session.commit()
    return copy_out(copy)


@lab_router.post("/{evidence_id}/copies/{copy_id}/verify", summary="Verify a copy against the original's record")
def verify_copy(evidence_id: uuid.UUID, copy_id: uuid.UUID, session: Db, user: CurrentUser):
    evidence = lab_item(session, user, evidence_id)
    copy = get_or_404(session, LabCopy, copy_id, "Copy")
    if copy.evidence_id != evidence.id:
        raise HTTPException(404, "Copy not found")
    try:
        digest = crypto.hash_stored(str(copy.id))  # calculated again from the bytes, not read from the record
    except crypto.VaultError as error:
        raise HTTPException(409, str(error)) from None
    return out.verification(service.verify(session, evidence, user, (copy.filename, digest)))


@lab_router.post("/{evidence_id}/copies/{copy_id}/download", response_class=StreamingResponse)
def download_copy(evidence_id: uuid.UUID, copy_id: uuid.UUID, session: Db, user: CurrentUser):
    evidence = lab_item(session, user, evidence_id)
    copy = get_or_404(session, LabCopy, copy_id, "Copy")
    if copy.evidence_id != evidence.id:
        raise HTTPException(404, "Copy not found")
    return download(crypto.read(str(copy.id)), copy.filename, copy.size)
