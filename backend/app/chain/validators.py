"""Lets validators 2 to 4 join a Besu network that was created with fewer. Runs once at each start:
python -m app.chain.validators

A validator joins when more than half of the present ones vote for it (QBFT). Four validators keep working when one
stops. This file has no other imports from the application, because it runs before the database is ready.
"""

import json
import re
import sys
import time
from pathlib import Path

import httpx
from eth_utils import keccak

# The first node must be a validator already. Node 2 is the one that browsers may reach, so it has no voting
# interface and joins last: by then the other three are enough.
NODES = ("besu", "besu-3", "besu-4", "besu-2")
STATIC_NODES = Path("/network/static-nodes.json")
WAIT_SECONDS = 60


def ask(node: str, method: str, *params):
    response = httpx.post(f"http://{node}:8545", json={"jsonrpc": "2.0", "method": method, "params": params, "id": 1}, timeout=5)
    body = response.json()
    if "error" in body:
        raise RuntimeError(f"{node} {method}: {body['error'].get('message')}")
    return body["result"]


def wait(what: str, check, deadline: float):
    while time.monotonic() < deadline:
        try:
            if result := check():
                return result
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(1)
    raise TimeoutError(f"Timed out waiting for {what}")


def main() -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    # enode://<public key>@<host>:<port>. A validator's address comes from its public key.
    keys = {host: key for key, host in re.findall(r"enode://([0-9a-f]{128})@([\w-]+):", " ".join(json.loads(STATIC_NODES.read_text())))}
    addresses = {node: "0x" + keccak(bytes.fromhex(keys[node]))[-20:].hex() for node in NODES}
    first = NODES[0]

    def height(node: str) -> int:
        return int(ask(node, "eth_blockNumber"), 16)

    def current() -> set[str]:
        return {address.lower() for address in ask(first, "qbft_getValidatorsByBlockNumber", "latest")}

    validators = wait("the validator list", current, deadline)
    for node, address in addresses.items():
        if address in validators:
            continue
        # A validator that is behind would only slow the others down.
        wait(f"{node} to catch up", lambda node=node: height(node) + 3 >= height(first), deadline)
        voters = [voter for voter, own in addresses.items() if own in validators and voter != NODES[-1]]
        for voter in voters:
            ask(voter, "qbft_proposeValidatorVote", address, True)
        validators = wait(f"{node} to be accepted", lambda address=address: address in (now := current()) and now, deadline)
        for voter in voters:
            ask(voter, "qbft_discardValidatorVote", address)
        print(f"{node} ({address}) is a validator now", flush=True)
    print(f"{len(validators)} validators", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # the network keeps working with the validators it has
        print(f"Not every validator could join: {error}. For an older network, run scripts/upgrade-network once.", file=sys.stderr, flush=True)
