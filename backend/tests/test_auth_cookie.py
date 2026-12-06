"""Test browser-cookie login without raw API key in query strings."""
from __future__ import annotations
import pytest
from mh100_app import security

def test_tampered_expired_and_rotated_sessions_are_rejected(monkeypatch):
    monkeypatch.setenv("MH100_API_KEY", "test-secret")
    session = security.mint_session()
    assert security.valid_session(session)
    assert not security.valid_session(session[:-3] + "abc")
    monkeypatch.setenv("MH100_API_KEY", "other-secret")
    assert not security.valid_session(session)
    monkeypatch.setenv("MH100_API_KEY", "test-secret")
    monkeypatch.setattr(security.time, "time", lambda: 99999999999)
    assert not security.valid_session(session)

@pytest.mark.asyncio
async def test_cookie_login_status_and_logout_without_key_in_urls(client, monkeypatch):
    monkeypatch.setenv("MH100_API_KEY", "test-secret")
    unauth = await client.get("/api/auth/status")
    assert unauth.status_code == 200
    assert unauth.json() == {"required": True, "authenticated": False, "user": None, "role": None, "individual_users": False}
    assert (await client.post("/api/auth/login", json={"api_key":"wrong"})).status_code == 401
    response = await client.post("/api/auth/login", json={"api_key":"test-secret"})
    assert response.status_code == 200
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=strict" in response.headers["set-cookie"].lower()
    assert (await client.get("/api/auth/status")).json()["authenticated"] is True
    assert (await client.get("/api/status")).status_code == 200
    assert (await client.post("/api/auth/logout")).status_code == 200
    assert (await client.get("/api/status")).status_code == 401
