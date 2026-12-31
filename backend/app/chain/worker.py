"""Keeps contracts, wallets and transactions in step with the blockchain, and tries again until it works."""

import logging
import threading

from sqlalchemy import event as sql_event
from sqlalchemy.orm import Session

from ..config import settings
from ..db import write_session
from ..ledger import LedgerUnavailable
from ..models import ChainTransaction, User, UserWallet
from . import contracts, transactions, wallets

logger = logging.getLogger(__name__)


class Worker:
    IDLE_SECONDS = 15
    BUSY_SECONDS = 1  # while a transaction waits for its block

    def __init__(self):
        self._wake = threading.Event()
        self._stopping = False
        self._thread: threading.Thread | None = None
        self.problem: str | None = None

    def start(self) -> None:
        if settings.ledger_mode != "besu":
            return
        self._stopping = False
        self._thread = threading.Thread(target=self._run, name="chain-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=35)

    def notify(self) -> None:
        self._wake.set()

    def step(self) -> int:
        """One round. Returns how many transactions still wait for the network."""
        with write_session() as session:
            contracts.deploy(session)
            wallets.synchronize(session)
            waiting = transactions.watch(session)
            session.commit()
            return waiting

    def _run(self) -> None:
        pause = 0
        while not self._stopping:
            self._wake.wait(pause)
            self._wake.clear()
            if self._stopping:
                return
            pause = self.IDLE_SECONDS
            try:
                if self.step():
                    pause = self.BUSY_SECONDS
                self.problem = None
            except LedgerUnavailable as error:
                contracts.forget()  # the network may be another one when it comes back
                if self.problem != str(error):
                    logger.warning("The wallet functions are waiting: %s", error)
                self.problem = str(error)
            except Exception:
                logger.exception("The blockchain worker failed, will retry")


worker = Worker()


@sql_event.listens_for(Session, "before_flush")
def _notice(session: Session, *_) -> None:
    # A changed role, a closed account or a new transaction should not wait for the next round.
    if any(isinstance(item, (User, UserWallet, ChainTransaction)) for item in [*session.new, *session.dirty]):
        session.info["chain"] = True


@sql_event.listens_for(Session, "after_commit")
def _after_commit(session: Session) -> None:
    if session.info.pop("chain", False) and threading.current_thread().name != "chain-worker":
        worker.notify()
