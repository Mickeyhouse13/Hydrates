"""Hydrodynamics annotations: observed flow-regime labels on saved frames and saved residence-time estimates."""
from __future__ import annotations

import io
import json
import zipfile

import pytest

from .test_evidence_import import frame
from .test_portal_api import finished_sim_run


async def _obs(client, rid, item, **kw):
    return await client.post(f"/api/portal/runs/{rid}/observations", json={"evidence_id": item, "kind": "flow_regime", **kw})


@pytest.mark.asyncio
async def test_flow_regime_is_observed_label_with_model_prediction_kept_separate(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    item = (await frame(client, rid)).json()["evidence"]["id"]
    r = await _obs(client, rid, item, request_id="fr1", regime="taylor_slug", t_from_s=10, t_to_s=40, note="stable slugs",
                   model_prediction={"regime": "bubbly", "basis": "calculator, we=0.3"})
    assert r.status_code == 201, r.text
    d = r.json()["observation"]["data"]
    assert d["regime"] == "taylor_slug" and d["label"] == "observed" and d["scope"] == "interval"
    assert d["interval"] == {"t_from_s": 10.0, "t_to_s": 40.0, "time_basis": "elapsed"}
    assert d["model_prediction"]["label"] == "model result" and d["model_prediction"]["regime"] == "bubbly"
    assert (await _obs(client, rid, item, request_id="fr1", regime="taylor_slug", t_from_s=10, t_to_s=40)).status_code == 200  # idempotent
    frame_only = (await _obs(client, rid, item, request_id="fr2", regime="annular")).json()["observation"]["data"]
    assert frame_only["scope"] == "frame" and frame_only["model_prediction"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("kw", [{"regime": "turbulent_soup"}, {"regime": ""}, {"regime": "bubbly", "t_from_s": 5, "t_to_s": 5},
                                {"regime": "bubbly", "t_from_s": -1, "t_to_s": 5}, {"regime": "bubbly", "t_from_s": 3}])
async def test_flow_regime_rejects_bad_input(client, bus, kw):
    rid, *_ = await finished_sim_run(client, bus)
    item = (await frame(client, rid)).json()["evidence"]["id"]
    assert (await _obs(client, rid, item, **kw)).status_code in (400, 422)
    assert (await client.get(f"/api/portal/runs/{rid}/observations")).json()["observations"] == []


EST = {"inner_diameter_um": 500, "length_mm": 1000, "dead_volume_ul": 2,
       "flow_sources": [{"label": "water", "source": "pump_reported", "channel": "pump_rate_h2o_ul_min", "q_ul_min": 100},
                        {"label": "measured", "source": "measured", "q_ul_min": 80, "sigma_q_ul_min": 4}],
       "assumptions": ["single-phase plug flow"]}


@pytest.mark.asyncio
async def test_residence_estimate_saved_computed_and_exported(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    r = await client.post(f"/api/portal/runs/{rid}/residence-estimates", json={"request_id": "e1", **EST})
    assert r.status_code == 201, r.text
    e = r.json()["estimate"]
    vol = 3.141592653589793 * 0.25 ** 2 * 1000 + 2
    assert e["geometry"]["volume_ul"] == pytest.approx(vol)
    assert e["flow_sources"][0]["residence_time_s"] == pytest.approx(vol / 100 * 60)
    assert e["flow_sources"][0]["note"] == "pump-reported flow, not an independent measurement"
    assert e["flow_sources"][1]["sigma_residence_time_s"] > 0
    assert "not a measurement" in e["label"] and e["assumptions"] == ["single-phase plug flow"]
    assert (await client.post(f"/api/portal/runs/{rid}/residence-estimates", json={"request_id": "e1", **EST})).json()["duplicate"] is True
    got = (await client.get(f"/api/portal/runs/{rid}/residence-estimates")).json()["estimates"]
    assert len(got) == 1 and got[0]["id"] == e["id"]
    pkg = await client.get(f"/api/portal/runs/{rid}/package")
    z = zipfile.ZipFile(io.BytesIO(pkg.content))
    saved = json.loads(z.read("run/residence_time_estimates.json"))
    assert saved[0]["geometry"]["volume_ul"] == pytest.approx(vol)


@pytest.mark.asyncio
@pytest.mark.parametrize("patch", [{"assumptions": []}, {"flow_sources": []}, {"inner_diameter_um": -1}, {"length_mm": 0},
                                   {"flow_sources": [{"source": "guess", "q_ul_min": 5}]}, {"flow_sources": [{"source": "manual", "q_ul_min": 0}]}])
async def test_residence_estimate_rejects_incomplete_input(client, bus, patch):
    rid, *_ = await finished_sim_run(client, bus)
    r = await client.post(f"/api/portal/runs/{rid}/residence-estimates", json={**EST, **patch})
    assert r.status_code in (400, 422)
    assert (await client.get(f"/api/portal/runs/{rid}/residence-estimates")).json()["estimates"] == []
