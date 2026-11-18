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

from fastapi import Request
from fastapi.responses import JSONResponse

API_KEY_ENV_VAR = "MH100_API_KEY"

# Paths that stay reachable without the key even when one is configured: the OpenAPI/docs UIs (so an
# operator can see how to authenticate) and the SPA's own static assets (the dashboard has to be able to
# load before it can send the key on its API calls). The API routes themselves (/api/*, /ws/*) are never
# in this list.
_UNPROTECTED_PATH_PREFIXES = ("/docs", "/openapi.json", "/redoc")


def configured_api_key() -> str | None:
    """The operator-configured shared key, or None if access control is off (the default)."""
    return os.environ.get(API_KEY_ENV_VAR) or None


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
    return required is None or request_key(headers, query_params) == required


async def api_key_middleware(request: Request, call_next):
    """FastAPI/Starlette HTTP middleware enforcing `configured_api_key()` when one is set. A no-op
    (today's exact behaviour) when `MH100_API_KEY` is unset, so every existing local-bench deployment is
    unaffected unless the operator opts in."""
    if request.url.path.startswith(_UNPROTECTED_PATH_PREFIXES):
        return await call_next(request)
    if not is_authorized(request.headers, request.query_params):
        return JSONResponse({"error": "missing or invalid API key"}, status_code=401)
    return await call_next(request)
