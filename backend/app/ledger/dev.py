import hashlib
import json
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import take_turns
from ..crypto import PLATFORM_PUBLIC_KEY, platform_sign, signature_valid
from ..models import DevLedgerBlock
from . import Receipt, Record

FIRST = "0" * 64


def _hash(block: DevLedgerBlock) -> str:
    content = [block.number, block.record_key, block.sha256, block.recorded_at, block.previous_hash]
    return hashlib.sha256(json.dumps(content).encode()).hexdigest()


class DevLedger:
    mode = "dev"
    label = "Development ledger (not a blockchain)"
    is_blockchain = False

    def record(self, session: Session, items: list[tuple[bytes, str]]) -> list[Receipt]:
        take_turns(session, "dev_ledger")
        receipts = []
        for key, sha256 in items:
            block = session.scalar(select(DevLedgerBlock).where(DevLedgerBlock.record_key == key.hex()))
            if block is None:
                last = session.scalar(select(DevLedgerBlock).order_by(DevLedgerBlock.number.desc()).limit(1))
                block = DevLedgerBlock(
                    number=last.number + 1 if last else 1,
                    record_key=key.hex(),
                    sha256=sha256,
                    recorded_at=int(time.time()),
                    previous_hash=last.block_hash if last else FIRST,
                )
                block.block_hash = _hash(block)
                block.signature = platform_sign(block.block_hash)
                session.add(block)
                session.flush()
            elif block.sha256 != sha256:
                raise ValueError("A different hash is already recorded")
            receipts.append(Receipt(block.block_hash, block.number))
        return receipts

    def lookup(self, session: Session, key: bytes) -> Record | None:
        block = session.scalar(select(DevLedgerBlock).where(DevLedgerBlock.record_key == key.hex()))
        if block is None:
            return None
        if block.block_hash != _hash(block) or not signature_valid(
            PLATFORM_PUBLIC_KEY, block.signature, block.block_hash
        ):
            return Record("invalid", block.recorded_at, block.number)
        return Record(block.sha256, block.recorded_at, block.number)

    def status(self, session: Session) -> dict:
        return {"online": True, "height": session.scalar(select(func.max(DevLedgerBlock.number))) or 0, "contract": None}


ledger = DevLedger()
