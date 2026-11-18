"""Opt-in access control for the MH-100 API (audit fix, 2026-11-17).

This app is built for a single local lab bench, and its long-standing default (no `MH100_API_KEY` set)
is left exactly as open as it always was -- changing that default would break the documented zero-config
`uvicorn mh100_app.main:app` workflow every existing local setup relies on. An independent review
correctly flagged that unrestricted CORS (`allow_origins=["*"]`) plus no authentication at all is not an
acceptable combination the moment this app is reachable from anything beyond the operator's own machine
(a shared lab network, a VPN, a port forward). This module is the "appropriate access control" that
review asked for: a single shared API key, checked on every HTTP request and the WebSocket endpoint, that
an operator turns on by setting `MH100_API_KEY` before exposing the app past localhost.

This deliberately does not attempt per-user accounts, roles, or session auth -- for a single-bench
monitoring tool with one browser tab open at a time, a shared secret an operator sets once is the right
amount of mechanism, not a placeholder for something more elaborate. `docs/` and `main.py`'s own CORS
default are updated alongside this to point an operator at it rather than leaving unrestricted CORS as
the only configuration a reader sees.
"""
from __future__ import annotations

import os
import base64
import binascii
import hashlib
import hmac
import secrets
import time
from http.cookies import SimpleCookie

from fastapi import Request
from fastapi.responses import JSONResponse

API_KEY_ENV_VAR = "MH100_API_KEY"

# Paths that stay reachable without the key even when one is configured: the OpenAPI/docs UIs (so an
# operator can see how to authenticate) and the SPA's own static assets (the dashboard has to be able to
# load before it can send the key on its API calls). The /api/* routes are protected except /api/auth/*; WebSockets
# have their own handshake authorization.
SESSION_COOKIE_NAME = "mh100_session"
SESSION_TTL_SECONDS = 12 * 60 * 60


def configured_api_key() -> str | None:
    """The operator-configured shared key, or None if access control is off (the default)."""
    return os.environ.get(API_KEY_ENV_VAR) or None




def mint_session() -> str:
    """Signed 12-hour browser cookie; raw API key never enters browser URLs or storage."""
    secret = configured_api_key()
    if secret is None:
        raise RuntimeError("No shared API key configured")
    payload = f"{int(time.time())}.{secrets.token_urlsafe(18)}"
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{payload}.{signature}".encode()).decode()


def valid_session(token: str | None) -> bool:
    secret = configured_api_key()
    if not secret or not token or len(token) > 1024:
        return False
    try:
        raw = base64.urlsafe_b64decode(token.encode()).decode()
        issued, nonce, signature = raw.split(".")
        age = time.time() - int(issued)
        if not 0 <= age <= SESSION_TTL_SECONDS or not nonce or len(signature) != 64:
            return False
        expected = hmac.new(secret.encode(), f"{issued}.{nonce}".encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature, expected)
    except (ValueError, UnicodeDecodeError, TypeError, binascii.Error):
        return False


def cookie_session(headers) -> str | None:
    try:
        jar = SimpleCookie()
        jar.load(headers.get("cookie", ""))
        item = jar.get(SESSION_COOKIE_NAME)
        return item.value if item is not None else None
    except Exception:
        return None

def request_key(headers, query_params) -> str | None:
    """Pull the caller-supplied key from either an `X-API-Key` header (ordinary HTTP requests) or an
    `api_key` query parameter (the WebSocket endpoint -- browsers cannot set custom headers on a
    WebSocket handshake, so a query parameter is the standard fallback for that one case)."""
    return headers.get("x-api-key") or query_params.get("api_key")


def is_authorized(headers, query_params) -> bool:
    """True if access control is off (no MH100_API_KEY configured), or the caller supplied the correct
    key. Shared by the HTTP middleware below and the WebSocket endpoint's own check (api.py) so the two
    can't drift apart, and kept separate from the FastAPI-specific middleware so it's testable with a
    plain pair of header/query-param mappings."""
    required = configured_api_key()
    if required is None:
        return True
    key = request_key(headers, query_params)
    return (isinstance(key, str) and hmac.compare_digest(key, required)) or valid_session(cookie_session(headers))


async def api_key_middleware(request: Request, call_next):
    """FastAPI/Starlette HTTP middleware enforcing `configured_api_key()` when one is set. A no-op
    (today's exact behaviour) when `MH100_API_KEY` is unset, so every existing local-bench deployment is
    unaffected unless the operator opts in."""
    # The HTML app shell and fingerprinted /assets/* JS/CSS MUST be public:
    # otherwise an unauthenticated browser cannot even render the login page.
    # Confidential data is behind /api/*; WebSockets use their own handshake
    # authorization in api.ws_telemetry. A missing asset remains a 404, not
    # a fake successful HTML response or a 401.
    if not request.url.path.startswith("/api/") or request.url.path.startswith("/api/auth/"):
        return await call_next(request)
    if not is_authorized(request.headers, request.query_params):
        return JSONResponse({"error": "missing or invalid API key"}, status_code=401)
    return await call_next(request)
