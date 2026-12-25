"""Where integrity hashes are recorded. Every record remembers which ledger holds it.

dev   A signed, hash-linked table in the application database. Useful for development. NOT a blockchain.
besu  The EvidenceRegistry smart contract on a permissioned Hyperledger Besu network.
"""

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.orm import Session

from ..config import settings


class LedgerUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Record:
    sha256: str
    recorded_at: int
    block: int


@dataclass(frozen=True)
class Receipt:
    tx: str
    block: int


class Ledger(Protocol):
    mode: str
    label: str
    is_blockchain: bool

    def record(self, session: Session, items: list[tuple[bytes, str]]) -> list[Receipt]: ...
    def lookup(self, session: Session, key: bytes) -> Record | None: ...
    def status(self, session: Session) -> dict: ...


def get_ledger(mode: str | None = None) -> Ledger:
    """The ledger holding a record, or the active one for new records."""
    if (mode or settings.ledger_mode) == "besu":
        from .besu import ledger
    else:
        from .dev import ledger
    return ledger
