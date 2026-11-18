"""Opt-in API access control (audit fix, 2026-11-17): backend/mh100_app/security.py. See its module
docstring for why this is a single shared key rather than per-user auth."""
from __future__ import annotations

import pytest

from mh100_app import security


def test_no_key_configured_means_open_by_default(monkeypatch):
    monkeypatch.delenv(security.API_KEY_ENV_VAR, raising=False)
    assert security.configured_api_key() is None
    assert security.is_authorized(headers={}, query_params={}) is True
    assert security.is_authorized(headers={"x-api-key": "whatever"}, query_params={}) is True


def test_key_configured_rejects_missing_or_wrong_key(monkeypatch):
    monkeypatch.setenv(security.API_KEY_ENV_VAR, "s3cret")
    assert security.configured_api_key() == "s3cret"
    assert security.is_authorized(headers={}, query_params={}) is False
    assert security.is_authorized(headers={"x-api-key": "wrong"}, query_params={}) is False


def test_key_configured_accepts_header_or_query_param(monkeypatch):
    monkeypatch.setenv(security.API_KEY_ENV_VAR, "s3cret")
    assert security.is_authorized(headers={"x-api-key": "s3cret"}, query_params={}) is True
    assert security.is_authorized(headers={}, query_params={"api_key": "s3cret"}) is True


@pytest.mark.asyncio
async def test_http_requests_are_rejected_without_the_key_once_configured(client, monkeypatch):
    monkeypatch.setenv(security.API_KEY_ENV_VAR, "s3cret")
    r = await client.get("/api/status")
    assert r.status_code == 401
    r = await client.get("/api/status", headers={"X-API-Key": "s3cret"})
    assert r.status_code == 200
    r = await client.get("/api/status", params={"api_key": "s3cret"})
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_http_requests_unaffected_when_no_key_is_configured(client, monkeypatch):
    monkeypatch.delenv(security.API_KEY_ENV_VAR, raising=False)
    r = await client.get("/api/status")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_docs_stay_reachable_without_the_key_even_when_one_is_configured(client, monkeypatch):
    monkeypatch.setenv(security.API_KEY_ENV_VAR, "s3cret")
    r = await client.get("/openapi.json")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_cookie_login_shell_is_public_while_data_api_is_private(client, monkeypatch):
    """Regression: blocking '/' or compiled /assets stops login from rendering."""
    monkeypatch.setenv(security.API_KEY_ENV_VAR, "s3cret")
    for route in ("/", "/assets/app.js", "/experiments", "/favicon.svg"):
        response = await client.get(route)
        assert response.status_code != 401, f"Protected React shell route: {route}"
    private = await client.get("/api/channels")
    assert private.status_code == 401
    assert (await client.get("/api/auth/status")).status_code == 200
