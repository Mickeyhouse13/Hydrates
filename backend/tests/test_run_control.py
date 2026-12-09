"""Run Control: lifecycle rules, source binding, idempotency, scope (simulation / imported-data review only)."""
from __future__ import annotations

import asyncio
import pathlib

import pytest

from mh100_app import protocol_api, run_control
from mh100_app.models import Mode

FIX = pathlib.Path(__file__).parent / "fixtures"
TS_CSV = (FIX / "demo_rail_csv_ts.csv").read_text(encoding="utf-8")
SIM = {"mode": "SIMULATION"}
CSV = {"mode": "CSV_IMPORT", "csv": dict(
    filename="demo_rail_csv_ts.csv", content=TS_CSV, time_column="timestamp", time_kind="timestamp", timezone="UTC",
    temperature_column="rail_temp_F", temperature_unit="degF", pressure_column="p_up_psi", pressure_unit="psi",
    pressure_basis="absolute")}
ITEMS = ["calibration_reviewed", "configuration_reviewed", "scope_acknowledged"]


async def save_source(client, body):
    r = await client.post("/api/setup/config", json=body)
    assert r.status_code == 200, r.text
    return r.json()["revision"]


async def create(client, key="k1", **over):
    body = {"template_id": "B", "name": "Run A", "gas": "CH4", "liquid": "water", "capillary": {"id": "cap-1"},
            "params": {"pressure_bar": 50, "subcooling_k": 3}, "idempotency_key": key}
    body.update(over)
    return await client.post("/api/lab-runs", json=body)


async def confirm_all(client, rid):
    for it in ITEMS:
        r = await client.post(f"/api/lab-runs/{rid}/checklist", json={"item": it, "confirmed": True})
        assert r.status_code == 200, r.text


async def ready_run(client, key="k1"):
    r = await create(client, key)
    assert r.status_code == 200, r.text
    rid = r.json()["run"]["run_id"]
    await confirm_all(client, rid)
    return rid


@pytest.mark.asyncio
async def test_create_needs_a_saved_source(client):
    r = await create(client)
    assert r.status_code == 409 and r.json()["code"] == "source_missing"
    assert (await client.get("/api/experiments")).json()["experiments"] == []


@pytest.mark.asyncio
async def test_create_binds_revision_and_links_one_experiment(client):
    rev = await save_source(client, CSV)
    r = await create(client)
    run = r.json()["run"]
    assert run["status"] == "not_started" and run["source"]["bound_revision"] == rev and run["source"]["mode"] == "CSV_IMPORT"
    assert run["source"]["label"].startswith("Imported data") and run["source"]["filename"] == "demo_rail_csv_ts.csv"
    exps = (await client.get("/api/experiments")).json()["experiments"]
    assert len(exps) == 1 and exps[0]["id"] == run["experiment_id"] and exps[0]["conditions"]["run_id"] == run["run_id"]
    # the existing protocol endpoints see the same run under the same id
    p = (await client.get(f"/api/protocols/runs/{run['run_id']}")).json()["run"]
    assert p["run_id"] == run["run_id"] and p["experiment_id"] == run["experiment_id"]
    assert run["events"][0]["kind"] == "created"
    assert run["template"]["id"] == "B" and len(run["protocol"]["steps"]) > 0


@pytest.mark.asyncio
async def test_te_alarm_changes_while_recording_become_run_events(client):
    await save_source(client, SIM)
    rid = await ready_run(client, "alarm")
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    eid = run_control._st().get_run_context(rid)["experiment_id"]
    frame = lambda n, q="ok": {"values": {"te_alarm_count": {"value": n, "quality": q}}, "sampled_wall_unix_s": 1000.0}
    for f in (frame(0), frame(0), frame(1), frame(1), frame(5, "stale"), frame(2), frame(0)):
        run_control.watch_alarms(eid, f)
    run = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]
    al = [(e["kind"], e["detail"]["count"]) for e in run["events"] if e["kind"].startswith("alarm")]
    assert al == [("alarm", 1), ("alarm", 2), ("alarm_cleared", 0)]
    run_control.watch_alarms("not-a-run", frame(3))                 # an unknown experiment is ignored


@pytest.mark.asyncio
async def test_a_co2_run_gets_co2_targets_and_an_unknown_gas_is_refused(client):
    await save_source(client, SIM)
    r = await create(client, "co2", gas="CO2", params={"pressure_bar": 26.5, "subcooling_k": 3})
    assert r.status_code == 200, r.text
    run = r.json()["run"]
    ctx = run_control._st().get_run_context(run["run_id"])
    assert ctx["template_snapshot"]["gas"] == "CO2" and ctx["template_snapshot"]["template"]["gas"] == "CO2"
    tgt = [s["target"]["t_c"] for s in ctx["template_snapshot"]["steps"] if s["target"] and s["target"]["t_c"] is not None]
    assert len(tgt) == 1 and 2.5 < tgt[0] < 4.0  # ~6.2 - 3 degC
    bad = await create(client, "argon", gas="argon")
    assert bad.status_code == 422 and bad.json()["code"] == "gas_unknown"
    high = await create(client, "co2-high", gas="CO2", params={"pressure_bar": 50})
    assert high.status_code == 422 and "15-44.5 bar" in high.json()["error"]
    none = await create(client, "nogas", gas="")
    assert none.status_code == 200
    assert run_control._st().get_run_context(none.json()["run"]["run_id"])["meta"]["gas_assumed"] is True


@pytest.mark.asyncio
async def test_duplicate_create_returns_the_same_run(client):
    await save_source(client, SIM)
    a = (await create(client, "same")).json()
    b = (await create(client, "same")).json()
    assert b["duplicate"] and b["run"]["run_id"] == a["run"]["run_id"]
    assert len((await client.get("/api/experiments")).json()["experiments"]) == 1
    assert len((await client.get("/api/lab-runs")).json()["runs"]) == 1


@pytest.mark.asyncio
async def test_start_rejected_until_the_checklist_is_complete(client):
    await save_source(client, SIM)
    rid = (await create(client)).json()["run"]["run_id"]
    r = await client.post(f"/api/lab-runs/{rid}/start")
    assert r.status_code == 409 and r.json()["code"] == "checklist_incomplete" and set(ITEMS) <= set(r.json()["missing"])
    run = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]
    assert run["status"] == "not_started" and run["actions"]["start"] is False
    assert [e["kind"] for e in run["events"]] == ["created"]


@pytest.mark.asyncio
async def test_lifecycle_simulation_records_only_the_bound_revision(client, bus):
    rev = await save_source(client, SIM)
    rid = await ready_run(client)
    r = await client.post(f"/api/lab-runs/{rid}/start")
    assert r.status_code == 200 and r.json()["run"]["status"] == "running"
    assert bus.recording and bus.recording_revision == rev
    eid = r.json()["run"]["experiment_id"]
    # pause pauses the workflow only: recording and the source keep going
    p = await client.post(f"/api/lab-runs/{rid}/pause")
    assert p.json()["run"]["status"] == "paused" and bus.recording
    assert (await client.post(f"/api/lab-runs/{rid}/resume")).json()["run"]["status"] == "running"
    c = await client.post(f"/api/lab-runs/{rid}/steps/confirm", json={"evidence": {"temperature_stable": True}, "notes": "stable"})
    assert c.status_code in (200, 422)
    n = await client.post(f"/api/lab-runs/{rid}/notes", json={"note": "bubble at inlet", "request_id": "n1"})
    assert n.json()["run"]["events"][-1]["kind"] == "note"
    f = await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "done"})
    run = f.json()["run"]
    assert run["status"] == "ended" and not bus.recording and bus.recording_revision is None and run["read_only"]
    assert (await client.get(f"/api/experiments/{eid}")).json()["experiment"]["status"] == "stopped"
    kinds = [e["kind"] for e in run["events"]]
    assert kinds[:2] == ["created", "checklist"] and {"started", "paused", "resumed", "note", "finished"} <= set(kinds)
    assert all(e["ts_utc"] for e in run["events"])


@pytest.mark.asyncio
async def test_repeated_and_concurrent_requests_do_not_duplicate_anything(client, bus):
    await save_source(client, SIM)
    rid = await ready_run(client)
    rs = await asyncio.gather(*[client.post(f"/api/lab-runs/{rid}/start") for _ in range(5)])
    assert [r.status_code for r in rs] == [200] * 5 and sum(1 for r in rs if r.json()["duplicate"]) == 4
    run = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]
    assert [e["kind"] for e in run["events"]].count("started") == 1
    assert len((await client.get("/api/experiments")).json()["experiments"]) == 1
    await asyncio.gather(*[client.post(f"/api/lab-runs/{rid}/pause") for _ in range(3)])
    run = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]
    assert [e["kind"] for e in run["events"]].count("paused") == 1
    await asyncio.gather(*[client.post(f"/api/lab-runs/{rid}/notes", json={"note": "x", "request_id": "same"}) for _ in range(3)])
    await asyncio.gather(*[client.post(f"/api/lab-runs/{rid}/finish") for _ in range(3)])
    run = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]
    kinds = [e["kind"] for e in run["events"]]
    assert kinds.count("note") == 1 and kinds.count("finished") == 1


@pytest.mark.asyncio
async def test_invalid_transitions_are_rejected(client):
    await save_source(client, SIM)
    rid = await ready_run(client)
    assert (await client.post(f"/api/lab-runs/{rid}/pause")).status_code == 409        # not started
    assert (await client.post(f"/api/lab-runs/{rid}/finish")).status_code == 409
    assert (await client.post(f"/api/lab-runs/{rid}/steps/next")).status_code == 409
    await client.post(f"/api/lab-runs/{rid}/start")
    again = await client.post(f"/api/lab-runs/{rid}/resume")                            # already running: a retry, no new event
    assert again.status_code == 200 and again.json()["duplicate"]
    assert "resumed" not in [e["kind"] for e in again.json()["run"]["events"]]
    await client.post(f"/api/lab-runs/{rid}/finish")
    assert (await client.post(f"/api/lab-runs/{rid}/start")).json()["code"] == "invalid_transition"
    assert (await client.post(f"/api/lab-runs/{rid}/checklist", json={"item": "scope_acknowledged", "confirmed": False})).status_code == 409


@pytest.mark.asyncio
async def test_source_switch_blocks_start_and_never_attributes_other_samples(client, bus):
    rev1 = await save_source(client, SIM)
    rid = await ready_run(client)
    rev2 = await save_source(client, CSV)                      # active source changes before Start
    assert rev2 != rev1
    run = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]
    assert run["source"]["mismatch"] and run["source"]["active_revision"] == rev2 and run["actions"]["start"] is False
    r = await client.post(f"/api/lab-runs/{rid}/start")
    assert r.status_code == 409 and r.json()["code"] == "source_mismatch" and not bus.recording
    # back to the bound revision (re-save the same content = new revision), so use a fresh run for the in-run switch
    await client.post(f"/api/lab-runs/{rid}/finish")           # not started: rejected, harmless
    rid2 = await ready_run_on_sim(client)
    assert bus.recording and bus.recording_revision is not None
    bound = bus.recording_revision
    await save_source(client, CSV)                             # switch DURING the run
    state = (await client.get(f"/api/lab-runs/{rid2}")).json()["run"]
    assert state["source"]["mismatch"]
    await asyncio.sleep(0.5)
    assert bus.foreign_samples_skipped >= 1 or state["source"]["active_revision"] != bound
    s = (await client.get(f"/api/lab-runs/{rid2}/samples")).json()
    assert s["mismatch"] and all(x["config_revision"] == bound for x in s["samples"])
    assert (await client.post(f"/api/lab-runs/{rid2}/pause")).status_code == 200
    assert (await client.post(f"/api/lab-runs/{rid2}/resume")).json()["code"] == "source_mismatch"


async def ready_run_on_sim(client):
    await save_source(client, {"mode": "SIMULATION", "idempotency_key": "sim-again"})
    rid = await ready_run(client, key="k2")
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    return rid


@pytest.mark.asyncio
async def test_imported_data_run_is_a_review_session_and_does_not_record(client, bus):
    rev = await save_source(client, CSV)
    rid = await ready_run(client)
    r = await client.post(f"/api/lab-runs/{rid}/start")
    run = r.json()["run"]
    assert run["status"] == "running" and not bus.recording and not run["recording"]["active"]
    assert run["events"][-1]["detail"]["review_session"] is True
    s = (await client.get(f"/api/lab-runs/{rid}/samples")).json()
    assert s["bound_revision"] == rev and s["complete"] and len(s["samples"]) == 4
    assert s["samples"][0]["source_timestamp_utc"].startswith("2026-03-02T10:00:00")      # original timestamps preserved
    assert s["samples"][0]["rail_temperature_c"] == pytest.approx(15.0)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", [Mode.LIVE, Mode.REPLAY])
async def test_run_actions_are_refused_outside_simulation_mode(client, bus, mode):
    await save_source(client, SIM)
    rid = await ready_run(client)
    bus.mode = mode
    for path, body in [("", {"template_id": "B", "name": "x"}), (f"/{rid}/start", None), (f"/{rid}/pause", None),
                       (f"/{rid}/resume", None), (f"/{rid}/finish", None), (f"/{rid}/notes", {"note": "n"})]:
        r = await client.post("/api/lab-runs" + path, json=body) if body is not None else await client.post("/api/lab-runs" + path)
        assert r.status_code == 403 and r.json()["code"] == "hardware_mode_not_supported", (path, r.text)
    assert not bus.recording
    state = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]
    assert state["status"] == "not_started" and state["actions"]["start"] is False


def test_run_actions_have_no_hardware_path():
    """Static guard: the module imports nothing that talks to instruments and never references mode switching."""
    import ast
    tree = ast.parse(pathlib.Path(run_control.__file__).read_text())
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | \
               {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any("adapters" in m or "labview" in m or "serial" in m for m in imported), imported
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not names & {"set_mode", "write_command", "send_command", "write_setpoint"}, names


@pytest.mark.asyncio
async def test_exports_carry_run_id_and_source_revision(client):
    rev = await save_source(client, CSV)
    rid = await ready_run(client)
    await client.post(f"/api/lab-runs/{rid}/start")
    j = (await client.get(f"/api/protocols/runs/{rid}/export/json")).json()
    assert j["lab_run"]["run_id"] == rid and j["lab_run"]["source_revision"] == rev
    csv_text = (await client.get(f"/api/protocols/runs/{rid}/export/csv")).text
    head, first = csv_text.splitlines()[:2]
    assert head.endswith("source_revision,source_mode,pressure_basis") and f",{rev},CSV_IMPORT,absolute" in first
    assert f"revision {rev}" in (await client.get(f"/api/protocols/runs/{rid}/export/summary")).text
    # a run made through the old endpoint exports exactly as before (no lab_run block)
    old = (await client.post("/api/protocols/runs", json={"template_id": "B"})).json()["run"]["run_id"]
    assert "lab_run" not in (await client.get(f"/api/protocols/runs/{old}/export/json")).json()


@pytest.mark.asyncio
async def test_restart_marks_open_runs_interrupted_once_and_keeps_history(client, bus, storage):
    await save_source(client, SIM)
    ended = await ready_run(client, key="done")
    await client.post(f"/api/lab-runs/{ended}/start")
    await client.post(f"/api/lab-runs/{ended}/finish")
    rid = await ready_run(client, key="open")
    await client.post(f"/api/lab-runs/{rid}/start")
    run_control.configure(bus, storage)                        # what a restart does
    run_control.configure(bus, storage)                        # twice: still one event
    protocol_api.configure(storage)
    state = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]
    assert state["status"] == "interrupted" and state["read_only"]
    assert [e["kind"] for e in state["events"]].count("interrupted") == 1
    assert (await client.post(f"/api/lab-runs/{rid}/resume")).status_code == 409
    assert (await client.get(f"/api/lab-runs/{ended}")).json()["run"]["status"] == "ended"
    assert (await client.get("/api/lab-runs/active")).json()["run"] is None
    # the stored protocol snapshot is still readable (existing read-only recovery behaviour)
    assert (await client.get(f"/api/protocols/runs/{rid}")).json()["run"]["run_id"] == rid


@pytest.mark.asyncio
async def test_review_session_keeps_a_summary_of_what_was_reviewed(client, bus):
    rev = await save_source(client, CSV)
    rid = await ready_run(client)
    # not started: nothing was reviewed yet
    assert (await client.get(f"/api/lab-runs/{rid}")).json()["run"]["review_summary"] is None
    await client.post(f"/api/lab-runs/{rid}/start")
    st = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]
    rs = st["review_summary"]
    assert rs["source_revision"] == rev and rs["n_samples"] == 4 and rs["records_new_samples"] is False
    assert rs["first_source_timestamp_utc"].startswith("2026-03-02T10:00:00") and rs["last_source_timestamp_utc"] == "2026-03-02T10:01:30Z"
    assert rs["rail_temperature_c"]["min"] == pytest.approx(2.0) and rs["rail_temperature_c"]["max"] >= 15.0
    fin = (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "ok"})).json()["run"]
    ev = [e for e in fin["events"] if e["kind"] == "finished"][0]
    assert ev["detail"]["review_summary"]["n_samples"] == 4
    # the same summary rides in the protocol export, next to run id and source revision
    exp = (await client.get(f"/api/protocols/runs/{rid}/export/json")).json()
    assert exp["lab_run"]["review_summary"]["n_samples"] == 4 and exp["lab_run"]["source_revision"] == rev


@pytest.mark.asyncio
async def test_simulation_runs_carry_no_review_summary(client):
    await save_source(client, SIM)
    rid = await ready_run(client)
    await client.post(f"/api/lab-runs/{rid}/start")
    assert (await client.get(f"/api/lab-runs/{rid}")).json()["run"]["review_summary"] is None
