"""The SENTINEL CORE smart contracts: deployment, addresses, calls and events."""

import json
import logging
import threading
import time
from dataclasses import dataclass
from functools import cache, cached_property
from pathlib import Path

import httpx
from eth_abi import decode, encode
from eth_utils import keccak, to_checksum_address
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..ledger import LedgerUnavailable, get_ledger
from ..ledger.besu import Refused
from ..models import ChainContract, UserWallet

logger = logging.getLogger(__name__)
FOLDER = Path(__file__).parents[1] / "contracts"
VERSION = "1.0.0"
ACCESS, EVIDENCE, CUSTODY, INCIDENT, INTEL = NAMES = (
    "SentinelAccess", "EvidenceRegistryV2", "ChainOfCustody", "IncidentRegistry", "ThreatIntelligenceRegistry",
)
PURPOSES = {
    ACCESS: "Decides which wallets may write. Only the platform's administrator account can change it.",
    EVIDENCE: "Holds the SHA-256 of evidence files that investigators registered with their own wallets.",
    CUSTODY: "Holds custody events that the people involved signed with their own wallets.",
    INCIDENT: "Holds the hash of every registered version of an incident.",
    INTEL: "Holds the hashes of threat reports, and when they were shared.",
}


def _type(item: dict) -> str:
    kind = item["type"]
    return f"({','.join(map(_type, item['components']))}){kind[5:]}" if kind.startswith("tuple") else kind


class Interface:
    """The functions, events and errors of one compiled contract."""

    def __init__(self, name: str):
        compiled = json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))
        self.name, self.compiler = name, compiled["compiler"]
        self.bytecode = bytes.fromhex(compiled["bytecode"].removeprefix("0x"))
        self._items = {(i["type"], i.get("name", "")): i for i in compiled["abi"]}

    def of(self, kind: str) -> list[dict]:
        return [item for (type_, _), item in self._items.items() if type_ == kind]

    @staticmethod
    def signature(item: dict) -> str:
        return f"{item['name']}({','.join(map(_type, item['inputs']))})"

    def topic(self, event: str) -> str:
        return "0x" + keccak(text=self.signature(self._items["event", event])).hex()

    def encode(self, method: str, *args) -> bytes:
        item = self._items["function", method]
        return keccak(text=self.signature(item))[:4] + encode([_type(i) for i in item["inputs"]], args)

    def deployment(self, *args) -> bytes:
        return self.bytecode + encode([_type(i) for i in self._items["constructor", ""]["inputs"]], args)

    def decode(self, method: str, result: str):
        values = decode([_type(o) for o in self._items["function", method]["outputs"]], bytes.fromhex(result[2:]))
        return values[0] if len(values) == 1 else values

    @cached_property
    def _by_selector(self) -> dict:
        return {keccak(text=self.signature(i))[:4].hex(): i for kind in ("function", "error") for i in self.of(kind)}

    def name_of(self, data: str | None) -> str | None:
        """The function or error that this data starts with."""
        found = self._by_selector.get((data or "0x")[2:10])
        return found and found["name"]


@cache
def interface(name: str) -> Interface:
    return Interface(name)


class NotReady(LedgerUnavailable):
    """The wallet functions cannot be used now. The text says why."""


def besu():
    ledger = get_ledger()
    if not ledger.is_blockchain:
        raise NotReady("This installation runs without a blockchain. Start it with Docker to use wallets")
    return ledger


@dataclass(frozen=True)
class Network:
    chain_id: int
    genesis: str


_known: dict = {}


def network() -> Network:
    """Read from the node, never assumed. The first block identifies the network, because many share a chain ID."""
    if "network" not in _known:
        node = besu()
        _known["network"] = Network(int(node.ask("eth_chainId"), 16), node.ask("eth_getBlockByNumber", "0x0", False)["hash"])
    return _known["network"]


def height() -> int:
    return int(besu().ask("eth_blockNumber"), 16)


def _rows(session: Session) -> dict[str, ChainContract]:
    query = select(ChainContract).where(ChainContract.network == network().genesis, ChainContract.deployer == besu().sender)
    return {row.name: row for row in session.scalars(query)}


def addresses(session: Session) -> dict[str, str]:
    """Where each contract is. They are deployed once, so the answer is remembered."""
    if "addresses" not in _known:
        rows = _rows(session)
        if set(NAMES) - rows.keys():
            raise NotReady("The smart contracts are still being deployed. Try again in a few seconds")
        _known["addresses"] = {name: rows[name].address for name in NAMES}
    return _known["addresses"]


def deployed(address: str) -> bool:
    return besu().ask("eth_getCode", address, "latest") != "0x"


_deploying = threading.Lock()


def deploy(session: Session) -> list[str]:
    """Deploys what is missing, in order. Every address is saved at once, so an interrupted run can continue."""
    node, done = besu(), []
    with _deploying:
        network_id, rows, top = network().genesis, _rows(session), height()
        for name in NAMES:
            row = rows.get(name)
            # A node that is still catching up does not have the contract yet, which is not the same as a lost one.
            if row and (deployed(row.address) or top < row.block):
                continue
            if row:
                logger.warning("The contract %s no longer exists on this network", name)
                session.delete(row)
                session.flush()
            at = {n: r.address for n, r in rows.items()}
            arguments = {ACCESS: (node.sender,), CUSTODY: (at.get(ACCESS), at.get(EVIDENCE))}.get(name, (at.get(ACCESS),))
            session.commit()  # frees the database while the network works
            receipt = node.transact(interface(name).deployment(*arguments), None)
            row = rows[name] = ChainContract(
                name=name, version=VERSION, network=network_id, deployer=node.sender, tx=receipt["transactionHash"],
                address=to_checksum_address(receipt["contractAddress"]), block=int(receipt["blockNumber"], 16),
            )
            session.add(row)
            if name == ACCESS:  # a new list of authorized wallets starts empty
                for wallet in session.scalars(select(UserWallet)):
                    wallet.roles = []
            session.commit()
            _known.pop("addresses", None)
            done.append(name)
            logger.info("Deployed %s at %s in block %s", name, row.address, row.block)
    return done


def forget() -> None:
    _known.clear()


def read(session: Session, name: str, method: str, *args):
    """Calls a reading function. Costs nothing and changes nothing."""
    result = besu().ask("eth_call", {"to": addresses(session)[name], "data": "0x" + interface(name).encode(method, *args).hex()}, "latest")
    if result == "0x":
        raise NotReady("The smart contract was not found on this network")
    return interface(name).decode(method, result)


REASONS = {
    "NotAuthorized": "The smart contract does not accept this wallet for this action",
    "AlreadyRegistered": "This is already registered on the blockchain",
    "AlreadyRecorded": "This is already recorded on the blockchain",
    "EvidenceNotRegistered": "Register the evidence with a wallet first. Custody events follow after that",
    "IncidentNotRegistered": "This incident is not registered yet",
    "NothingChanged": "Nothing changed since the last recorded version",
    "ReportNotRegistered": "Register the report first",
    "NotReportOwner": "Only the wallet that registered the report can record how it was shared",
    "EmptyValue": "An empty value cannot be registered",
    "InvalidBatch": "Between 1 and 50 events can be signed at once",
}


def reason(name: str, error: Refused) -> str:
    """What the contract answered, in words."""
    return REASONS.get(interface(name).name_of(error.data) or "", "") or str(error)


def explorer() -> str | None:
    """The explorer's address, while it runs. A link to a page that does not answer helps nobody."""
    if not settings.explorer_url:
        return None
    checked, works = _known.get("explorer", (0, False))
    if time.monotonic() - checked > 60 or not checked:
        works = True
        if settings.explorer_check_url:
            try:
                works = httpx.get(settings.explorer_check_url, timeout=2).status_code < 500
            except httpx.HTTPError:
                works = False
        _known["explorer"] = (time.monotonic(), works)
    return settings.explorer_url.rstrip("/") if works else None
