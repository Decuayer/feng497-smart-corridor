"""Authentication for the REST and WebSocket services.

- Users come from the AUTH_USERS env var ("name:password:role;name2:password2:role2").
  Passwords are kept only as PBKDF2 hashes in memory, never logged or returned.
- Fail closed: outside DEMO_MODE the app refuses to start without AUTH_USERS and a JWT_SECRET of
  32+ characters, or with AUTH_ENABLED=false. Demo users exist only when DEMO_MODE=true.
- Login returns a short-lived JWT (HS256). REST calls send it as "Authorization: Bearer <token>".
- Browsers cannot set headers on a WebSocket, and putting the real token in the URL would leak
  it into access logs. So the dashboard first POSTs /auth/ws-ticket (with its Bearer token) and
  gets a one-time ticket valid for a few seconds, then opens /ws?ticket=<ticket>.
- Roles, each including the one before: "viewer" reads; "operator" can also use the routing API;
  "admin" can also change data (for example the BPR link table).
- Signing out revokes the token on the server until it would have expired.
- Failed logins are rate limited per IP+username and per IP.
"""

import hashlib
import hmac
import logging
import secrets
import time
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import config

log = logging.getLogger("auth")

ROLES = ("viewer", "operator", "admin")  # lowest to highest
_ITERATIONS = 200_000
MIN_SECRET_LEN = 32  # HS256 needs a key of at least 256 bits (RFC 7518, section 3.2)
# Public demo credentials: used only when DEMO_MODE=true and AUTH_USERS is empty.
_DEMO_USERS = "admin:admin123:admin;operator:operator123:operator"
_UNAUTH = {"WWW-Authenticate": "Bearer"}


@dataclass(frozen=True)
class User:
    username: str
    role: str
    token_id: str = ""
    token_exp: float = 0.0


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)


class UserStore:
    def __init__(self, spec: str) -> None:
        self._users: dict[str, tuple[bytes, bytes, str]] = {}
        for entry in (e.strip() for e in spec.split(";")):
            if not entry:
                continue
            parts = entry.split(":")
            if len(parts) != 3 or parts[2] not in ROLES or not parts[0] or not parts[1]:
                raise ValueError(
                    f"bad AUTH_USERS entry (expected name:password:role): {parts[0]!r}"
                )
            name, password, role = parts
            salt = secrets.token_bytes(16)
            self._users[name] = (salt, _hash(password, salt), role)
        # Used so an unknown username costs the same time as a wrong password.
        self._dummy = (secrets.token_bytes(16), secrets.token_bytes(32))

    def verify(self, username: str, password: str) -> User | None:
        rec = self._users.get(username)
        salt, digest = (rec[0], rec[1]) if rec else self._dummy
        ok = hmac.compare_digest(_hash(password, salt), digest)
        return User(username, rec[2]) if rec and ok else None

    def __len__(self) -> int:
        return len(self._users)


class ConfigError(RuntimeError):
    """Unsafe or incomplete authentication settings: the app must not start."""


_HINT = "Run `python scripts/init_env.py` from the repo root, or use DEMO_MODE=true for a demo."


def load_credentials(
    users: str, secret: str, auth_enabled: bool, demo_mode: bool
) -> tuple[UserStore, str]:
    """Build the user store and the JWT secret, or raise ConfigError (fail closed)."""
    if demo_mode:
        log.warning("DEMO_MODE=true: demo data and relaxed login rules. Never expose this server.")
        if auth_enabled and not users:
            log.warning("AUTH_USERS not set: using the public DEMO credentials (see auth.py)")
    else:
        if not auth_enabled:
            raise ConfigError(f"AUTH_ENABLED=false is only allowed with DEMO_MODE=true. {_HINT}")
        if not users:
            raise ConfigError(f"AUTH_USERS is not set. {_HINT}")
        if len(secret) < MIN_SECRET_LEN:
            raise ConfigError(
                f"JWT_SECRET is missing or shorter than {MIN_SECRET_LEN} characters. {_HINT}"
            )
    if not secret:
        log.warning("JWT_SECRET not set: using a random one; a restart signs everyone out")
        secret = secrets.token_urlsafe(32)
    return UserStore(users or _DEMO_USERS), secret


store, SECRET = load_credentials(
    config.AUTH_USERS, config.JWT_SECRET, config.AUTH_ENABLED, config.DEMO_MODE
)


# ---- tokens ------------------------------------------------------------------
def create_token(user: User, ttl_s: int | None = None) -> tuple[str, int]:
    ttl = config.JWT_EXPIRE_MIN * 60 if ttl_s is None else ttl_s
    now = int(time.time())
    payload = {
        "sub": user.username,
        "role": user.role,
        "iat": now,
        "exp": now + ttl,
        "jti": secrets.token_urlsafe(16),
    }
    return jwt.encode(payload, SECRET, algorithm="HS256"), ttl


def decode_token(token: str) -> User:
    try:
        p = jwt.decode(
            token, SECRET, algorithms=["HS256"], options={"require": ["exp", "sub", "role", "jti"]}
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "token expired", headers=_UNAUTH) from None
    except jwt.InvalidTokenError:
        raise HTTPException(401, "invalid token", headers=_UNAUTH) from None
    if p["role"] not in ROLES:
        raise HTTPException(401, "invalid token", headers=_UNAUTH)
    if p["jti"] in _revoked:
        raise HTTPException(401, "token revoked", headers=_UNAUTH)
    return User(p["sub"], p["role"], p["jti"], p["exp"])


_revoked: dict[str, float] = {}  # token id -> its expiry


def revoke(user: User) -> None:
    now = time.time()
    for jti in [j for j, exp in _revoked.items() if exp < now]:
        del _revoked[jti]
    if user.token_id:
        _revoked[user.token_id] = user.token_exp


# ---- FastAPI dependencies -------------------------------------------------------
_bearer = HTTPBearer(auto_error=False)


_bearer_dep = Depends(_bearer)


def current_user(creds: HTTPAuthorizationCredentials | None = _bearer_dep) -> User:
    if not config.AUTH_ENABLED:
        return User("anonymous", "admin")
    if creds is None:
        raise HTTPException(401, "authentication required", headers=_UNAUTH)
    return decode_token(creds.credentials)


def require_role(minimum: str):
    """Dependency: the user's role must be `minimum` or higher."""

    def check(user: User = Depends(current_user)) -> User:  # noqa: B008
        if ROLES.index(user.role) < ROLES.index(minimum):
            raise HTTPException(403, f"{minimum} role required")
        return user

    return check


require_operator = require_role("operator")
require_admin = require_role("admin")


# ---- login rate limiting ------------------------------------------------------------
_fails: dict[str, list[float]] = {}


def _recent(key: str) -> list[float]:
    cutoff = time.time() - config.LOGIN_WINDOW_S
    hits = [t for t in _fails.get(key, []) if t > cutoff]
    if hits:
        _fails[key] = hits
    else:
        _fails.pop(key, None)
    return hits


def check_rate_limit(ip: str, username: str) -> None:
    """Raise 429 if this IP+username or this IP failed too often in the last minute."""
    if (
        len(_recent(f"u|{ip}|{username.lower()}")) >= config.LOGIN_MAX_FAILS
        or len(_recent(f"i|{ip}")) >= config.LOGIN_MAX_FAILS * 4
    ):
        raise HTTPException(
            429,
            "too many failed logins, try again later",
            headers={"Retry-After": str(config.LOGIN_WINDOW_S)},
        )


def record_failure(ip: str, username: str) -> None:
    now = time.time()
    for key in (f"u|{ip}|{username.lower()}", f"i|{ip}"):
        _fails.setdefault(key, []).append(now)
    if len(_fails) > 10_000:  # bound memory against random-username floods
        for key in list(_fails):
            _recent(key)


def clear_failures(ip: str, username: str) -> None:
    _fails.pop(f"u|{ip}|{username.lower()}", None)


def reset_rate_limits() -> None:
    _fails.clear()


# ---- one-time WebSocket tickets --------------------------------------------------------
_tickets: dict[str, tuple[User, float]] = {}


def issue_ticket(user: User) -> str:
    now = time.time()
    for t in [t for t, (_, exp) in _tickets.items() if exp < now]:
        del _tickets[t]
    ticket = secrets.token_urlsafe(24)
    _tickets[ticket] = (user, now + config.WS_TICKET_TTL_S)
    return ticket


def redeem_ticket(ticket: str | None) -> User | None:
    """Single use: the ticket is removed whether or not it is still valid."""
    rec = _tickets.pop(ticket, None) if ticket else None
    return rec[0] if rec and rec[1] >= time.time() else None
