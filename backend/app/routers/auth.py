import secrets
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from fastapi.responses import RedirectResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import out, setup
from ..audit import audit, client_ip
from ..config import settings
from ..db import Db
from ..deps import COOKIE, SignedInUser, find_user, may_sign_in
from ..fields import AnyPassword, Email, Line, Name, NewPassword, State
from ..geo import STATES
from ..models import Role, User
from ..permissions import ROLE_KEYS, ROLES
from ..security import create_token, hash_password, login_ip_limit, login_limit, password_matches
from ..services import google

router = APIRouter(prefix="/api/auth", tags=["Sign-in"])
GOOGLE_COOKIE = "sentinel_google"
swagger_login = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)


class LoginIn(BaseModel):
    email: Annotated[str, StringConstraints(max_length=160)]
    password: AnyPassword


class PasswordIn(BaseModel):
    current_password: AnyPassword
    new_password: NewPassword


class SetupIn(BaseModel):
    full_name: Name
    email: Email
    password: NewPassword
    org_name: Name
    state: State
    city: Annotated[Line, Field(max_length=60)] = ""


def check_attempt(email: str) -> None:
    # Per address and account, so one attacker cannot lock everyone else out of an account.
    if not login_ip_limit.allow(client_ip.get()) or not login_limit.allow(f"{client_ip.get()}|{email}"):
        raise HTTPException(429, "Too many attempts. Wait 5 minutes and try again.")


def authenticate(session: Session, email: str, password: str) -> User:
    email = email.strip().lower().replace("\0", "")
    check_attempt(email)
    user = session.scalar(select(User).where(User.email == email))
    if not password_matches(password, user.password_hash if user else None) or not may_sign_in(user):
        audit(session, None, "auth.login", outcome="denied", label=email)
        session.commit()
        raise HTTPException(401, "Wrong email or password")
    login_limit.clear(f"{client_ip.get()}|{email}")
    audit(session, user, "auth.login", entity=user)
    session.commit()
    return user


def start_session(response: Response, user: User) -> None:
    response.set_cookie(
        COOKIE, create_token(user.id, user.session_version), max_age=settings.session_hours * 3600,
        httponly=True, samesite="strict", secure=settings.cookie_secure,
    )


@router.get("/site", summary="What the public pages need to know")
def site(session: Db):
    needed = setup.needed(session)
    return {"demo_mode": settings.demo_mode, "setup_needed": needed, "states": sorted(STATES) if needed else [],
            "google": google.page("/api/auth/google") if google.enabled() else None}


@router.post("/setup", status_code=201, summary="Create the first administrator. Works once, on an empty system")
def first_setup(body: SetupIn, response: Response, session: Db):
    check_attempt(body.email)
    session.get(Role, "admin", with_for_update=True)  # two requests at once take turns
    if not setup.needed(session):
        raise HTTPException(409, "This platform is already set up. Sign in instead.")
    if session.scalar(select(User.id).where(User.email == body.email)):
        raise HTTPException(409, "A demo account uses this email address. Choose another one.")
    user = setup.create_administrator(session, body.email, body.password, body.full_name, body.org_name, body.state, body.city, "First setup")
    session.commit()
    start_session(response, user)
    return out.me(user)


@router.post("/login")
def login(body: LoginIn, response: Response, session: Db):
    user = authenticate(session, body.email, body.password)
    start_session(response, user)
    return out.me(user)


def back_to_site(problem: str = "") -> RedirectResponse:
    response = RedirectResponse(google.page(f"/login?google={problem}" if problem else "/app"), 303)
    response.delete_cookie(GOOGLE_COOKIE, path="/api/auth/google", httponly=True, samesite="lax", secure=settings.cookie_secure)
    return response


@router.get("/google", summary="Sign in with Google: sends the browser to Google", response_class=RedirectResponse, status_code=303)
def google_start():
    if not google.enabled():
        raise HTTPException(404, "Sign in with Google is not set up")
    token = secrets.token_urlsafe(32)
    try:
        response = RedirectResponse(google.sign_in_address(token), 303)
    except google.GoogleError:
        return back_to_site("unavailable")
    # Lax, because the browser returns from another site. It only proves that the same browser started the sign-in.
    response.set_cookie(GOOGLE_COOKIE, token, max_age=600, path="/api/auth/google", httponly=True, samesite="lax", secure=settings.cookie_secure)
    return response


@router.get("/google/callback", summary="Sign in with Google: the browser returns here", response_class=RedirectResponse, status_code=303)
def google_callback(
    session: Db, state: str = "", code: str = "", error: str = "",
    sentinel_google: Annotated[str, Cookie(include_in_schema=False)] = "",
):
    if not google.enabled():
        raise HTTPException(404, "Sign in with Google is not set up")
    if error or not code:
        return back_to_site("cancelled" if error == "access_denied" else "failed")
    if not login_ip_limit.allow(client_ip.get()):
        return back_to_site("limit")
    try:
        claims = google.identify(sentinel_google, state, code)
    except google.GoogleError:
        return back_to_site("failed")
    user = session.scalar(select(User).where(User.google_sub == claims["sub"]))
    first = user is None
    if first and (email := google.trusted_email(claims)):
        # Only an account that an administrator created, and that belongs to no other Google account.
        user = session.scalar(select(User).where(User.email == email, User.google_sub.is_(None)))
    if user is None or not may_sign_in(user):
        audit(session, None, "auth.login", detail="Google", outcome="denied", label=str(claims.get("email", ""))[:160])
        session.commit()
        return back_to_site("unknown")
    user.google_sub = claims["sub"]
    if user.must_change_password:  # the administrator knows this password, so it stops working
        user.password_hash, user.must_change_password = hash_password(secrets.token_hex(32)), False
    audit(session, user, "auth.login", detail="Google, first time" if first else "Google", entity=user)
    session.commit()
    response = back_to_site()
    start_session(response, user)
    return response


@router.post("/token", summary="Sign in for the API documentation page")
def token(form: Annotated[OAuth2PasswordRequestForm, Depends()], session: Db):
    user = authenticate(session, form.username, form.password)
    return {"access_token": create_token(user.id, user.session_version), "token_type": "bearer"}


@router.post("/logout", status_code=204)
def logout(response: Response, session: Db, user: Annotated[User | None, Depends(find_user)]):
    if user:
        user.session_version += 1  # ends the session everywhere, not only in this browser
        audit(session, user, "auth.logout", entity=user)
        session.commit()
    response.delete_cookie(COOKIE, httponly=True, samesite="strict", secure=settings.cookie_secure)


@router.get("/me")
def me(user: SignedInUser):
    return out.me(user)


@router.post("/password")
def change_password(body: PasswordIn, response: Response, session: Db, user: SignedInUser):
    check_attempt(user.email)
    if user.is_demo and settings.demo_mode:
        raise HTTPException(403, "Demo account passwords stay fixed, so every evaluator can sign in")
    if not password_matches(body.current_password, user.password_hash):
        raise HTTPException(400, "The current password is wrong")
    if body.new_password == body.current_password:
        raise HTTPException(400, "Choose a password you are not already using")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.session_version += 1
    audit(session, user, "auth.password_change", entity=user)
    session.commit()
    start_session(response, user)
    return out.me(user)


@router.post("/onboarded")
def finish_onboarding(session: Db, user: SignedInUser):
    user.onboarded = True
    session.commit()
    return out.me(user)


@router.get("/demo-accounts", summary="Demo sign-ins. Empty unless DEMO_MODE is on")
def demo_accounts(session: Db):
    if not settings.demo_mode:
        return {"enabled": False, "accounts": []}
    users = session.scalars(select(User).where(User.is_demo, User.active)).all()
    first = {}
    for user in sorted(users, key=lambda u: u.created_at):
        first.setdefault(user.role, user)
    return {
        "enabled": True, "password": settings.demo_password,
        "accounts": [
            {"email": first[role].email, "name": first[role].full_name, "org": first[role].org.name,
             "role": role, "role_label": ROLES[role][0], "description": ROLES[role][1]}
            for role in ROLE_KEYS if role in first
        ],
    }
