"""Per-user roles: Viewer reviews and exports, Operator also changes things; the server enforces it on the current and legacy
endpoints, and every new run event, note, flag and plan-tracking change names the person who made it."""
from __future__ import annotations

import io
import json
import zipfile

import pytest

from mh100_app import security
from mh100_app.users import add_user
from .test_portal_api import STEPS, finished_sim_run
from .test_run_control import SIM, create, ready_run, save_source

PW = "correct-horse-battery"


async def login(client, username, password=PW):
    client.cookies.clear()
    r = await client.post("/api/auth/login", json={"username": username, "password": password})
    return r


@pytest.fixture
def people(storage):
    add_user(storage, "alice", "operator", PW)
    add_user(storage, "vera", "viewer", PW)
    security._FAILS.clear()


def mon(rid, **o):
    return {"request_id": "m1", "chart": "thermal", "channel": "both", "time_basis": "elapsed", "x_from": 0.1, "x_to": 0.2, "text": "n", **o}


@pytest.mark.asyncio
async def test_viewer_reviews_and_exports_but_every_change_is_403_on_current_and_legacy_paths(client, bus, storage):
    rid, eid, rev, _ = await finished_sim_run(client, bus)          # recorded while access control was still off
    add_user(storage, "vera", "viewer", PW)
    add_user(storage, "alice", "operator", PW)
    assert (await login(client, "vera")).json()["role"] == "viewer"
    # review and export work
    for path in (f"/api/portal/runs/{rid}", f"/api/portal/runs/{rid}/telemetry", f"/api/portal/runs/{rid}/timeline",
                 f"/api/portal/runs/{rid}/monitor-samples", f"/api/portal/runs/{rid}/plan-tracking", f"/api/portal/runs/{rid}/package",
                 "/api/portal/runs", f"/api/lab-runs/{rid}", "/api/experiments"):
        assert (await client.get(path)).status_code == 200, path
    # every write is refused, on the portal (current) and on the run-control / protocol / experiment (legacy) paths
    denied = [
        ("POST", f"/api/portal/runs/{rid}/notes", {"text": "x", "request_id": "a"}),
        ("POST", f"/api/portal/runs/{rid}/flags", {"text": "x", "request_id": "b"}),
        ("POST", f"/api/portal/runs/{rid}/monitoring-annotations", mon(rid)),
        ("POST", f"/api/portal/runs/{rid}/plan-tracking", {"request_id": "p", "plan": STEPS, "tol_t": 0.5, "tol_p": 2, "time_basis": "elapsed"}),
        ("DELETE", f"/api/portal/runs/{rid}/plan-tracking", None),
        ("POST", f"/api/lab-runs/{rid}/finish", {"final_notes": "x"}),
        ("POST", f"/api/lab-runs/{rid}/start", None),
        ("POST", f"/api/lab-runs/{rid}/pause", None),
        ("POST", f"/api/lab-runs/{rid}/resume", None),
        ("POST", f"/api/lab-runs/{rid}/notes", {"note": "x"}),
        ("POST", "/api/lab-runs", {"name": "n"}),
        ("POST", "/api/experiments", {"title": "t"}),
        ("POST", f"/api/experiments/{eid}/event", {"label": "x"}),
        ("POST", f"/api/protocols/runs/{rid}/note", {"note": "x"}),
        ("POST", "/api/setup/config", {"mode": "SIMULATION"}),
        ("POST", "/api/mode", {"mode": "SIMULATION"}),
        ("DELETE", f"/api/experiments/{eid}", None),
    ]
    for method, path, body in denied:
        r = await client.request(method, path, json=body)
        assert r.status_code == 403 and r.json()["code"] == "read_only_role", (method, path, r.status_code)
    assert storage.list_annotations(eid) == [] and storage.plan_tracking_history(eid) == []   # nothing was written
    # the calculator-style POSTs stay open to viewers
    assert (await client.post("/api/setup/inspect", json={})).status_code != 403
    # the operator can do all of it
    assert (await login(client, "alice")).json()["role"] == "operator"
    assert (await client.post(f"/api/portal/runs/{rid}/notes", json={"text": "operator note", "request_id": "a"})).status_code == 200
    assert (await client.post(f"/api/portal/runs/{rid}/monitoring-annotations", json=mon(rid))).status_code == 200


@pytest.mark.asyncio
async def test_the_saved_record_names_who_acted(client, bus, storage):
    add_user(storage, "alice", "operator", PW)
    add_user(storage, "bob", "operator", PW)
    await login(client, "alice")
    rev = await save_source(client, SIM)
    rid = await ready_run(client, "who1")
    await client.post(f"/api/lab-runs/{rid}/start")
    import asyncio
    await asyncio.sleep(0.8)
    await login(client, "bob")
    ok = await client.post(f"/api/portal/runs/{rid}/monitoring-annotations", json=mon(rid, x_to=0.5))
    assert ok.status_code == 200, ok.text
    assert ok.json()["annotation"]["actor"] == "bob"
    assert (await client.post(f"/api/portal/runs/{rid}/plan-tracking",
                              json={"request_id": "p", "plan": STEPS, "tol_t": 0.5, "tol_p": 2, "time_basis": "elapsed"})).status_code == 200
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "done"})).status_code == 200
    tl = (await client.get(f"/api/portal/runs/{rid}/timeline")).json()["timeline"]
    by_kind = {i["kind"]: i.get("actor") for i in tl if i["source"] in ("run", "review")}
    assert by_kind["started"] == "alice" and by_kind["finished"] == "bob"
    assert by_kind["monitor_note"] == "bob" and by_kind["plan_tracking_started"] == "bob"
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    assert [n["actor"] for n in json.loads(z.read("run/notes.json"))] == ["bob"]
    assert json.loads(z.read("run/plan_tracking.json"))[0]["actor"] == "bob"


@pytest.mark.asyncio
async def test_shared_key_reads_only_once_users_exist_and_is_unchanged_before(client, bus, storage, monkeypatch):
    rid, eid, rev, _ = await finished_sim_run(client, bus)
    monkeypatch.setenv("MH100_API_KEY", "svc-key")
    h = {"X-API-Key": "svc-key"}
    assert (await client.post(f"/api/portal/runs/{rid}/notes", json={"text": "scripted", "request_id": "s1"}, headers=h)).status_code == 200
    add_user(storage, "alice", "operator", PW)
    assert (await client.get(f"/api/portal/runs/{rid}", headers=h)).status_code == 200
    r = await client.post(f"/api/portal/runs/{rid}/notes", json={"text": "scripted", "request_id": "s2"}, headers=h)
    assert r.status_code == 403 and r.json()["code"] == "read_only_role"
    assert (await client.get(f"/api/portal/runs/{rid}")).status_code == 401              # no credentials at all
    assert (await client.get("/api/auth/status")).json()["individual_users"] is True


@pytest.mark.asyncio
async def test_role_and_status_changes_apply_immediately_and_bad_logins_are_refused(client, bus, storage):
    rid, eid, rev, _ = await finished_sim_run(client, bus)
    add_user(storage, "alice", "operator", PW)
    assert (await login(client, "alice", "wrong-password")).status_code == 401
    assert (await login(client, "nobody")).status_code == 401
    assert (await login(client, "alice")).status_code == 200
    note = {"text": "x", "request_id": "r1"}
    assert (await client.post(f"/api/portal/runs/{rid}/notes", json=note)).status_code == 200
    add_user(storage, "alice", "viewer", PW)                                              # demoted: the same cookie, new role
    assert (await client.post(f"/api/portal/runs/{rid}/notes", json={**note, "request_id": "r2"})).status_code == 403
    assert (await client.get("/api/auth/status")).json()["role"] == "viewer"
    storage.disable_user("alice")                                                         # disabled: the session stops working
    assert (await client.get(f"/api/portal/runs/{rid}")).status_code == 401
    assert (await login(client, "alice")).status_code == 401
    assert (await client.get("/api/auth/status")).json()["required"] is True               # with every account disabled the app stays locked
    row = storage.get_user("alice")
    assert PW not in row["password_hash"] and row["password_hash"].startswith("scrypt$")


@pytest.mark.asyncio
async def test_repeated_failed_sign_ins_are_throttled(client, bus, storage):
    add_user(storage, "alice", "operator", PW)
    security._FAILS.clear()
    for _ in range(5):
        assert (await login(client, "alice", "nope-nope-nope")).status_code == 401
    assert (await login(client, "alice", PW)).status_code == 429


def test_account_rules(storage):
    with pytest.raises(ValueError):
        add_user(storage, "a", "operator", PW)                  # name too short
    with pytest.raises(ValueError):
        add_user(storage, "alice", "admin", PW)                 # unknown role
    with pytest.raises(ValueError):
        add_user(storage, "alice", "viewer", "short")           # password too short
    add_user(storage, "alice", "viewer", PW)
    assert [u["username"] for u in storage.list_users()] == ["alice"]
