"""Acceptance: one simulated run with a custom P-T plan and a stage revision is recorded, a frame is linked to an observed flow regime, analysis settings
are saved, the run is finished, the ACTIVE data source is switched, and the reopened record plus the export still carry the original plan, source
metadata, stage revision, evidence links and analysis settings. Checks that need real instrument data are NOT here (see docs: Pending)."""
from __future__ import annotations

import asyncio
import io
import json
import zipfile

import pytest

from .test_evidence_import import frame
from .test_run_control import CSV, SIM, confirm_all, create, save_source

PLAN = [{"id": "s1", "name": "Cool to 4 °C", "t0C": 20, "t1C": 4, "p0Bar": 60, "p1Bar": 60, "minutes": 30},
        {"id": "s2", "name": "Hold", "t0C": 4, "t1C": 4, "p0Bar": 60, "p1Bar": 62, "minutes": 60}]


@pytest.mark.asyncio
async def test_run_record_survives_source_switch_in_portal_and_export(client, bus):
    # --- create + record --------------------------------------------------------------------------------------
    await save_source(client, SIM)
    rev = (await client.get("/api/stage/revision")).json()
    r = await create(client, key="acc", capillary={"kind": "stage", "label": "stage-1"}, stage_revision=rev["id"])
    assert r.status_code == 200, r.text
    rid = r.json()["run"]["run_id"]
    await confirm_all(client, rid)
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    await asyncio.sleep(0.8)
    # custom P-T plan tracked against the recording
    t = await client.post(f"/api/portal/runs/{rid}/plan-tracking", json={"request_id": "pl", "plan": PLAN, "plan_name": "Custom 4C hold", "tol_t": 1.0, "tol_p": 2.0, "time_basis": "elapsed"})
    assert t.status_code == 200, t.text
    plan_rev = t.json()["tracking"]["plan_revision"]
    # evidence: a frame linked to an observed flow regime (calculator prediction kept apart)
    fid = (await frame(client, rid)).json()["evidence"]["id"]
    o = await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": "fr", "evidence_id": fid, "kind": "flow_regime", "regime": "taylor_slug",
                                                                       "model_prediction": {"regime": "bubbly", "basis": "calculator"}})
    assert o.status_code == 201, o.text
    obs_id = o.json()["observation"]["id"]
    # analysis settings: residence estimate, stage layout, figure spec
    est = await client.post(f"/api/portal/runs/{rid}/residence-estimates", json={"request_id": "re", "inner_diameter_um": 500, "length_mm": 1000, "assumptions": ["plug flow"],
                                                                                "flow_sources": [{"label": "w", "source": "pump_reported", "q_ul_min": 100}]})
    assert est.status_code == 201, est.text
    loc = await client.post(f"/api/portal/runs/{rid}/reactor-map/locations", json={"request_id": "lo", "kind": "viewing_window", "label": "win", "reference": "inlet", "x_mm": 12, "evidence_id": fid})
    assert loc.status_code == 201, loc.text
    figspec = {"title": "Rail T", "series": [{"run": rid, "field": "rail_temperature_c", "offset_s": 0}]}
    fig = await client.post(f"/api/portal/runs/{rid}/figures", json={"request_id": "fg", "spec": figspec})
    assert fig.status_code == 201, fig.text
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "acceptance"})).status_code == 200

    # --- switch the ACTIVE data source, then reopen --------------------------------------------------------------
    await save_source(client, CSV)
    rec = (await client.get(f"/api/portal/runs/{rid}")).json()["record"]
    assert rec["header"]["source_mode"] == "SIMULATION" and rec["stage_revision"]["id"] == rev["id"]
    trk = (await client.get(f"/api/portal/runs/{rid}/plan-tracking")).json()
    assert trk["tracking"]["plan_revision"] == plan_rev and trk["tracking"]["plan_name"] == "Custom 4C hold" and trk["tracking"]["plan"][0]["t1C"] == 4.0
    ev = (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"]
    flow = [x for e in ev for x in e["observations"] if x["kind"] == "flow_regime"]
    assert len(flow) == 1 and flow[0]["id"] == obs_id and flow[0]["data"]["regime"] == "taylor_slug"
    assert flow[0]["data"]["model_prediction"]["label"] == "model result" and "tab=evidence" in flow[0]["open_link"]
    assert (await client.get(f"/api/portal/runs/{rid}/residence-estimates")).json()["estimates"][0]["geometry"]["volume_ul"] > 0
    lm = (await client.get(f"/api/portal/runs/{rid}/reactor-map")).json()
    assert lm["stage_revision"]["id"] == rev["id"] and lm["locations"][0]["evidence_id"] == fid
    fg = (await client.get(f"/api/portal/runs/{rid}/figures/{fig.json()['figure']['id']}")).json()
    assert fg["matches_saved"] is True

    # --- export ----------------------------------------------------------------------------------------------------
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    names = z.namelist()
    def read(suffix): return z.read(next(n for n in names if n.endswith(suffix)))
    run_json = json.loads(read("run/run.json"))
    assert run_json["stage_revision"]["id"] == rev["id"] and run_json["header"]["source_mode"] == "SIMULATION"
    assert json.loads(read("run/plan_tracking.json"))[0]["plan_revision"] == plan_rev
    assert json.loads(read("run/evidence_observations.json"))[0]["data"]["regime"] == "taylor_slug"
    assert json.loads(read("run/residence_time_estimates.json"))[0]["assumptions"] == ["plug flow"]
    assert json.loads(read("run/reactor_map.json"))["locations"][0]["evidence_id"] == fid
    assert any(n.endswith("_data.csv") and "figures/" in n for n in names)
    assert (await client.get("/api/portal/runs")).status_code == 200
