"""Sign in with a Firebase ID token (used by the mobile app).

The app signs the user in with Firebase Authentication, then sends the ID token to
``POST /auth/firebase``. We verify it (RS256, Google's public keys, audience = our project,
issuer = securetoken) and answer with the normal backend token, so roles, WebSocket tickets,
logout and rate limiting work exactly as for the password login.

Access is an allowlist, not "any Firebase user": ``FIREBASE_USERS`` maps verified emails to a
role. Without it, anyone who can create an account in the Firebase project could read the API.
"""

import logging
import time

import jwt
from fastapi import HTTPException
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWKClientError

from . import config
from .auth import ROLES, User

log = logging.getLogger("firebase")

GOOGLE_JWKS_URL = (
    "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
)
_UNAUTH = {"WWW-Authenticate": "Bearer"}
_jwks: PyJWKClient | None = None


def enabled() -> bool:
    return bool(config.FIREBASE_PROJECT_ID)


def parse_users(spec: str) -> dict[str, str]:
    """ "email:role;email2:role2" -> {email (lower case): role}. Raises ValueError if malformed."""
    users: dict[str, str] = {}
    for entry in (e.strip() for e in spec.split(";")):
        if not entry:
            continue
        email, _, role = entry.rpartition(":")
        if not email or role not in ROLES or "@" not in email:
            raise ValueError(f"bad FIREBASE_USERS entry (expected email:role): {entry!r}")
        users[email.strip().lower()] = role
    return users


def _signing_key(token: str):
    """Google's public key for this token (cached by PyJWKClient)."""
    global _jwks
    if _jwks is None:
        _jwks = PyJWKClient(GOOGLE_JWKS_URL, cache_keys=True, lifespan=3600)
    return _jwks.get_signing_key_from_jwt(token).key


def verify_id_token(token: str) -> dict:
    """The verified claims of a Firebase ID token, or HTTPException 401 / 503."""
    project = config.FIREBASE_PROJECT_ID
    try:
        key = _signing_key(token)
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=project,
            issuer=f"https://securetoken.google.com/{project}",
            options={"require": ["exp", "iat", "aud", "iss", "sub"]},
            leeway=10,
        )
    except PyJWKClientConnectionError:
        log.warning("cannot fetch Google's signing keys")
        raise HTTPException(503, "cannot verify the Firebase token right now") from None
    except (PyJWKClientError, jwt.InvalidTokenError):
        raise HTTPException(401, "invalid Firebase token", headers=_UNAUTH) from None
    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub or len(sub) > 128:
        raise HTTPException(401, "invalid Firebase token", headers=_UNAUTH)
    if claims.get("auth_time", 0) > time.time() + 10:  # Firebase's own extra check
        raise HTTPException(401, "invalid Firebase token", headers=_UNAUTH)
    return claims


def user_from_claims(claims: dict) -> User:
    """Map verified claims to a backend user: verified email on the allowlist, else 403."""
    email = str(claims.get("email") or "").lower()
    if not email or claims.get("email_verified") is not True:
        raise HTTPException(403, "verify your email address first")
    try:
        role = parse_users(config.FIREBASE_USERS).get(email)
    except ValueError:
        log.error("FIREBASE_USERS is malformed; refusing every Firebase login")
        role = None
    if role is None:
        raise HTTPException(403, "this account is not allowed to use the API")
    return User(email, role)
