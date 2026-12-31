"""Blockchain & Wallet: MetaMask wallets, transactions signed by people, and the smart contracts."""

import uuid
from typing import Annotated, Literal

from eth_utils import to_checksum_address
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, or_, select

from .. import out
from ..access import get_evidence, get_incident, visible_evidence, visible_intel
from ..chain import contracts, records, transactions, wallets
from ..config import settings
from ..db import Db
from ..deps import CurrentUser, allow, get_or_404
from ..fields import Line
from ..ledger import LedgerUnavailable
from ..models import CHAIN_KINDS, ChainContract, ChainEntry, ChainTransaction, Evidence, EvidenceVerification, SharedIntel, UserWallet
from ..permissions import can, chain_roles
from ..services import custody

router = APIRouter(prefix="/api/chain", tags=["Blockchain and wallets"])
wallet_router = APIRouter(prefix="/api/wallets", tags=["Blockchain and wallets"])

Hash = Annotated[str, StringConstraints(pattern=r"^0x[0-9a-fA-F]{64}$")]
Address = Annotated[str, StringConstraints(pattern=r"^0x[0-9a-fA-F]{40}$")]


# --- Overview ---


def wallet_out(wallet: UserWallet | None) -> dict | None:
    return wallet and {
        "id": wallet.id, "address": wallet.address, "status": wallet.status, "roles": wallet.roles, "user": out.person(wallet.user),
        "ready": wallet.status == "approved" and wallet.roles == wallets.wanted(wallet), "created_at": wallet.created_at,
        "decided_at": wallet.decided_at, "decided_by": out.person(wallet.decided_by), "access_tx": wallet.access_tx, "funding_tx": wallet.funding_tx,
    }


def network_out() -> dict:
    """Everything here was just read from the node. Only the name, the currency and the addresses are settings."""
    network, node = contracts.network(), contracts.besu()
    latest = node.ask("eth_getBlockByNumber", "latest", False)
    return {
        "name": settings.chain_name, "currency": settings.chain_currency, "chain_id": network.chain_id, "genesis": network.genesis,
        "rpc_url": settings.wallet_rpc_url, "ws_url": settings.wallet_ws_url, "explorer_url": contracts.explorer(),
        "height": int(latest["number"], 16), "block_time": int(latest["timestamp"], 16),
    }


@router.get("", summary="The network, your wallet and the totals")
def overview(session: Db, user: CurrentUser):
    result = records.safely(lambda: {"network": network_out(), "contracts_ready": bool(contracts.addresses(session))})
    if not result["available"]:
        try:  # the network can work while the contracts are still being deployed
            result["network"] = network_out()
        except LedgerUnavailable:
            result["network"] = None
    evidence = select(Evidence.id).where(visible_evidence(user), Evidence.origin != "test")
    done = select(func.count()).select_from(ChainEntry).join(ChainTransaction).where(ChainTransaction.status == "confirmed")
    if not can(user.role, "wallet.manage"):
        done = done.where(ChainTransaction.user_id == user.id)
    newest = (select(EvidenceVerification.evidence_id, func.max(EvidenceVerification.created_at).label("at"))
              .where(EvidenceVerification.evidence_id.in_(evidence), EvidenceVerification.outcome.is_not(None)).group_by(EvidenceVerification.evidence_id).subquery())
    verified = select(func.count()).select_from(EvidenceVerification).join(
        newest, (newest.c.evidence_id == EvidenceVerification.evidence_id) & (newest.c.at == EvidenceVerification.created_at)
    ).where(EvidenceVerification.outcome == "verified")
    return result | {
        "wallet": wallet_out(wallets.active(session, user)), "may_link": bool(chain_roles(user.role)), "signs": chain_roles(user.role),
        "totals": {kind: session.scalar(done.where(ChainEntry.kind == kind)) for kind in CHAIN_KINDS} | {"verified_evidence": session.scalar(verified)},
    }


@router.get("/contracts", summary="Addresses, versions and functions of the smart contracts")
def list_contracts(session: Db, user: CurrentUser):
    def load():
        network, node = contracts.network(), contracts.besu()
        rows = {r.name: r for r in session.scalars(select(ChainContract).where(ChainContract.network == network.genesis, ChainContract.deployer == node.sender))}
        used = dict(session.execute(select(ChainTransaction.contract, func.count()).where(ChainTransaction.status == "confirmed").group_by(ChainTransaction.contract)).all())
        items = [contract_out(name, rows.get(name), used) for name in contracts.NAMES]
        items.append({
            "name": "EvidenceRegistry", "purpose": "The automatic record of the platform: every evidence hash and every custody event, without a wallet.",
            "version": "1.0.0", "compiler": None, "address": to_checksum_address(node.contract), "status": "deployed" if contracts.deployed(node.contract) else "missing",
            "tx": None, "block": None, "deployed_at": None, "transactions": None, "operations": [
                {"name": "record", "inputs": [{"name": "key", "type": "bytes32"}, {"name": "sha256Hash", "type": "bytes32"}], "writes": True},
                {"name": "get", "inputs": [{"name": "key", "type": "bytes32"}], "writes": False}],
        })
        return {"network": network_out(), "contracts": items, "administrator": node.sender}

    return {"network": None, "contracts": []} | records.safely(load)


def contract_out(name: str, row: ChainContract | None, used: dict) -> dict:
    interface = contracts.interface(name)
    return {
        "name": name, "purpose": contracts.PURPOSES[name], "version": row.version if row else contracts.VERSION, "compiler": interface.compiler,
        "address": row and row.address, "status": "missing" if row is None or not contracts.deployed(row.address) else "deployed",
        "tx": row and row.tx, "block": row and row.block, "deployed_at": row and row.created_at, "transactions": used.get(row.address, 0) if row else 0,
        "operations": [{"name": f["name"], "inputs": [{"name": i["name"], "type": i["type"]} for i in f["inputs"]], "writes": f["stateMutability"] not in ("view", "pure")}
                       for f in interface.of("function")],
    }


# --- Wallets ---


class ChallengeIn(BaseModel):
    address: Address


class LinkIn(BaseModel):
    challenge_id: uuid.UUID
    signature: Annotated[str, StringConstraints(pattern=r"^0x[0-9a-fA-F]{130}$")]


@wallet_router.post("/challenge", summary="A text to sign, to prove that you control a wallet")
def challenge(body: ChallengeIn, request: Request, session: Db, user: CurrentUser):
    site = request.headers.get("origin") or f"{request.url.scheme}://{request.headers.get('host', 'localhost')}"
    if len(site) > 200 or not site.isprintable() or "://" not in site:
        raise HTTPException(400, "The address of the website is not valid")
    item = wallets.challenge(session, user, body.address, site)
    return {"id": item.id, "message": item.message, "expires_at": item.expires_at}


@wallet_router.post("", status_code=201, summary="Link the wallet that signed the text. An administrator has to approve it")
def link(body: LinkIn, session: Db, user: CurrentUser):
    return wallet_out(wallets.link(session, user, body.challenge_id, body.signature))


@wallet_router.get("", summary="All linked wallets")
def list_wallets(session: Db, user: allow("wallet.manage")):
    return [wallet_out(w) for w in session.scalars(select(UserWallet).order_by(UserWallet.created_at.desc()).limit(500)).unique()]


@wallet_router.post("/{wallet_id}/{decision}", summary="Approve, reject or remove a wallet")
def decide(wallet_id: uuid.UUID, decision: Literal["approve", "reject", "revoke"], session: Db, user: CurrentUser):
    wallet = session.scalar(select(UserWallet).where(UserWallet.id == wallet_id).with_for_update(of=UserWallet))
    if wallet is None or not (can(user.role, "wallet.manage") or (decision == "revoke" and wallet.user_id == user.id)):
        raise HTTPException(404, "Wallet not found")
    return wallet_out(wallets.revoke(session, wallet, user) if decision == "revoke" else wallets.decide(session, wallet, user, decision == "approve"))


# --- Transactions ---


def readable(session, user, tx_id) -> ChainTransaction:
    tx = get_or_404(session, ChainTransaction, tx_id, "Transaction")
    if tx.user_id != user.id and not can(user.role, "wallet.manage"):
        raise HTTPException(404, "Transaction not found")
    return tx


def own(session, user, tx_id) -> ChainTransaction:
    tx = session.scalar(select(ChainTransaction).where(ChainTransaction.id == tx_id, ChainTransaction.user_id == user.id).with_for_update(of=ChainTransaction))
    if tx is None:
        raise HTTPException(404, "Transaction not found")
    return tx


@router.get("/transactions", summary="Your transactions. Administrators see all of them")
def list_transactions(session: Db, user: CurrentUser, kind: Annotated[str, Query(max_length=20)] = "", status: Annotated[str, Query(max_length=20)] = "",
                      q: Annotated[str, Query(max_length=100)] = "", mine: bool = False, page: Annotated[int, Query(ge=1)] = 1, size: Annotated[int, Query(ge=1, le=50)] = 25):
    query = select(ChainTransaction)
    if mine or not can(user.role, "wallet.manage"):
        query = query.where(ChainTransaction.user_id == user.id)
    if kind:
        query = query.where(ChainTransaction.kind == kind)
    if status:
        query = query.where(ChainTransaction.status == status)
    if q := q.replace("\0", "").strip():
        query = query.where(or_(*(c.icontains(q, autoescape=True) for c in (ChainTransaction.label, ChainTransaction.tx_hash, ChainTransaction.sender, ChainTransaction.contract))))
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    items = session.scalars(query.order_by(ChainTransaction.created_at.desc()).offset((page - 1) * size).limit(size)).unique()
    return {"total": total, "page": page, "pages": max(1, -(-total // size)), "items": [transactions.out(t, user) for t in items]}


@router.get("/transactions/{tx_id}")
def read_transaction(tx_id: uuid.UUID, session: Db, user: CurrentUser):
    return transactions.out(readable(session, user, tx_id), user)


@router.get("/lookup/{tx_hash}", summary="Any transaction, read from the blockchain now")
def lookup(tx_hash: Hash, session: Db, user: CurrentUser):
    found = transactions.lookup(session, tx_hash)
    if found is None:
        raise HTTPException(404, "The blockchain does not know this transaction")
    return found | {"explorer_url": contracts.explorer()}


class SubmittedIn(BaseModel):
    tx_hash: Hash


class NotSentIn(BaseModel):
    reason: Line


@router.post("/transactions/{tx_id}/submitted", summary="The wallet sent it. The server checks what really happened")
def report_submitted(tx_id: uuid.UUID, body: SubmittedIn, session: Db, user: CurrentUser):
    return transactions.out(transactions.submitted(session, own(session, user, tx_id), body.tx_hash), user)


@router.post("/transactions/{tx_id}/not-sent", summary="The wallet did not send it, for example because it was declined")
def report_not_sent(tx_id: uuid.UUID, body: NotSentIn, session: Db, user: CurrentUser):
    return transactions.out(transactions.not_sent(session, own(session, user, tx_id), body.reason or "Not sent"), user)


# --- What an item looks like on the blockchain ---


def latest(session, kind: str, ids: list) -> dict:
    """The newest open or confirmed transaction of each item, by item and version."""
    query = select(ChainEntry).where(ChainEntry.kind == kind, ChainEntry.active, ChainEntry.subject_id.in_(ids))
    return {(e.subject_id, e.version): e.transaction for e in session.scalars(query).unique()}


def brief(tx: ChainTransaction | None) -> dict | None:
    return tx and {"id": tx.id, "status": tx.status, "tx_hash": tx.tx_hash, "block": tx.block, "time": tx.block_time, "user": tx.user.full_name, "user_id": tx.user_id}


def signer(names: dict, address: str) -> dict:
    address = to_checksum_address(address)
    return {"address": address, "name": names[address].user.full_name if address in names else None}


@router.get("/evidence/{evidence_id}", summary="Registration and signed custody events of evidence, read from the contracts")
def evidence_state(evidence_id: uuid.UUID, session: Db, user: CurrentUser):
    evidence = get_evidence(session, user, evidence_id)
    events = custody.load(session, evidence.id)
    tx, signed = latest(session, "evidence", [evidence.id]).get((evidence.id, 1)), latest(session, "custody", [e.id for e in events])

    def load():
        key, names = custody.evidence_key(evidence.id), wallets.owners(session)
        sha256, wallet, at = contracts.read(session, contracts.EVIDENCE, "getEvidence", key)
        history = contracts.read(session, contracts.CUSTODY, "getCustodyHistory", key)
        numbers = {e.event_hash: e.number for e in events}
        return {
            "status": ("registered" if sha256.hex() == evidence.sha256 else "mismatch") if at else "pending" if tx and tx.status == "submitted" else "not_registered",
            "registration": {"sha256": sha256.hex(), "at": at, "by": signer(names, wallet)} if at else None,
            "custody": [{"number": numbers.get(h.hex()), "event_hash": h.hex(), "type": records.CUSTODY_TYPES[kind], "by": signer(names, who), "at": time,
                         "previous": history[n - 1][0].hex() if n else None} for n, (h, who, time, kind) in enumerate(history)],
        }

    state = {"status": "not_registered", "registration": None, "custody": []} | records.safely(load)
    recorded = {c["number"] for c in state["custody"]}
    return state | {
        "transaction": brief(tx), "can_register": records.may_register(evidence, user) and state["status"] == "not_registered",
        "events": {str(e.id): {"type": records.CUSTODY_TYPES[records.TYPE_OF_ACTION[e.action]], "recorded": e.number in recorded, "transaction": brief(signed.get((e.id, 1))),
                               "can_sign": state["status"] == "registered" and e.number not in recorded and records.signable(e, user)}
                   for e in events if e.action in records.TYPE_OF_ACTION},
    }


@router.post("/evidence/{evidence_id}/prepare", status_code=201, summary="Prepare the registration of an evidence hash")
def prepare_evidence(evidence_id: uuid.UUID, session: Db, user: CurrentUser):
    return transactions.prepare(session, user, records.plan_evidence(session, get_evidence(session, user, evidence_id), user))


class CustodyIn(BaseModel):
    event_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=records.MAX_EVENTS)] | None = None  # none: all that you can sign


@router.post("/evidence/{evidence_id}/custody/prepare", status_code=201, summary="Prepare signing your own custody events")
def prepare_custody(evidence_id: uuid.UUID, body: CustodyIn, session: Db, user: CurrentUser):
    return transactions.prepare(session, user, records.plan_custody(session, get_evidence(session, user, evidence_id), user, body.event_ids))


@router.get("/incidents/{incident_id}", summary="Registered versions of an incident, checked against the contract")
def incident_state(incident_id: uuid.UUID, session: Db, user: CurrentUser):
    incident = get_incident(session, user, incident_id)
    entries = {e.version: e for e in records.confirmed(session, "incident", incident.id)}
    open_tx = next((t for t in latest(session, "incident", [incident.id]).values() if t.status in ("prepared", "submitted")), None)

    def load():
        names, content = wallets.owners(session), records.incident_content(session, incident)
        versions = []
        for number, (sha256, wallet, at) in enumerate(contracts.read(session, contracts.INCIDENT, "getIncidentHistory", custody.evidence_key(incident.id)), 1):
            entry = entries.get(number)
            if entry is None and open_tx:
                break  # in a block already, but the server has not checked it yet. That is not a changed record
            versions.append({"version": number, "hash": sha256.hex(), "at": at, "by": signer(names, wallet), "transaction": brief(entry and entry.transaction),
                             "intact": entry is not None and records.digest(entry.snapshot) == sha256.hex(),
                             "status": entry and entry.snapshot["status"], "severity": entry and entry.snapshot["severity"], "evidence": len(entry.snapshot["evidence"]) if entry else None})
        newest = entries.get(len(versions))
        broken = [v["version"] for v in versions if not v["intact"]]
        return {"status": "not_registered" if not versions else "tampered" if broken else "verified", "versions": versions, "broken": broken,
                "changed": records.changed_fields(content, newest) if newest else []}

    state = {"versions": [], "changed": [], "broken": []} | records.safely(load)
    allowed = records.can_edit(user, incident) and can(user.role, "chain.incident") and incident.origin != "test"
    return state | {
        "pending": brief(open_tx) if open_tx and open_tx.status == "submitted" else None,
        "evidence": [{"id": e.id, "reference": e.reference} for e in records.linked_evidence(session, incident)] if can(user.role, "evidence.view") else [],
        "can_register": allowed and state["available"] and (not state["versions"] or bool(state["changed"])),
    }


@router.post("/incidents/{incident_id}/prepare", status_code=201, summary="Prepare the registration of an incident, or of its newest version")
def prepare_incident(incident_id: uuid.UUID, session: Db, user: CurrentUser):
    return transactions.prepare(session, user, records.plan_incident(session, get_incident(session, user, incident_id), user))


def get_intel(session, user, intel_id) -> SharedIntel:
    intel = session.scalar(select(SharedIntel).where(SharedIntel.id == intel_id, visible_intel(user)))
    if intel is None:
        raise HTTPException(404, "This item was not shared with you, or access was revoked")
    return intel


@router.get("/intel/{intel_id}", summary="Whether a threat report is still the registered one, and how it was shared")
def intel_state(intel_id: uuid.UUID, session: Db, user: CurrentUser):
    intel = get_intel(session, user, intel_id)
    insider = intel.org_id == user.org_id or user.role == "admin"
    withheld = intel.hide_source and not insider  # the wallet would reveal who the source is
    entry = next(iter(records.confirmed(session, "intel", intel.id)), None)
    txs = latest(session, "intel_sharing", [e["subject_id"] for e in records.sharing_events(intel)])
    open_tx = latest(session, "intel", [intel.id]).get((intel.id, 1))
    waiting = open_tx is not None and open_tx.status in ("prepared", "submitted")

    def load():
        names, key = wallets.owners(session), custody.evidence_key(intel.id)
        sha256, wallet, at = contracts.read(session, contracts.INTEL, "getThreatReport", key)
        if not at or (entry is None and waiting):  # in a block already, but not checked by the server yet
            return {"status": "not_registered"}
        now_hash = records.digest(records.intel_content(intel) | {"salt": entry.snapshot["salt"]}) if entry else None
        return {
            "status": "error" if now_hash is None else "verified" if now_hash == sha256.hex() else "tampered", "current_hash": now_hash,
            "registration": {"hash": sha256.hex(), "at": at, "by": None if withheld else signer(names, wallet)},
            "sharing": [{"type": records.SHARING_TYPES[kind], "at": time, "detail_hash": detail.hex()}
                        for detail, _, time, kind in contracts.read(session, contracts.INTEL, "getSharingHistory", key)],
        }

    state = {"registration": None, "sharing": [], "current_hash": None} | records.safely(load)
    mine = insider and intel.org_id == user.org_id and can(user.role, "chain.intel") and intel.origin != "test"
    wallet = wallets.active(session, user)
    registrant = state["registration"] and wallet and (state["registration"]["by"] or {}).get("address") == wallet.address
    return state | {
        "transaction": None if withheld else brief(entry and entry.transaction or open_tx), "can_register": mine and state["status"] == "not_registered" and not (waiting and open_tx.status == "submitted"),
        "events": [{"subject_id": e["subject_id"], "version": e["version"], "type": records.SHARING_TYPES[e["type"]], "at": e["at"], "text": e["text"],
                    "transaction": brief(txs.get((e["subject_id"], e["version"]))),
                    "can_record": bool(mine and registrant and (txs.get((e["subject_id"], e["version"])) is None or txs[e["subject_id"], e["version"]].status == "prepared"))}
                   for e in records.sharing_events(intel)] if insider else [],
    }


@router.post("/intel/{intel_id}/prepare", status_code=201, summary="Prepare the registration of a threat report")
def prepare_intel(intel_id: uuid.UUID, session: Db, user: CurrentUser):
    return transactions.prepare(session, user, records.plan_intel(session, get_intel(session, user, intel_id), user))


class SharingIn(BaseModel):
    subject_id: uuid.UUID
    version: Annotated[int, Field(ge=1, le=2)]


@router.post("/intel/{intel_id}/sharing/prepare", status_code=201, summary="Prepare recording that a report was shared, or that access ended")
def prepare_sharing(intel_id: uuid.UUID, body: SharingIn, session: Db, user: CurrentUser):
    return transactions.prepare(session, user, records.plan_sharing(session, get_intel(session, user, intel_id), user, body.subject_id, body.version))
