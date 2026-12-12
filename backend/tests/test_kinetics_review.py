"""Formation Kinetics: induction-time comparisons built only from Run Review verdicts."""
from __future__ import annotations

import time

import pytest

from mh100_app import labspec_watch as lw
from mh100_app import onset as on
from mh100_app import raman_peaks as rp

from .co2_baseline import T0, cold, measured
from .test_onset import co2_run, drop, save_all, watch  # noqa: F401  (watch is a fixture)
from .test_run_control import SIM, save_source

SIMS = {"include_simulated": "true"}


async def _runs(client, watch, monkeypatch):
    monkeypatch.setattr(on, "_pressure", measured())
    monkeypatch.setattr(rp, "_temperature_series", cold)
    await save_source(client, SIM)
    await client.post("/api/capillaries", json={"id": "SBA15-01", "coating": "SBA-15"})
    await client.post("/api/capillaries", json={"id": "GL-01", "coating": "none"})
    await client.post("/api/labspec/config", json={"folder": str(watch), "units_cm1_confirmed": True})
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 600})
    ids = []
    for i, (cap, site) in enumerate([("SBA15-01", "A"), ("GL-01", "B"), ("GL-01", "C"), ("SBA15-01", "D")]):
        rid = await co2_run(client, f"k{i}", {"registry_id": cap})
        drop(watch, f"Site {site}", [0, 0, 0, 0, 0, 2500, 2700, 2900], minute0=10 * i)
        await save_all()
        assert (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "x"})).status_code == 200
        ids.append(rid)
    return ids


async def _verdict(client, rid, verdict, **kw):
    b = (await client.get(f"/api/run-review/runs/{rid}")).json()
    sp = b["spectra"]
    body = {"outcome": "hydrate onset", "verdict": verdict, "reason": f"{verdict} because", "links": [{"kind": "spectrum", "id": sp[5]["id"]}]}
    if verdict == "onset_confirmed":
        body.update(onset_observation=sp[5]["id"], last_negative_observation=sp[4]["id"], detection="raman", confidence="high",
                    method="O-H band ratio")
    if verdict == "no_onset":
        body.update(last_usable_observation=sp[7]["id"], confirm_no_onset=True)
    if verdict == "inconclusive":
        body["category"] = "ambiguous_spectra"
    if verdict == "invalid":
        body["affects"] = ["detectable_onset", "front_propagation_rate", "measured_subcooling"]
    r = await client.post(f"/api/run-review/runs/{rid}/outcomes", json={**body, **kw})
    assert r.status_code == 200, r.text
    return sp


@pytest.mark.asyncio
async def test_only_reviewed_verdicts_enter_and_every_other_run_says_why(client, watch, monkeypatch):
    a, b, c, d = await _runs(client, watch, monkeypatch)
    sp = await _verdict(client, a, "onset_confirmed")
    sb = await _verdict(client, b, "no_onset")
    await _verdict(client, c, "inconclusive")
    # d is left unreviewed, although the automatic method finds an onset in it
    real = (await client.get("/api/kinetics/reviewed-comparison", params={"group_by": "coating"})).json()
    assert real["groups"] == [] and all("SIMULATED_SOURCE" in e["codes"] for e in real["excluded"])   # simulations only on request
    out = (await client.get("/api/kinetics/reviewed-comparison", params={"group_by": "coating", **SIMS})).json()
    assert out["source"] == "Run Review verdicts only" and out["include_simulated"] and out["eligibility_rule"] == "eligibility-2"
    groups = {g["group"]: g for g in out["groups"]}
    assert set(groups) == {"SBA-15", "bare glass"}
    s, gl = groups["SBA-15"], groups["bare glass"]
    assert (s["n"], s["events"], s["censored"]) == (1, 1, 0) and (gl["n"], gl["events"], gl["censored"]) == (1, 0, 1)
    run = s["runs"][0]
    # the event's bracket is the reviewer's: from the previous spectrum to the confirmed one, measured from zone entry
    assert run["induction_bracket_s"] == [pytest.approx(sp[4]["t"] - (T0 + 60), abs=0.2), pytest.approx(sp[5]["t"] - (T0 + 60), abs=0.2)]
    assert run["bracket_width_s"] == pytest.approx(sp[5]["t"] - sp[4]["t"], abs=0.2) and run["verdict"] == "onset_confirmed"
    assert run["evidence_links"] and run["reviewed_utc"] and run["hold_subcooling_k"] == pytest.approx(6.22 - 4.0, abs=0.1)
    assert gl["runs"][0]["observed_without_onset_s"] == pytest.approx(sb[7]["t"] - (T0 + 60), abs=0.2)   # censored where the reviewer said
    assert s["pressure_range_bar"] == [26.5, 26.5] and s["thermal_history"]["hold_subcooling_k"]
    assert s["subcooling_bin_k"] == [2.0, 3.0] and s["pressure_bin_bar"] == [26.0, 28.0]
    why = {e["run_id"]: e["reason"] for e in out["excluded"]}
    assert why[c].startswith("Run Review: inconclusive (Ambiguous spectra): inconclusive because") and why[d].startswith("not reviewed in Run Review")
    assert len(out["log_rank"]) == 1 and out["log_rank"][0]["pressure_bin_bar"] == [26.0, 28.0]

    # group by capillary and cycle instead; an invalid factor is refused
    byc = (await client.get("/api/kinetics/reviewed-comparison", params={"group_by": "gas,capillary,cycle", **SIMS})).json()
    assert {g["group"] for g in byc["groups"]} == {"CO2 · SBA15-01 · cycle 1", "CO2 · GL-01 · cycle 1"}
    assert byc["groups"][0]["factors"]["gas"] == "CO2"
    assert (await client.get("/api/kinetics/reviewed-comparison", params={"group_by": "colour"})).status_code == 422
    # a later verdict replaces the earlier one: the run leaves the comparison when it is marked invalid
    await _verdict(client, a, "invalid", reason="the capillary leaked")
    out2 = (await client.get("/api/kinetics/reviewed-comparison", params=SIMS)).json()
    assert {g["group"] for g in out2["groups"]} == {"bare glass"}
    assert any(e["run_id"] == a and "the capillary leaked" in e["reason"] for e in out2["excluded"])


@pytest.mark.asyncio
async def test_pressure_bins_keep_unmatched_runs_apart(client, watch, monkeypatch):
    a, b, c, d = await _runs(client, watch, monkeypatch)
    for rid in (a, b):
        await _verdict(client, rid, "onset_confirmed")
    pressures = {}
    monkeypatch.setattr(on, "_pressure", measured(lambda ctx: pressures.get((ctx or {}).get("run_id"), 26.5)))
    pressures[b] = 31.0
    out = (await client.get("/api/kinetics/reviewed-comparison", params={"group_by": "gas", **SIMS})).json()
    assert sorted(tuple(g["pressure_bin_bar"]) for g in out["groups"]) == [(26.0, 28.0), (30.0, 32.0)]
    assert out["log_rank"] == []                     # never compared across pressures
