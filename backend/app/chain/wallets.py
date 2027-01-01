"""Which wallet belongs to whom, and what it may do.

A signature proves control of a wallet. It does not prove who the person is. So a wallet counts only after an
administrator approved it, and only as long as the account behind it keeps its role.
"""

import logging
import secrets
from datetime import timedelta

from eth_keys import keys
from eth_keys.exceptions import BadSignature, ValidationError
from eth_utils import is_address, keccak, to_checksum_address
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import settings
from ..ledger import LedgerUnavailable
from ..models import User, UserWallet, WalletChallenge, now
from ..permissions import CHAIN_ROLES, can, chain_roles
from ..services.system import notify
from . import contracts

logger = logging.getLogger(__name__)
MINUTES = 5
STATEMENT = "Link this wallet to your SENTINEL CORE account. This is only a signature. It sends no transaction and costs nothing."


def clean(address: str) -> str:
    if not is_address(address):
        raise HTTPException(422, "This is not a wallet address")
    return to_checksum_address(address)


def active(session: Session, user: User) -> UserWallet | None:
    return session.scalar(select(UserWallet).where(UserWallet.user_id == user.id, UserWallet.status != "revoked"))


def challenge(session: Session, user: User, address: str, site: str) -> WalletChallenge:
    """A text in the format of EIP-4361, which wallets show clearly and compare with the address of the website."""
    address, issued = clean(address), now()
    check_free(session, user, address)
    message = "\n".join((
        f"{site.partition('://')[2]} wants you to sign in with your Ethereum account:", address, "", STATEMENT, "",
        f"URI: {site}", "Version: 1", f"Chain ID: {contracts.network().chain_id}", f"Nonce: {secrets.token_hex(16)}",
        f"Issued At: {issued:%Y-%m-%dT%H:%M:%SZ}", f"Expiration Time: {issued + timedelta(minutes=MINUTES):%Y-%m-%dT%H:%M:%SZ}",
    ))
    item = WalletChallenge(user_id=user.id, address=address, message=message, expires_at=issued + timedelta(minutes=MINUTES))
    session.execute(delete(WalletChallenge).where(WalletChallenge.user_id == user.id))  # only the newest one counts
    session.add(item)
    session.commit()
    return item


def check_free(session: Session, user: User, address: str) -> None:
    if not chain_roles(user.role):
        raise HTTPException(403, "Your role does not sign anything on the blockchain")
    if mine := active(session, user):
        raise HTTPException(409, f"Your account already has a wallet, {mine.address}. Remove it before you link another one")
    if session.scalar(select(UserWallet.id).where(UserWallet.address == address, UserWallet.status != "revoked")):
        raise HTTPException(409, "This wallet is already linked to another account")


def signer_of(message: str, signature: str) -> str | None:
    """The address whose key made this signature (personal_sign, EIP-191)."""
    try:
        raw = bytes.fromhex(signature.removeprefix("0x"))
        if len(raw) != 65:
            return None
        text = message.encode()
        digest = keccak(b"\x19Ethereum Signed Message:\n" + str(len(text)).encode() + text)
        return keys.Signature(raw[:64] + bytes([raw[64] - 27 if raw[64] >= 27 else raw[64]])).recover_public_key_from_msg_hash(digest).to_checksum_address()
    except (ValueError, BadSignature, ValidationError):
        return None


def link(session: Session, user: User, challenge_id, signature: str) -> UserWallet:
    item = session.scalar(select(WalletChallenge).where(WalletChallenge.id == challenge_id, WalletChallenge.user_id == user.id).with_for_update())
    if item is None or item.used_at or item.expires_at < now():
        raise HTTPException(409, "This request is no longer valid. Connect the wallet again")
    item.used_at = now()  # one attempt, whatever its result
    if signer_of(item.message, signature) != item.address:
        audit(session, user, "wallet.link", item.address, "The signature does not belong to this wallet", "denied", entity=item)
        session.commit()
        raise HTTPException(403, "The signature does not belong to this wallet")
    check_free(session, user, item.address)
    wallet = UserWallet(user=user, address=item.address, roles=[])
    session.add(wallet)
    admins = [u for u in session.scalars(select(User).where(User.active)) if can(u.role, "wallet.manage")]
    notify(session, admins, f"Wallet waiting for approval: {user.full_name}", item.address, "/app/blockchain", skip=user)
    audit(session, user, "wallet.link", item.address, "Control of the wallet proved by a signature", entity=wallet)
    session.commit()
    return wallet


def decide(session: Session, wallet: UserWallet, admin: User, approve: bool) -> UserWallet:
    if wallet.status != "pending":
        raise HTTPException(409, "This wallet was already decided")
    if approve and not chain_roles(wallet.user.role):
        raise HTTPException(409, "The role of this account does not sign anything on the blockchain")
    wallet.status, wallet.decided_by, wallet.decided_at = "approved" if approve else "revoked", admin, now()
    notify(session, [wallet.user], "Your wallet was approved" if approve else "Your wallet was not approved", wallet.address, "/app/blockchain", skip=admin)
    audit(session, admin, "wallet.approve" if approve else "wallet.reject", wallet.address, wallet.user.full_name, entity=wallet)
    session.commit()
    return wallet


def revoke(session: Session, wallet: UserWallet, by: User) -> UserWallet:
    if wallet.status == "revoked":
        raise HTTPException(409, "This wallet was already removed")
    if wallet.user_id != by.id:
        wallet.decided_by, wallet.decided_at = by, now()
        notify(session, [wallet.user], "Your wallet was removed", wallet.address, "/app/blockchain")
    wallet.status = "revoked"
    audit(session, by, "wallet.revoke", wallet.address, wallet.user.full_name, entity=wallet)
    session.commit()
    return wallet


def wanted(wallet: UserWallet) -> list[str]:
    """What the smart contract should allow. A changed role or a closed account changes the answer at once."""
    works = wallet.status == "approved" and wallet.user.active and wallet.user.org.active
    return chain_roles(wallet.user.role) if works else []


def synchronize(session: Session) -> int:
    """Tells the smart contract about every change. Withdrawals go first. Returns how many wallets were changed."""
    node = contracts.besu()
    changed = [w for w in session.scalars(select(UserWallet)).unique() if w.roles != wanted(w)]
    # Somebody else may have the same address later, so an old, removed row must not take their roles away.
    owned = {w.address for w in session.scalars(select(UserWallet).where(UserWallet.status == "approved")).unique()}
    for wallet in sorted(changed, key=lambda w: len(wanted(w))):
        roles = wanted(wallet)
        if roles or wallet.address not in owned or wallet.status == "approved":
            to = contracts.addresses(session)[contracts.ACCESS]
            data = contracts.interface(contracts.ACCESS).encode("setWalletRoles", wallet.address, *(name in roles for name in CHAIN_ROLES))
            session.commit()
            wallet.access_tx = node.transact(data, to)["transactionHash"]
        wallet.roles = roles
        audit(session, None, "wallet.roles", wallet.address, f"{wallet.user.full_name}: " + (", ".join(roles) or "all roles withdrawn"), label="Blockchain service", entity=wallet, tx=wallet.access_tx)
        session.commit()
    # Also wallets from before the platform's account had test ETH.
    for wallet in session.scalars(select(UserWallet).where(UserWallet.status == "approved", UserWallet.funding_tx.is_(None))).unique():
        if wallet.roles:
            fund(session, wallet)
    return len(changed)


def fund(session: Session, wallet: UserWallet) -> None:
    """A little test ETH, so the wallet shows a balance. Transactions here are free, so nothing depends on it."""
    node, amount = contracts.besu(), int(settings.wallet_test_eth * 10**18)
    try:
        if amount <= 0 or int(node.ask("eth_getBalance", wallet.address, "latest"), 16) >= amount:
            return
        if int(node.ask("eth_getBalance", node.sender, "latest"), 16) < amount:
            return  # tried again in the next round
        session.commit()
        wallet.funding_tx = node.transact(b"", wallet.address, amount)["transactionHash"]
        session.commit()
    except LedgerUnavailable as error:
        logger.warning("Could not send test ETH to %s: %s", wallet.address, error)


def require(session: Session, user: User, role: str) -> UserWallet:
    """The wallet this person may sign with now, or a clear answer why there is none."""
    if not can(user.role, f"chain.{role}"):
        raise HTTPException(403, "Your role does not allow this")
    wallet = active(session, user)
    if wallet is None:
        raise HTTPException(409, "Link your wallet first, on the page Blockchain & Wallet")
    if wallet.status == "pending":
        raise HTTPException(409, "Your wallet is waiting for the approval of an administrator")
    if role not in wallet.roles:
        raise HTTPException(409, "The smart contract is being told about your wallet. Try again in a few seconds")
    return wallet


def owners(session: Session) -> dict[str, UserWallet]:
    """Who used which address, for showing names next to records. The newest owner of an address wins."""
    query = select(UserWallet).where(UserWallet.decided_at.is_not(None)).order_by(UserWallet.created_at)
    return {w.address: w for w in session.scalars(query).unique()}
