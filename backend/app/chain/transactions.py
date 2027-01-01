"""From a request to a confirmed record.

prepared   the server wrote the exact transaction, and a wallet is asked to sign it
submitted  the wallet sent it, and its hash is known
confirmed  the server read the receipt, the event and the contract, and everything fits
rejected   never sent: declined in the wallet, or not signed in time
failed     sent, but without the wanted result

Only this module sets a status, and only from what the blockchain says. The browser reports a hash, nothing more.
"""

import logging
from datetime import UTC, datetime, timedelta

from eth_utils import to_checksum_address
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..audit import audit
from ..ledger import LedgerUnavailable
from ..ledger.besu import Refused
from ..models import ChainEntry, ChainTransaction, Evidence, Incident, User, now
from ..services import custody, incidents
from . import contracts, records, wallets

logger = logging.getLogger(__name__)
SIGN_MINUTES = 15  # a request that nobody signed frees its place after this time
LOST_MINUTES = 3  # a transaction that the network does not know after this time was dropped or replaced
NAMES = {
    "evidence": "Evidence registration", "custody": "Custody events", "incident": "Incident record",
    "intel": "Threat report registration", "intel_sharing": "Report sharing",
}


def call_of(tx: ChainTransaction) -> dict:
    return {"from": tx.sender, "to": tx.contract, "data": tx.data, "value": "0x0"}


def simulate(name: str, call: dict) -> str | None:
    """Asks the node what would happen. Returns the contract's objection, or nothing when it would accept."""
    try:
        contracts.besu().ask("eth_call", call, "latest")
    except Refused as error:
        return contracts.reason(name, error)
    return None


def prepare(session: Session, user: User, plan: records.Plan) -> dict:
    """Checks everything that can be checked before a person is asked to sign."""
    wallet = wallets.require(session, user, plan.role)
    address = contracts.addresses(session)[plan.contract]
    data = "0x" + contracts.interface(plan.contract).encode(plan.method, *plan.args).hex()
    for entry in active_entries(session, plan):
        other = entry.transaction
        if other.status == "prepared" and check(session, other) == "prepared":
            if other.user_id != user.id and other.created_at > now() - timedelta(minutes=SIGN_MINUTES):
                raise HTTPException(409, f"{other.user.full_name} is signing this right now")
            finish(session, other, "rejected", "Replaced by a new request")
        if other.status == "submitted":
            raise HTTPException(409, "This was already sent. It is waiting for the blockchain")
        if other.status == "confirmed":
            raise HTTPException(409, "This is already recorded on the blockchain")
    call = {"from": wallet.address, "to": address, "data": data, "value": "0x0"}
    if problem := simulate(plan.contract, call):
        if recovered := recover(session, plan):
            session.commit()
            return out(recovered, user) | {"request": None}
        audit(session, user, "chain.prepare", plan.label, problem, "denied", entity=wallet)
        session.commit()
        raise HTTPException(409, problem)
    tx = ChainTransaction(
        kind=plan.kind, label=plan.label[:120], link=plan.link, user=user, sender=wallet.address, contract_name=plan.contract,
        contract=address, method=plan.method, data=data, chain_id=contracts.network().chain_id, from_block=contracts.height(),
        entries=[ChainEntry(position=n, kind=plan.kind, subject_id=i.subject_id, version=i.version, chain_key=i.key.hex(),
                            content_hash=i.content_hash, snapshot=i.snapshot) for n, i in enumerate(plan.items)],
    )
    session.add(tx)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Somebody else is signing this right now") from None
    return out(tx, user) | {"request": request_for(call)}


def request_for(call: dict) -> dict:
    """What the wallet is asked to send. The network is free, so the price is zero and nobody needs ETH."""
    gas = int(contracts.besu().ask("eth_estimateGas", call), 16) * 13 // 10
    return call | {"gas": hex(gas)}


def active_entries(session: Session, plan: records.Plan) -> list[ChainEntry]:
    query = select(ChainEntry).where(ChainEntry.active, ChainEntry.kind == plan.kind, ChainEntry.subject_id.in_([i.subject_id for i in plan.items]))
    wanted = {(i.subject_id, i.version) for i in plan.items}
    return [e for e in session.scalars(query).unique() if (e.subject_id, e.version) in wanted]


def recover(session: Session, plan: records.Plan) -> ChainTransaction | None:
    """The contract already has this record, but the platform gave up on its transaction earlier. Take it back."""
    query = (select(ChainTransaction).join(ChainEntry).where(
        ChainEntry.kind == plan.kind, ChainEntry.subject_id.in_([i.subject_id for i in plan.items]), ChainEntry.active.is_(False)
    ).order_by(ChainTransaction.created_at.desc()).limit(20))
    for tx in session.scalars(query).unique():
        if tx.status in ("rejected", "failed") and (found := find(session, tx)):
            tx.tx_hash = found
            confirm(session, tx, contracts.besu().ask("eth_getTransactionReceipt", found))
            if tx.status == "confirmed":
                return tx
    return None


def submitted(session: Session, tx: ChainTransaction, tx_hash: str) -> ChainTransaction:
    """The wallet returned a hash. Whether it is the right transaction, and whether it worked, is checked on the chain."""
    tx_hash = tx_hash.lower()
    if tx.tx_hash == tx_hash:
        return tx
    if tx.status not in ("prepared", "rejected") or tx.tx_hash:
        raise HTTPException(409, "This transaction was already sent")
    if session.scalar(select(ChainTransaction.id).where(ChainTransaction.tx_hash == tx_hash)):
        raise HTTPException(409, "This blockchain transaction already belongs to another record")
    tx.tx_hash, tx.status, tx.submitted_at, tx.error, tx.finished_at = tx_hash, "submitted", now(), None, None
    for entry in tx.entries:
        entry.active = True
    audit(session, tx.user, "chain.submit", tx.label, f"{NAMES[tx.kind]}, {tx_hash}", entity=tx, tx=tx_hash)
    session.commit()
    return tx


def not_sent(session: Session, tx: ChainTransaction, message: str) -> ChainTransaction:
    """The wallet did not send it. If it did after all, the check notices."""
    if tx.status == "prepared" and check(session, tx) == "prepared":
        finish(session, tx, "rejected", message)
        session.commit()
    return tx


def finish(session: Session, tx: ChainTransaction, status: str, error: str | None = None) -> None:
    tx.status, tx.error, tx.finished_at = status, error, now()
    for entry in tx.entries:
        entry.active = status == "confirmed"
    if status == "confirmed":
        audit(session, tx.user, "chain.confirm", tx.label, f"{NAMES[tx.kind]}, block {tx.block}, {tx.tx_hash}", entity=tx, tx=tx.tx_hash)
    else:
        logger.warning("Blockchain transaction %s (%s, %s) %s: %s", tx.tx_hash or "without a hash", NAMES[tx.kind], tx.label, status, error)
        audit(session, tx.user, f"chain.{status}", tx.label, f"{NAMES[tx.kind]}: {error}", "failure", entity=tx, tx=tx.tx_hash)


def check(session: Session, tx: ChainTransaction) -> str:
    """Compares one open transaction with the blockchain. Does not commit. Returns its status."""
    node = contracts.besu()
    if tx.chain_id != contracts.network().chain_id or contracts.addresses(session)[tx.contract_name] != tx.contract:
        finish(session, tx, "failed", "The blockchain network was replaced before this was confirmed")
        return tx.status
    receipt = tx.tx_hash and node.ask("eth_getTransactionReceipt", tx.tx_hash)
    if not receipt:
        # The hash may never have arrived, or the wallet sent the same thing again with a new hash ("speed up").
        if found := find(session, tx):
            tx.tx_hash = found
            receipt = node.ask("eth_getTransactionReceipt", found)
    if receipt:
        confirm(session, tx, receipt)
    elif tx.status == "submitted" and now() - tx.submitted_at > timedelta(minutes=LOST_MINUTES) and not node.ask("eth_getTransactionByHash", tx.tx_hash):
        finish(session, tx, "failed", "The network does not know this transaction. It was dropped, or cancelled in the wallet")
    elif tx.status == "prepared" and now() - tx.created_at > timedelta(minutes=SIGN_MINUTES):
        finish(session, tx, "rejected", "It was not signed in time")
    return tx.status


def find(session: Session, tx: ChainTransaction) -> str | None:
    """Looks for the record in the contract, and then for the transaction that put it there."""
    if not records.on_chain(session, tx, tx.entries[0]):
        return None
    interface = contracts.interface(tx.contract_name)
    logs = contracts.besu().ask("eth_getLogs", {
        "address": tx.contract, "fromBlock": hex(tx.from_block), "toBlock": "latest",
        "topics": [[interface.topic(name) for name in records.EVENTS[tx.kind]], "0x" + tx.entries[0].chain_key],
    })
    found = next((log["transactionHash"] for log in logs if records.has_event([log], tx, tx.entries[0])), None)
    used = found and session.scalar(select(ChainTransaction.id).where(ChainTransaction.tx_hash == found, ChainTransaction.id != tx.id))
    return None if used else found


def confirm(session: Session, tx: ChainTransaction, receipt: dict) -> None:
    node = contracts.besu()
    sent, block = node.ask("eth_getTransactionByHash", tx.tx_hash), node.ask("eth_getBlockByNumber", receipt["blockNumber"], False)
    tx.block, tx.gas_used = int(receipt["blockNumber"], 16), int(receipt["gasUsed"], 16)
    tx.block_time = datetime.fromtimestamp(int(block["timestamp"], 16), UTC)
    expected = (tx.sender.lower(), tx.contract.lower(), tx.data.lower(), 0)
    if (sent["from"].lower(), (sent["to"] or "").lower(), sent["input"].lower(), int(sent["value"], 16)) != expected:
        return finish(session, tx, "failed", "The wallet sent something else than what was prepared, so it does not count")
    if int(receipt["status"], 16) != 1:
        return finish(session, tx, "failed", simulate(tx.contract_name, call_of(tx)) or "The smart contract refused the transaction")
    if not all(records.has_event(receipt["logs"], tx, e) and records.on_chain(session, tx, e) for e in tx.entries):
        return finish(session, tx, "failed", "The smart contract does not hold the expected record")
    finish(session, tx, "confirmed")
    follow_up(session, tx)


def follow_up(session: Session, tx: ChainTransaction) -> None:
    """Notes the registration in the item's own history. The item may be gone after a reset of the demo data."""
    subject, short = tx.entries[0].subject_id, f"wallet {tx.sender}, transaction {tx.tx_hash}, block {tx.block}"
    if tx.kind == "evidence" and (evidence := session.get(Evidence, subject)):
        custody.append(session, evidence, tx.user, "wallet_registered", f"SHA-256 registered on the blockchain: {short}")
    if tx.kind == "incident" and (incident := session.get(Incident, subject)):
        incidents.add_event(incident, tx.user, f"Version {tx.entries[0].version} registered on the blockchain: {short}")


def watch(session: Session) -> int:
    """Checks every open transaction. Returns how many are still open."""
    still_open = 0
    for tx in session.scalars(select(ChainTransaction).where(ChainTransaction.status.in_(("prepared", "submitted"))).order_by(ChainTransaction.created_at)).unique().all():
        try:
            check(session, tx)
            session.commit()
        except LedgerUnavailable:
            session.rollback()
            raise
        except Exception:
            session.rollback()
            logger.exception("Could not check the transaction %s", tx.id)
        still_open += tx.status == "submitted"
    return still_open


def lookup(session: Session, tx_hash: str) -> dict | None:
    """Any transaction as the blockchain itself describes it, with names for what the platform knows."""
    node = contracts.besu()
    sent = node.ask("eth_getTransactionByHash", tx_hash)
    receipt = sent and node.ask("eth_getTransactionReceipt", tx_hash)
    if not sent:
        return None
    block = receipt and node.ask("eth_getBlockByNumber", receipt["blockNumber"], False)
    to = sent["to"] or (receipt or {}).get("contractAddress")
    names = {address: name for name, address in contracts.addresses(session).items()} | {to_checksum_address(node.contract): "EvidenceRegistry"}
    name = to and names.get(to_checksum_address(to))
    method = "record" if name == "EvidenceRegistry" else name and contracts.interface(name).name_of(sent["input"])
    if not sent["to"]:
        method = "Contract deployment"
    return {
        "tx_hash": sent["hash"], "from": to_checksum_address(sent["from"]), "to": to and to_checksum_address(to), "contract_name": name,
        "method": method or ("Transfer of test ETH" if sent["input"] == "0x" else None), "value_wei": str(int(sent["value"], 16)), "nonce": int(sent["nonce"], 16),
        "input": sent["input"], "chain_id": contracts.network().chain_id, "block": receipt and int(receipt["blockNumber"], 16),
        "block_hash": receipt and receipt["blockHash"], "gas_used": receipt and int(receipt["gasUsed"], 16),
        "status": "pending" if not receipt else "success" if int(receipt["status"], 16) == 1 else "failed",
        "time": block and datetime.fromtimestamp(int(block["timestamp"], 16), UTC),
        "confirmations": contracts.height() - int(receipt["blockNumber"], 16) + 1 if receipt else 0,
        "logs": len(receipt["logs"]) if receipt else 0, "from_platform": sent["from"].lower() == node.sender.lower(),
    }


def out(tx: ChainTransaction, user: User) -> dict:
    return {
        "id": tx.id, "kind": tx.kind, "kind_label": NAMES[tx.kind], "status": tx.status, "label": tx.label, "link": tx.link,
        "user": {"id": tx.user.id, "name": tx.user.full_name}, "mine": tx.user_id == user.id, "from": tx.sender, "to": tx.contract,
        "contract_name": tx.contract_name, "method": tx.method, "chain_id": tx.chain_id, "tx_hash": tx.tx_hash, "block": tx.block,
        "time": tx.block_time, "gas_used": tx.gas_used, "error": tx.error, "created_at": tx.created_at, "submitted_at": tx.submitted_at,
        "finished_at": tx.finished_at, "records": [{"version": e.version, "content_hash": e.content_hash, "key": e.chain_key} for e in tx.entries],
    }
