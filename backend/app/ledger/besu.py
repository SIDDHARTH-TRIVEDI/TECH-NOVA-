"""Records hashes in the EvidenceRegistry contract. Nothing but hashes and opaque keys leaves the platform."""

import json
import threading
import time
from pathlib import Path

import httpx
import rlp
from eth_abi import decode, encode
from eth_keys import keys
from eth_utils import keccak
from sqlalchemy.orm import Session

from ..config import settings
from . import LedgerUnavailable, Receipt, Record

BYTECODE = bytes.fromhex(
    json.loads((Path(__file__).parents[1] / "contracts" / "EvidenceRegistry.json").read_text())["bytecode"]
)
RECORD = keccak(text="record(bytes32,bytes32)")[:4]
GET = keccak(text="get(bytes32)")[:4]
RECORDED = "0x" + keccak(text="EvidenceRecorded(bytes32,bytes32,uint64)").hex()
WAIT_SECONDS = 30
PAUSE_SECONDS = 3  # after a failed connection


class Refused(LedgerUnavailable):
    """The node answered, but it does not accept this call. A contract adds the reason as data."""

    def __init__(self, message: str, data: str | None):
        super().__init__(message)
        self.data = data


class BesuLedger:
    mode = "besu"
    label = "Hyperledger Besu (permissioned network)"
    is_blockchain = True

    def __init__(self):
        self._signer = keys.PrivateKey(bytes.fromhex(settings.besu_signer_key))
        self._sender = self._signer.public_key.to_checksum_address()
        # The contract is the signer's first transaction, which fixes its address in advance.
        address = keccak(rlp.encode([self._signer.public_key.to_canonical_address(), 0]))[-20:]
        self.contract = "0x" + address.hex()
        self._http = httpx.Client(timeout=5)
        self._down_until = 0.0
        self._lock = threading.Lock()  # transactions are numbered, so only one batch may run at a time

    def _rpc(self, method: str, *params):
        # A page may ask about many records. When the node is down, only the first question waits for the timeout.
        if time.monotonic() < self._down_until:
            raise LedgerUnavailable("The blockchain could not be reached")
        try:
            response = self._http.post(
                settings.besu_url, json={"jsonrpc": "2.0", "method": method, "params": params, "id": 1}
            )
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as error:
            self._down_until = time.monotonic() + PAUSE_SECONDS
            raise LedgerUnavailable("The blockchain could not be reached") from error
        if "error" in body:
            data = body["error"].get("data")
            raise Refused(f"The blockchain refused the request: {body['error'].get('message')}", data if isinstance(data, str) else None)
        return body["result"]

    def ask(self, method: str, *params):
        """A question to the node, for the wallet functions in app/chain."""
        return self._rpc(method, *params)

    @property
    def sender(self) -> str:
        """The platform's own account."""
        return self._sender

    def transact(self, data: bytes, to: str | None, value: int = 0) -> dict:
        """Sends one transaction from the platform's account and waits until it succeeded."""
        with self._lock:
            self._prepare()
            tx = self._send(data, to, value)
            receipt = self._wait(lambda: self._rpc("eth_getTransactionReceipt", tx), "the transaction")
        if int(receipt["status"], 16) != 1:
            raise Refused(f"The transaction {tx} failed", receipt.get("revertReason"))
        return receipt

    def _nonce(self) -> int:
        return int(self._rpc("eth_getTransactionCount", self._sender, "pending"), 16)

    def _send(self, data: bytes, to: str | None, value: int = 0) -> str:
        call = {"from": self._sender, "data": "0x" + data.hex(), "gasPrice": "0x0", "value": hex(value)} | ({"to": to} if to else {})
        gas = int(self._rpc("eth_estimateGas", call), 16) * 12 // 10
        chain_id = int(self._rpc("eth_chainId"), 16)
        fields = [self._nonce(), 0, gas, bytes.fromhex(to[2:]) if to else b"", value, data]
        # EIP-155: signing the chain id stops the transaction being replayed on another chain.
        signature = self._signer.sign_msg(rlp.encode([*fields, chain_id, 0, 0]))
        signed = [*fields, signature.v + 35 + 2 * chain_id, signature.r, signature.s]
        return self._rpc("eth_sendRawTransaction", "0x" + rlp.encode(signed).hex())

    @staticmethod
    def _wait(check, what: str):
        deadline = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < deadline:
            if result := check():
                return result
            time.sleep(0.3)
        raise LedgerUnavailable(f"Timed out waiting for {what}")

    def _deployed(self) -> bool:
        return self._rpc("eth_getCode", self.contract, "latest") != "0x"

    def _prepare(self) -> None:
        """The EvidenceRegistry has to be this account's first transaction, whatever is sent after it."""
        if not self._deployed():
            if self._nonce() == 0:
                self._send(BYTECODE, None)
            self._wait(self._deployed, "the contract to be deployed")

    def record(self, session: Session, items: list[tuple[bytes, str]]) -> list[Receipt]:
        """Record (key, SHA-256) pairs in order and wait for them. Safe to retry."""
        with self._lock:
            self._prepare()
            sent = {
                key: self._send(RECORD + encode(["bytes32", "bytes32"], [key, bytes.fromhex(sha256)]), self.contract)
                for key, sha256 in items
                if self._read(key) is None
            }
            for tx in sent.values():
                self._wait(lambda tx=tx: self._rpc("eth_getTransactionReceipt", tx), "the transaction")
            receipts = []
            for key, sha256 in items:
                record = self._read(key)
                if record is None or record.sha256 != sha256:
                    raise ValueError("The blockchain holds a different hash for this record")
                receipts.append(Receipt(sent.get(key) or self._find_tx(key, record.block), record.block))
            return receipts

    def _read(self, key: bytes) -> Record | None:
        data = GET + encode(["bytes32"], [key])
        result = self._rpc("eth_call", {"to": self.contract, "data": "0x" + data.hex()}, "latest")
        if result == "0x":  # the contract is not deployed yet
            return None
        sha256, recorded_at, block = decode(["bytes32", "uint64", "uint64"], bytes.fromhex(result[2:]))
        return Record(sha256.hex(), recorded_at, block) if recorded_at else None

    def _find_tx(self, key: bytes, block: int) -> str:
        query = {
            "address": self.contract, "fromBlock": hex(block), "toBlock": hex(block),
            "topics": [RECORDED, "0x" + key.hex()],
        }
        return self._rpc("eth_getLogs", query)[0]["transactionHash"]

    def lookup(self, session: Session, key: bytes) -> Record | None:
        return self._read(key)

    def status(self, session: Session) -> dict:
        try:
            height = int(self._rpc("eth_blockNumber"), 16)
        except LedgerUnavailable:
            return {"online": False, "height": None, "contract": self.contract}
        return {"online": True, "height": height, "contract": self.contract}


ledger = BesuLedger()
