"""Deploys missing smart contracts and prints all addresses. The API does the same when it starts.

docker compose exec api python -m app.chain.deploy
"""

from sqlalchemy import select

from ..db import write_session
from ..models import ChainContract
from . import contracts


def main() -> None:
    with write_session() as session:
        done, network = contracts.deploy(session), contracts.network()
        print(f"Chain ID {network.chain_id}, first block {network.genesis}")
        rows = {r.name: r for r in session.scalars(select(ChainContract).where(ChainContract.network == network.genesis, ChainContract.deployer == contracts.besu().sender))}
        for name in contracts.NAMES:
            print(f"{name:28} {rows[name].address}  version {rows[name].version}, block {rows[name].block}{'  (new)' if name in done else ''}")


if __name__ == "__main__":
    main()
