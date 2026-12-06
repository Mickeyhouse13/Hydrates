"""Access control for the MH-100 API.

Three modes, chosen by what the operator configures:

* **Open (default).** No `MH100_API_KEY` and no user accounts: every request is allowed, as on a single isolated bench.
* **Shared key.** `MH100_API_KEY` set, no user accounts: the key (header, query parameter or the cookie the dashboard login mints)
  grants full access, recorded as the actor ``shared-key``. This is the long-standing mode and is unchanged.
* **Individual users.** At least one account exists (`python -m mh100_app.users add ...`): people sign in with their own name and
  password. Roles are **viewer** (review runs and export records the app already holds; no changes) and **operator** (create, start,
  pause, resume, finish and annotate runs, change the source). The shared key then only reads (viewer): it can no longer change
  anything, so every change is attributable to a person. Roles are enforced here, on the server, for every HTTP method that changes
  data (current and legacy endpoints alike); the acting user is stored with each new run event, note, flag and plan-tracking change.

Roles are re-read from the user table on every request, so disabling a user or changing a role takes effect immediately.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import secrets
import time
from dataclasses import dataclass
from http.cookies import SimpleCookie

from fastapi import Request
from fastapi.responses import JSONResponse

from . import identity

API_KEY_ENV_VAR = "MH100_API_KEY"
SESSION_COOKIE_NAME = "mh100_session"
SESSION_TTL_SECONDS = 12 * 60 * 60
READ_ONLY_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# POST routes that only compute from what the caller sends and change nothing stored: open to viewers.
VIEWER_POST_PATHS = ("/api/setup/inspect", "/api/kinetics/track", "/api/kinetics/mh100_fit")
SHARED_KEY_ACTOR = "shared-key"
MIN_PASSWORD_LENGTH = 10


@dataclass(frozen=True)
class Principal:
    username: str | None        # None only when access control is off
    role: str                   # 'viewer' | 'operator'
    via: str                    # 'open' | 'shared-key' | 'user'


def configured_api_key() -> str | None:
    """The operator-configured shared key, or None if none is set."""
    return os.environ.get(API_KEY_ENV_VAR) or None


def _store():
    """The application's storage (users live in its database); None before the app is configured."""
    try:
        from . import api
        return api._storage
    except Exception:
        return None


def users_exist() -> bool:
    st = _store()
    try:
        return bool(st is not None and st.count_users() > 0)
    except Exception:
        return False


def access_control_on() -> bool:
    return configured_api_key() is not None or users_exist()


# -- passwords ------------------------------------------------------------------------------------------------------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    n, r, p = 2 ** 14, 8, 1
    h = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${base64.b64encode(salt).decode()}${base64.b64encode(h).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, h = stored.split("$")
        if scheme != "scrypt":
            return False
        calc = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except (ValueError, TypeError, binascii.Error):
        return False


_DUMMY_HASH = hash_password("not-a-real-password")
_FAILS: dict[str, list[float]] = {}


def login_throttled(username: str) -> bool:
    now = time.time()
    recent = [t for t in _FAILS.get(username.lower(), []) if now - t < 60]
    _FAILS[username.lower()] = recent
    return len(recent) >= 5


def note_login_failure(username: str) -> None:
    _FAILS.setdefault(username.lower(), []).append(time.time())


def authenticate_user(username: str, password: str) -> Principal | None:
    """Principal for a correct username + password, else None (a dummy hash is checked for unknown names so timing is alike)."""
    st = _store()
    u = st.get_user(username) if st is not None else None
    ok = verify_password(password, u["password_hash"] if u else _DUMMY_HASH)
    if u and ok and not u["disabled"]:
        return Principal(u["username"], u["role"], "user")
    return None


# -- signed browser session -----------------------------------------------------------------------------------------

def _secret() -> bytes:
    k = configured_api_key()
    if k:
        return k.encode()
    st = _store()
    if st is not None:
        return st.meta("session_secret", lambda: secrets.token_hex(32)).encode()
    return b"mh100-no-store"


def _b64(s: str) -> str:
    return base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")


def _unb64(s: str) -> str:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)).decode()


def mint_session(who: str = SHARED_KEY_ACTOR, via: str = "shared-key") -> str:
    """Signed 12-hour browser cookie naming who signed in. The raw key or password never enters URLs or storage."""
    payload = f"{int(time.time())}.{via}.{_b64(who)}.{secrets.token_urlsafe(12)}"
    sig = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{payload}.{sig}".encode()).decode()


def session_principal(token: str | None) -> Principal | None:
    if not token or len(token) > 1024 or not access_control_on():
        return None
    try:
        raw = base64.urlsafe_b64decode(token.encode()).decode()
        issued, via, who64, nonce, sig = raw.split(".")
        age = time.time() - int(issued)
        if not 0 <= age <= SESSION_TTL_SECONDS or not nonce or len(sig) != 64 or via not in ("user", "shared-key"):
            return None
        expected = hmac.new(_secret(), f"{issued}.{via}.{who64}.{nonce}".encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        who = _unb64(who64)
    except (ValueError, UnicodeDecodeError, TypeError, binascii.Error):
        return None
    if via == "user":                                   # identity from the cookie, role and status from the table, every time
        st = _store()
        u = st.get_user(who) if st is not None else None
        return Principal(u["username"], u["role"], "user") if u and not u["disabled"] else None
    return shared_key_principal()


def valid_session(token: str | None) -> bool:
    return session_principal(token) is not None


def cookie_session(headers) -> str | None:
    try:
        jar = SimpleCookie()
        jar.load(headers.get("cookie", ""))
        item = jar.get(SESSION_COOKIE_NAME)
        return item.value if item is not None else None
    except Exception:
        return None


def request_key(headers, query_params) -> str | None:
    """The caller-supplied key: an `X-API-Key` header, or an `api_key` query parameter (the WebSocket handshake cannot set headers)."""
    return headers.get("x-api-key") or query_params.get("api_key")


def shared_key_principal() -> Principal:
    # with individual users the shared key only reads, so nothing can change without a named person behind it
    return Principal(SHARED_KEY_ACTOR, "viewer" if users_exist() else "operator", "shared-key")


def request_principal(headers, query_params) -> Principal | None:
    """Who is calling: None when unauthenticated; an open principal when access control is off."""
    if not access_control_on():
        return Principal(None, "operator", "open")
    required = configured_api_key()
    key = request_key(headers, query_params)
    if required is not None and isinstance(key, str) and hmac.compare_digest(key, required):
        return shared_key_principal()
    return session_principal(cookie_session(headers))


def is_authorized(headers, query_params) -> bool:
    return request_principal(headers, query_params) is not None


def role_allows(role: str, method: str, path: str) -> bool:
    if role == "operator" or method in READ_ONLY_METHODS:
        return True
    return method == "POST" and path in VIEWER_POST_PATHS


async def api_key_middleware(request: Request, call_next):
    """Authenticate /api/* calls, enforce the role on every request that changes data, and record who is acting.
    The HTML shell, fingerprinted assets and /api/auth/* stay public so the login page can render and sign in."""
    path = request.url.path
    if not path.startswith("/api/") or path.startswith("/api/auth/"):
        return await call_next(request)
    who = request_principal(request.headers, request.query_params)
    if who is None:
        return JSONResponse({"error": "missing or invalid credentials"}, status_code=401)
    if not role_allows(who.role, request.method, path):
        return JSONResponse({"error": "read-only access: your role can review runs and export records but not change them",
                             "code": "read_only_role", "role": who.role}, status_code=403)
    token = identity.set_actor(who.username)
    try:
        return await call_next(request)
    finally:
        identity.reset_actor(token)
