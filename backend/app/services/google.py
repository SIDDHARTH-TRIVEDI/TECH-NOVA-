"""Sign in with Google (OpenID Connect). The server talks to Google, so no script from Google runs on the website.

Google only says who somebody is. Who may enter, and with which role, is decided by the accounts on this platform.
"""

import base64
import hashlib
import hmac
import logging
import time
from urllib.parse import urlencode

import httpx
import jwt

from ..config import settings

DISCOVERY = "https://accounts.google.com/.well-known/openid-configuration"
ISSUERS = ["https://accounts.google.com", "accounts.google.com"]
logger = logging.getLogger(__name__)
_configuration: tuple[float, dict] = (0, {})


class GoogleError(Exception):
    """Google could not be reached, or its answer cannot be trusted."""


def enabled() -> bool:
    return bool(settings.google_client_id and settings.google_client_secret)


def page(path: str) -> str:
    return settings.site_url.rstrip("/") + path


def _get(url: str) -> dict:
    return httpx.get(url, timeout=10).raise_for_status().json()


def _endpoint(name: str) -> str:
    global _configuration
    if _configuration[0] < time.monotonic():
        _configuration = (time.monotonic() + 3600, _get(DISCOVERY))
    return _configuration[1][name]


def _part(name: str, token: str) -> str:
    """State, nonce and code verifier all come from the random token in the visitor's cookie."""
    return hmac.new(settings.jwt_secret.encode(), f"google-{name}:{token}".encode(), hashlib.sha256).hexdigest()


def sign_in_address(token: str) -> str:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(_part("verifier", token).encode()).digest()).rstrip(b"=").decode()
    query = {
        "client_id": settings.google_client_id, "response_type": "code", "scope": "openid email",
        "redirect_uri": page("/api/auth/google/callback"), "state": _part("state", token), "nonce": _part("nonce", token),
        "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account",
    }
    try:
        return f"{_endpoint('authorization_endpoint')}?{urlencode(query)}"
    except (httpx.HTTPError, ValueError, KeyError) as error:
        logger.warning("Google sign-in is unavailable: %s", error)
        raise GoogleError from error


def identify(token: str, state: str, code: str) -> dict:
    """The checked claims of the person who signed in with Google."""
    if not token or not hmac.compare_digest(state.encode(), _part("state", token).encode()):
        raise GoogleError("The answer does not belong to this browser")
    try:
        answer = httpx.post(_endpoint("token_endpoint"), timeout=10, data={
            "code": code, "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
            "redirect_uri": page("/api/auth/google/callback"), "grant_type": "authorization_code", "code_verifier": _part("verifier", token),
        }).json()
        if "id_token" not in answer:
            raise ValueError(f"Google answered {answer.get('error', 'without a reason')}")  # for example invalid_client: wrong secret
        keys = jwt.PyJWKSet.from_dict(_get(_endpoint("jwks_uri")))
        claims = jwt.decode(
            answer["id_token"], keys[jwt.get_unverified_header(answer["id_token"])["kid"]], algorithms=["RS256"],
            audience=settings.google_client_id, issuer=ISSUERS, leeway=60, options={"require": ["exp", "iat", "iss", "aud", "sub", "nonce"]},
        )
        if not hmac.compare_digest(str(claims["nonce"]).encode(), _part("nonce", token).encode()):
            raise ValueError("The token belongs to another sign-in")
    except (httpx.HTTPError, jwt.PyJWTError, ValueError, KeyError, AttributeError) as error:
        logger.warning("Google sign-in failed: %s", error)
        raise GoogleError from error
    return claims


def trusted_email(claims: dict) -> str:
    """The address, if Google itself manages it. For any other address, Google cannot know who owns it today."""
    email = str(claims.get("email", "")).strip().lower()
    verified = claims.get("email_verified") in (True, "true")
    return email if verified and (email.endswith("@gmail.com") or claims.get("hd")) else ""
