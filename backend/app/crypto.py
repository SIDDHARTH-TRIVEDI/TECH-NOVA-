"""Evidence encryption (AES-256-GCM, one key per file) and Ed25519 signatures."""

import hashlib
import os
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import VAULT, settings

MAGIC = b"SCV1"
CHUNK = 1024 * 1024
_master = AESGCM(bytes.fromhex(settings.master_key))


class VaultError(Exception):
    """The encrypted file is missing or was changed on disk."""


def wrap(secret: bytes, context: str) -> bytes:
    nonce = os.urandom(12)
    return nonce + _master.encrypt(nonce, secret, context.encode())


def unwrap(wrapped: bytes, context: str) -> bytes:
    return _master.decrypt(wrapped[:12], wrapped[12:], context.encode())


def _path(key: str) -> Path:
    if not key.replace("-", "").isalnum():  # keys are UUIDs we made, never user input
        raise VaultError("Invalid storage key")
    return VAULT / f"{key}.enc"


def _nonce(prefix: bytes, index: int, last: bool) -> bytes:
    # The counter and last-chunk flag make reordering or truncating chunks fail authentication.
    return prefix + index.to_bytes(4, "big") + bytes([last])


def store(key: str, source: BinaryIO) -> tuple[str, int]:
    """Encrypt a stream into the vault. Returns the SHA-256 and size of the original content."""
    path = _path(key)
    data_key, prefix = AESGCM.generate_key(256), os.urandom(7)
    cipher, digest, size, index = AESGCM(data_key), hashlib.sha256(), 0, 0
    try:
        with path.open("xb") as target:
            target.write(MAGIC + prefix + wrap(data_key, key))
            chunk = source.read(CHUNK)
            while True:
                following = source.read(CHUNK) if chunk else b""
                digest.update(chunk)
                size += len(chunk)
                target.write(cipher.encrypt(_nonce(prefix, index, not following), chunk, key.encode()))
                if not following:
                    break
                chunk, index = following, index + 1
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return digest.hexdigest(), size


def read(key: str) -> Iterator[bytes]:
    path = _path(key)
    if not path.exists():
        raise VaultError("The stored file is missing")
    try:
        with path.open("rb") as source:
            if source.read(4) != MAGIC:
                raise VaultError("The stored file is damaged")
            prefix = source.read(7)
            cipher = AESGCM(unwrap(source.read(12 + 32 + 16), key))
            index, block = 0, source.read(CHUNK + 16)
            while block:
                following = source.read(CHUNK + 16)
                yield cipher.decrypt(_nonce(prefix, index, not following), block, key.encode())
                block, index = following, index + 1
    except InvalidTag:
        raise VaultError("The stored file was changed on disk") from None


def hash_stored(key: str) -> str:
    digest = hashlib.sha256()
    for chunk in read(key):
        digest.update(chunk)
    return digest.hexdigest()


def discard(key: str) -> None:
    _path(key).unlink(missing_ok=True)


def new_signing_key(context: str) -> tuple[str, bytes]:
    """Returns the public key as hex, and the private key wrapped with the master key."""
    private = Ed25519PrivateKey.generate()
    return private.public_key().public_bytes_raw().hex(), wrap(private.private_bytes_raw(), context)


def sign(wrapped: bytes, context: str, message: str) -> str:
    return Ed25519PrivateKey.from_private_bytes(unwrap(wrapped, context)).sign(message.encode()).hex()


def signature_valid(public_key: str, signature: str, message: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key)).verify(
            bytes.fromhex(signature), message.encode()
        )
        return True
    except (InvalidSignature, ValueError):
        return False


_platform = Ed25519PrivateKey.from_private_bytes(
    hashlib.sha256(b"platform-signature" + bytes.fromhex(settings.master_key)).digest()
)
PLATFORM_PUBLIC_KEY = _platform.public_key().public_bytes_raw().hex()


def platform_sign(message: str) -> str:
    return _platform.sign(message.encode()).hex()
