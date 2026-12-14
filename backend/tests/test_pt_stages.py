"""Cooling-and-hold runs (protocol E): the measured stage checks, what they block, and the record they leave."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import time
import zipfile

import pytest

from mh100.protocols import definitions as defs
from mh100_app import pt_stages as ps, run_control
from mh100_app import labspec_watch as lw, portal_api
from .test_onset import drop, save_all, watch  # noqa: F401  (watch is a fixture)
from .test_run_control import SIM, confirm_all, save_source

ST = defs.build("E", gas="CO2", pressure_bar=26.5, window_s=30, t_tol_k=0.2, p_tol_bar=0.5, hold_min=10, cooling_k_per_min=1).settings


def steady(t0, t1, temp, press, step=1.0):
    n = int((t1 - t0) / step) + 1
    return [(t0 + i * step, temp, press) for i in range(n)]


def test_template_targets_come_from_the_gas_curve_and_limits_are_checked():
    assert ST["hold_c"] == pytest.approx(ST["t_eq_c"] - 3) and ST["start_c"] == pytest.approx(ST["t_eq_c"] + 5)
    assert ST["cooling_min"] == pytest.approx(8)
    t = defs.build("E", gas="CO2")
    assert [s.role for s in t.steps] == ["baseline", "stabilize", "cool", "hold", "finish"]
    with pytest.raises(ValueError, match="above T_eq"):
        defs.build("E", gas="CO2", start_c=2.0)                       # would start inside the region
    with pytest.raises(ValueError, match="cooling_k_per_min"):
        defs.build("E", gas="CO2", cooling_k_per_min=float("nan"))
    bench = defs.build("E", gas="CO2", bench=True)
    assert bench.settings["pressure_bar"] is None
    assert all("pressure_stable" not in [e.value for e in s.required_evidence] for s in bench.steps)


def test_stabilization_needs_the_whole_window_inside_both_tolerances():
    T, P = ST["start_c"], ST["pressure_bar"]
    ok = ps.assess("stabilize", ST, steady(0, 40, T + 0.1, P), 0, 40)
    assert ok["met"] and ok["reasons"] == []
    assert not ps.assess("stabilize", ST, steady(0, 20, T, P), 0, 20)["met"]                       # window not complete
    one_bad = [*steady(0, 24, T, P), (25, T + 0.3, P), *steady(26, 40, T, P)]
    c = ps.assess("stabilize", ST, one_bad, 0, 40)
    assert not c["met"] and "1 of" in c["reasons"][0] and "Temperature" in c["reasons"][0]
    c = ps.assess("stabilize", ST, steady(0, 40, T, P + 0.8), 0, 40)
    assert not c["met"] and "Reactor pressure" in c["reasons"][0]
    gap = [*steady(0, 15, T, P), *steady(30, 40, T, P)]
    assert "gap" in ps.assess("stabilize", ST, gap, 0, 40)["reasons"][0]


@pytest.mark.parametrize("role", ["stabilize", "cool", "hold"])
def test_missing_or_stale_pressure_is_never_accepted(role):
    T, P = ST["start_c"] if role == "stabilize" else ST["hold_c"], ST["pressure_bar"]
    long = 700
    missing = ps.assess(role, ST, steady(0, long, T, None), 0, long)
    assert not missing["met"] and missing["pressure"]["state"] == "missing" and "Pump pressure is not reactor pressure" in missing["reasons"][0]
    assert not missing["early_end_allowed"]
    stale = [(t, T, P if t < long - 20 else None) for t, _, _ in steady(0, long, T, P)]
    c = ps.assess(role, ST, stale, 0, long)
    assert not c["met"] and c["pressure"]["state"] == "stale"
    assert ps.assess(role, ST, steady(0, long, T, P), 0, long)["met"]
    bench = {**ST, "bench": True, "pressure_bar": None}
    assert ps.assess(role, bench, steady(0, long, T, None), 0, long)["met"]


def test_cooling_is_compared_with_the_moving_plan_and_ends_only_at_the_hold_temperature():
    half = ps.assess("cool", ST, steady(0, 240, ST["start_c"] - 4, ST["pressure_bar"]), 0, 240)
    assert half["temperature"]["from_plan"] == pytest.approx(0) and not half["met"]


def test_a_repeated_or_unqualified_reading_is_not_counted():
    assert ps._reading({"value": 5.0, "quality": "ok", "repeat": True}) == (None, None)
    assert ps._reading({"value": 5.0, "quality": "stale"}) == (None, None)
    assert ps._reading({"value": 5.0, "quality": "ok", "source_unix_s": 9.0}) == (9.0, 5.0)


def test_each_gas_has_its_own_curve():
    co2, ch4 = ps.curve("CO2"), ps.curve("CH4")
    at = lambda c, p: float(ps.np.interp(p, c["p_bar"], c["t_c"]))
    assert at(co2, 40) - at(ch4, 40) > 4                              # the two must never be exchanged
    assert ps.curve("argon") is None


async def make(client, key="e1", **params):
    body = {"template_id": "E", "name": "Cooling run", "gas": "CO2", "liquid": "water", "capillary": {"id": "cap-1"}, "idempotency_key": key,
            "params": {"pressure_bar": 26.5, "subcooling_k": 3, "window_s": 10, "hold_min": 0.5, "cooling_k_per_min": 10, **params}}
    r = await client.post("/api/lab-runs", json=body)
    assert r.status_code == 200, r.text
    rid = r.json()["run"]["run_id"]
    await confirm_all(client, rid)
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    return rid


def good_readings(rid, seconds=700):
    """As if the running stage had held its target for long enough, up to now."""
    live = ps._live[rid]
    now = time.time()
    live["start"] = now - seconds
    target = live["st"]["start_c"] if live["roles"][live["index"]] in ("baseline", "stabilize") else live["st"]["hold_c"]
    live["samples"].clear()
    live["samples"].extend(steady(now - 60, now, target, live["st"]["pressure_bar"]))


@pytest.mark.asyncio
async def test_a_simulated_cycle_runs_stage_by_stage_and_survives_export_and_reopen(client, bus, tmp_path, monkeypatch):
    await save_source(client, SIM)
    rid = await make(client)
    url = f"/api/lab-runs/{rid}"
    step = lambda a, **b: client.post(f"{url}/steps/{a}", json=b)
    await asyncio.sleep(0.5)
    assert abs(bus.latest()["normalized"]["upstream_pressure_bar"] - 26.5) < 0.2          # the simulated stage follows the plan
    assert abs(bus.latest()["normalized"]["rail_temperature_c"] - ST["start_c"]) < 0.2
    assert (await step("confirm")).status_code == 200 and (await step("next")).status_code == 200
    r = await step("confirm", evidence={"temperature_stable": True, "pressure_stable": True})
    assert r.status_code == 422 and r.json()["code"] == "criteria_not_met"                 # a ticked box is not a measurement
    r = await client.post(f"/api/protocols/runs/{rid}/confirm", json={"operator_confirmed": True})
    assert r.status_code == 409                                                            # nor is the older endpoint a way round
    bus.sensors.s.tau_rail_s = 0.01                                                        # the simulated rail reaches its target at once
    for _ in range(2):
        good_readings(rid)
        await asyncio.sleep(0.25)
        assert (await step("confirm")).status_code == 200 and (await step("next")).status_code == 200
    good_readings(rid, seconds=5)                                                          # in the hold, too early to finish
    r = await step("confirm")
    assert r.status_code == 422 and "end the hold early" in r.json()["error"]
    r = await step("confirm", deviations="front crossed the view")
    assert r.status_code == 200, r.text
    run = r.json()["run"]
    ev = run["protocol"]["steps"][3]["evidence"]
    assert ev["pressure_stable"]["value"] == pytest.approx(26.5, abs=0.1)
    kinds = [e["kind"] for e in run["events"]]
    assert kinds.count("stage_criteria_met") >= 2
    assert (await step("next")).status_code == 200 and (await step("confirm")).status_code == 200
    await asyncio.sleep(0.3)
    assert (await client.post(f"{url}/finish", json={})).json()["run"]["stage_check"] is None
    assert bus.sensors.s._path is None and rid not in ps._live

    rec = (await client.get(f"/api/portal/runs/{rid}/pt-stages")).json()
    assert [s["status"] for s in rec["stages"]] == ["confirmed"] * 5
    starts = [s["start_s"] for s in rec["stages"]]
    assert starts == sorted(starts) and rec["time_zero_s"] == starts[2] and rec["simulated"]
    assert rec["stages"][3]["note"] == "front crossed the view" and rec["stages"][1]["p_bar"] == pytest.approx(26.5, abs=0.2)
    assert rec["hydrate"]["state"] == "not reviewed"
    z = await client.get(f"/api/portal/runs/{rid}/package")
    assert z.status_code == 200, z.text
    pack = zipfile.ZipFile(io.BytesIO(z.content))
    name = next(n for n in pack.namelist() if n.endswith("run/pt_stages.json"))
    assert json.loads(pack.read(name))["stages"] == json.loads(json.dumps(rec["stages"]))
    rows = list(csv.DictReader(io.StringIO(pack.read(name.replace("pt_stages.json", "pt_trajectory.csv")).decode())))
    assert len(rows) == rec["trace"]["n_samples"] and {r["stage"] for r in rows} <= {"1", "2", "3", "4", "5"}
    assert float(rows[0]["subcooling_k"]) == pytest.approx(-5, abs=0.3)
    monkeypatch.setattr("mh100_app.package_reopen._home", lambda: tmp_path / "reopened")
    r = await client.post("/api/packages/reopen?filename=p.zip", content=z.content, headers={"Content-Type": "application/zip"})
    assert r.status_code == 201, r.text
    assert r.json()["package"]["pt_stages"]["stages"] == json.loads(json.dumps(rec["stages"]))


@pytest.mark.asyncio
async def test_lost_pressure_blocks_the_next_stage_but_not_the_bench_test(client, bus, monkeypatch):
    await save_source(client, SIM)
    rid = await make(client)
    live = ps._live[rid]
    live["basis"] = "gauge"                                           # every pressure is now unusable, as on the real rig today
    live["samples"].clear()
    await asyncio.sleep(0.25)
    step = lambda a, **b: client.post(f"/api/lab-runs/{rid}/steps/{a}", json=b)
    assert (await step("confirm")).status_code == 200
    r = await step("next")
    assert r.status_code == 422 and r.json()["code"] == "pressure_unavailable" and "bench test" in r.json()["error"]
    await step("goto", index=1)                                       # looking ahead is allowed, confirming from there is not
    assert (await step("confirm")).json()["code"] == "stage_not_current"
    assert (await step("skip", reason="x")).json()["code"] == "stage_not_current"
    await client.post(f"/api/lab-runs/{rid}/finish", json={})

    rid = await make(client, "bench", bench=True)
    ps._live[rid]["basis"] = "gauge"
    b = lambda a, **kw: client.post(f"/api/lab-runs/{rid}/steps/{a}", json=kw)
    assert (await b("confirm")).status_code == 200 and (await b("next")).status_code == 200
    good_readings(rid)
    assert (await b("confirm")).status_code == 200
    rec = (await client.get(f"/api/portal/runs/{rid}/pt-stages")).json()
    assert rec["region"]["state"] == "unavailable" and rec["equilibrium"] is None
    await client.post(f"/api/lab-runs/{rid}/finish", json={})


def csv_source(basis="absolute"):
    """A slow CO2 cooling: 11 C to 3 C at 26.5 bar, one sample a minute, crossing T_eq (6.22 C) between 11 and 12 min."""
    rows = ["timestamp,t,p"]
    for i in range(41):
        rows.append(f"2026-01-01 00:{i:02d}:00,{max(11 - 0.4 * i, 3.2):.3f},26.5")
    return {"mode": "CSV_IMPORT", "csv": dict(filename="co2.csv", content="\n".join(rows) + "\n", time_column="timestamp", time_kind="timestamp",
            timezone="UTC", temperature_column="t", temperature_unit="degC", pressure_column="p", pressure_unit="bar", pressure_basis=basis)}


@pytest.mark.asyncio
async def test_imported_data_is_marked_by_hand_and_the_region_entry_is_not_a_detection(client):
    await save_source(client, csv_source())
    rid = await make(client)
    mark = lambda i, t: client.post(f"/api/lab-runs/{rid}/stage-marks", json={"step_index": i, "t_s": t})
    assert (await mark(2, 300)).status_code == 200 and (await mark(3, 1200)).status_code == 200
    assert (await mark(1, 900)).status_code == 422                     # out of order
    assert (await mark(4, 99999)).status_code == 422                   # outside the data
    assert (await mark(2, 360)).status_code == 200                     # a later mark of the same stage replaces it
    rec = (await client.get(f"/api/portal/runs/{rid}/pt-stages")).json()
    assert rec["time_zero_s"] == 360 and rec["stages"][2]["end_s"] == 1200 and rec["stages"][0]["status"] == "not reached"
    assert rec["region"]["state"] == "entered" and rec["region"]["t_s"] == 720
    assert rec["hydrate"]["state"] == "not reviewed" and rec["hydrate"]["first_positive_s"] is None
    assert rec["trace"]["p_bar"][0] == pytest.approx(26.5)


@pytest.mark.asyncio
async def test_a_gauge_pressure_is_not_plotted_as_absolute(client):
    await save_source(client, csv_source("gauge"))
    rid = await make(client)
    rec = (await client.get(f"/api/portal/runs/{rid}/pt-stages")).json()
    assert set(rec["trace"]["p_bar"]) == {None} and "gauge" in rec["pressure"]["missing"]
    assert rec["region"]["state"] == "unavailable" and rec["trace"]["t_c"][0] == 11


@pytest.mark.asyncio
async def test_other_protocols_and_the_curve_endpoint(client):
    from .test_run_control import create
    await save_source(client, SIM)
    run = (await create(client)).json()["run"]
    assert run["stage_check"] is None
    rec = (await client.get(f"/api/portal/runs/{run['run_id']}/pt-stages")).json()
    assert rec["available"] is False
    assert (await client.get("/api/portal/equilibrium?gas=CO2")).json()["gas"] == "CO2"
    assert (await client.get("/api/portal/equilibrium?gas=argon")).status_code == 404
    assert (await client.get("/api/portal/runs/nope/pt-stages")).status_code == 404
    p = (await client.get("/api/protocols/templates/E?gas=CO2&pressure_bar=26.5&bench=true")).json()
    assert p["settings"]["bench"] is True
    assert run_control._simulate(None) is None


@pytest.mark.asyncio
async def test_spectra_are_linked_to_their_stage_and_the_reviewed_onset_survives_reopening(client, watch, tmp_path, monkeypatch):  # noqa: F811
    await save_source(client, SIM)
    rid = await make(client)
    await client.post("/api/labspec/config", json={"folder": str(watch), "units_cm1_confirmed": True})
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 600})
    drop(watch, "Site A", [0, 0, 0, 0, 0, 2500, 2700, 2900])
    await save_all()
    url = f"/api/portal/runs/{rid}/pt-stages"
    sp = (await client.get(f"/api/run-review/runs/{rid}")).json()["spectra"]
    start = sp[0]["t"] - 60                                           # the spectra lie inside the run: the run is made to have begun before them
    portal_api._st().update_run_context(rid, started_utc=ps._iso(start))
    await client.post(f"/api/lab-runs/{rid}/finish", json={})
    rec = (await client.get(url)).json()
    assert rec["hydrate"]["state"] == "not reviewed" and rec["hydrate"]["first_positive_s"] is None
    got = [e for s in rec["stages"] for e in s["evidence"]]
    assert {e["id"] for e in got} <= {x["id"] for x in sp} and rec["stages"][0]["evidence"][0]["kind"] == "spectrum"
    r = await client.post(f"/api/run-review/runs/{rid}/outcomes", json={
        "outcome": "hydrate onset", "verdict": "onset_confirmed", "reason": "3150 band rises and stays", "links": [{"kind": "spectrum", "id": sp[5]["id"]}],
        "onset_observation": sp[5]["id"], "last_negative_observation": sp[4]["id"], "detection": "raman", "confidence": "high", "method": "O-H band ratio"})
    assert r.status_code == 200, r.text
    h = (await client.get(url)).json()["hydrate"]
    assert h["state"] == "detected"
    assert h["first_positive_s"] == pytest.approx(sp[5]["t"] - start, abs=0.01) and h["last_negative_s"] == pytest.approx(sp[4]["t"] - start, abs=0.01)
    z = await client.get(f"/api/portal/runs/{rid}/package")
    monkeypatch.setattr("mh100_app.package_reopen._home", lambda: tmp_path / "reopened")
    p = (await client.post("/api/packages/reopen?filename=p.zip", content=z.content, headers={"Content-Type": "application/zip"})).json()["package"]
    assert p["pt_stages"]["hydrate"]["first_positive_s"] == h["first_positive_s"]
    kept = [e["id"] for s in p["pt_stages"]["stages"] for e in s["evidence"]]
    assert kept and set(kept) <= {e["evidence_id"] for e in p["evidence"]}             # every link still opens a file in the package
