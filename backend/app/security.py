"""Password hashing, session tokens and rate limits."""

import os
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

from .config import settings

# Each hash uses 64 MB of memory, so limit how many run at once.
_hashing = threading.Semaphore(4)


def hash_password(password: str) -> str:
    with _hashing:
        return Argon2id(
            salt=os.urandom(16), length=32, iterations=3, lanes=4, memory_cost=64 * 1024
        ).derive_phc_encoded(password.encode())


# Checked when the user does not exist, so both cases take equally long.
_UNKNOWN_USER_HASH = hash_password(os.urandom(16).hex())


def password_matches(password: str, password_hash: str | None) -> bool:
    try:
        with _hashing:
            Argon2id.verify_phc_encoded(password.encode(), password_hash or _UNKNOWN_USER_HASH)
    except InvalidKey:
        return False
    return password_hash is not None


def create_token(user_id: uuid.UUID, session_version: int) -> str:
    expires = datetime.now(UTC) + timedelta(hours=settings.session_hours)
    return jwt.encode(
        {"sub": str(user_id), "ver": session_version, "exp": expires}, settings.jwt_secret, "HS256"
    )


def read_token(token: str) -> tuple[uuid.UUID, int] | None:
    try:
        claims = jwt.decode(
            token, settings.jwt_secret, algorithms=["HS256"], options={"require": ["exp", "sub", "ver"]}
        )
        return uuid.UUID(claims["sub"]), claims["ver"]
    except (jwt.InvalidTokenError, ValueError):
        return None


class RateLimit:
    """Sliding window, kept in memory: run a single API process, or move this to a shared store."""

    def __init__(self, limit: int, window: int):
        self.limit, self.window = limit, window
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 10_000:
                self._hits = {k: v for k, v in self._hits.items() if v and v[-1] > now - self.window}
            recent = [t for t in self._hits.get(key, []) if t > now - self.window]
            allowed = len(recent) < self.limit
            if allowed:
                recent.append(now)
            self._hits[key] = recent
            return allowed

    def clear(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)


login_limit = RateLimit(settings.login_attempts, 300)
login_ip_limit = RateLimit(settings.login_attempts * 10, 300)
write_limit = RateLimit(settings.writes_per_minute, 60)
ai_limit = RateLimit(20, 60)
