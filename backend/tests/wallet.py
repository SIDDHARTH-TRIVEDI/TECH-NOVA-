"""A wallet for the tests. It does what MetaMask does: it signs a text, and it signs and sends a transaction."""

import secrets
import time

import httpx
import rlp
from eth_keys import keys
from eth_utils import keccak


class Wallet:
    def __init__(self, url: str = ""):
        self.key, self.url = keys.PrivateKey(secrets.token_bytes(32)), url
        self.address = self.key.public_key.to_checksum_address()

    def sign(self, text: str) -> str:
        data = text.encode()
        signature = self.key.sign_msg_hash(keccak(b"\x19Ethereum Signed Message:\n" + str(len(data)).encode() + data))
        return "0x" + (signature.to_bytes()[:64] + bytes([signature.v + 27])).hex()

    def ask(self, method: str, *params):
        body = httpx.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=10).json()
        if "error" in body:
            raise RuntimeError(body["error"])
        return body["result"]

    def send(self, request: dict, **changes) -> str:
        request = request | changes
        chain = int(self.ask("eth_chainId"), 16)
        nonce = int(self.ask("eth_getTransactionCount", self.address, "pending"), 16)
        fields = [nonce, 0, int(request.get("gas", "0x7a120"), 16), bytes.fromhex(request["to"][2:]), int(request.get("value", "0x0"), 16), bytes.fromhex(request["data"][2:])]
        s = self.key.sign_msg(rlp.encode([*fields, chain, 0, 0]))
        return self.ask("eth_sendRawTransaction", "0x" + rlp.encode([*fields, s.v + 35 + 2 * chain, s.r, s.s]).hex())

    def link(self, client) -> dict:
        challenge = client.post("/api/wallets/challenge", json={"address": self.address})
        assert challenge.status_code == 200, challenge.text
        body = challenge.json()
        response = client.post("/api/wallets", json={"challenge_id": body["id"], "signature": self.sign(body["message"])})
        assert response.status_code == 201, response.text
        return response.json()


def wait(check, seconds=40):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := check():
            return result
        time.sleep(0.3)
    raise AssertionError("Nothing happened in time")
