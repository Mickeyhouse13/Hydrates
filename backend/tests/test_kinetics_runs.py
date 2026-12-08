"""Formation Kinetics from saved runs: fit selected saved front analyses, save inputs/parameters/uncertainty/residuals, survive a source switch and export."""
from __future__ import annotations

import io
import json
import zipfile

import pytest

from .test_front_conditions import review_run, sequence, save, source_csv
from .test_run_control import save_source, SIM
from .test_front_analysis import V_PX_S


async def analysis(client, key, t0_c, scale):
    rid = await review_run(client, key, t0_c=t0_c)
    _, marks = await sequence(client, rid, tag=key, rate_px_s=V_PX_S * scale)
    return rid, (await save(client, rid, marks, rid_tag=key))["id"]


@pytest.mark.asyncio
async def test_fit_saved_with_inputs_survives_source_switch_and_export(client, bus):
    a1 = await analysis(client, "k1", 3.0, 1.0)
    a2 = await analysis(client, "k2", 4.0, 0.7)
    a3 = await analysis(client, "k3", 5.0, 0.5)
    ids = [a1[1], a2[1], a3[1]]
    anchor = a3[0]
    pre = await client.post(f"/api/portal/runs/{anchor}/kinetics-fits/compute", json={"analysis_ids": ids})
    assert pre.status_code == 200, pre.text
    assert (await client.get(f"/api/portal/runs/{anchor}/kinetics-fits")).json()["fits"] == []          # preview stores nothing
    r = await client.post(f"/api/portal/runs/{anchor}/kinetics-fits", json={"request_id": "f1", "analysis_ids": ids})
    assert r.status_code == 201, r.text
    f = r.json()["fit"]
    assert f["result"]["n_points"] == 3 and f["result"]["sigma_K"] is not None and f["result"]["sigma_n"] is not None
    assert [i["analysis_id"] for i in f["inputs"]] == ids and all(i["residual_um_s"] is not None and i["time_origin"] for i in f["inputs"])
    assert {i["run_id"] for i in f["inputs"]} == {a1[0], a2[0], a3[0]} and "not a mechanistic" in f["label"]
    assert (await client.post(f"/api/portal/runs/{anchor}/kinetics-fits", json={"request_id": "f1", "analysis_ids": ids})).json()["duplicate"] is True
    await save_source(client, SIM)                                                                          # switch the active source
    got = (await client.get(f"/api/portal/runs/{anchor}/kinetics-fits")).json()["fits"]
    assert len(got) == 1 and got[0]["result"]["K"] == f["result"]["K"]
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{anchor}/package")).content))
    saved = json.loads(z.read(next(n for n in z.namelist() if n.endswith("run/kinetics_fits.json"))))
    assert saved[0]["inputs"][0]["source_mode"] == "CSV_IMPORT" and saved[0]["result"]["n"] == f["result"]["n"]


@pytest.mark.asyncio
async def test_refuses_bad_selections_and_stores_nothing(client, bus):
    a1 = await analysis(client, "k1", 3.0, 1.0)
    a2 = await analysis(client, "k2", 4.0, 0.7)
    rid = a2[0]
    url = f"/api/portal/runs/{rid}/kinetics-fits"
    for body, code in [({"analysis_ids": []}, "invalid_selection"), ({"analysis_ids": [a1[1], a1[1]]}, "invalid_selection"),
                       ({"analysis_ids": [a1[1], 9999]}, "analysis_not_found"), ({"analysis_ids": [a1[1], a2[1]]}, "fit_failed")]:
        r = await client.post(url, json={"request_id": "x", **body})
        assert r.status_code in (404, 422) and r.json()["code"] == code, (body, r.text)
    assert (await client.get(url)).json()["fits"] == []


@pytest.mark.asyncio
async def test_one_pressure_only(client, bus):
    runs = []
    for key, p in (("k1", 60.0), ("k2", 60.0), ("k3", 90.0)):
        await save_source(client, source_csv(t0_c=3.0 + len(runs), p_bar=p))
        from .test_run_control import ready_run
        rid = await ready_run(client, key)
        await client.post(f"/api/lab-runs/{rid}/start")
        await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "r"})
        _, marks = await sequence(client, rid, tag=key, rate_px_s=V_PX_S / (1 + len(runs)))
        runs.append((rid, (await save(client, rid, marks, rid_tag=key))["id"]))
    r = await client.post(f"/api/portal/runs/{runs[0][0]}/kinetics-fits", json={"request_id": "p", "analysis_ids": [x[1] for x in runs]})
    assert r.status_code == 422 and r.json()["code"] == "pressure_range"
