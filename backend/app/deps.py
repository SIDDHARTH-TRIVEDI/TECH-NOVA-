import uuid
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, Request

from .config import settings
from .db import Db
from .models import User
from .permissions import can
from .security import read_token, write_limit

COOKIE = "sentinel_session"


def may_sign_in(user: User) -> bool:
    # Demo passwords are public, so those accounts stop working outside demo mode.
    return user.active and user.org.active and (settings.demo_mode or not user.is_demo)


def find_user(
    session: Db,
    sentinel_session: Annotated[str | None, Cookie(include_in_schema=False)] = None,
    authorization: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> User | None:
    token = sentinel_session
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    claims = read_token(token) if token else None
    if claims is None:
        return None
    # Read on every request, so role changes and deactivation apply immediately.
    user = session.get(User, claims[0])
    if user is None or not may_sign_in(user) or user.session_version != claims[1]:
        return None
    return user


def signed_in_user(request: Request, user: Annotated[User | None, Depends(find_user)]) -> User:
    if user is None:
        raise HTTPException(401, "Sign in to continue")
    if request.method != "GET" and not write_limit.allow(str(user.id)):
        raise HTTPException(429, "Too many requests. Wait a minute and try again.")
    return user


def current_user(user: Annotated[User, Depends(signed_in_user)]) -> User:
    if user.must_change_password:
        raise HTTPException(403, "Change your temporary password first")
    return user


SignedInUser = Annotated[User, Depends(signed_in_user)]
CurrentUser = Annotated[User, Depends(current_user)]


def allow(permission: str):
    """A user whose role has this permission. Which records they may touch is checked separately."""

    def check(user: CurrentUser) -> User:
        if not can(user.role, permission):
            raise HTTPException(403, "Your role does not allow this")
        return user

    return Annotated[User, Depends(check)]


def get_or_404(session, model, key: uuid.UUID, name: str):
    found = session.get(model, key)
    if found is None:
        raise HTTPException(404, f"{name} not found")
    return found
