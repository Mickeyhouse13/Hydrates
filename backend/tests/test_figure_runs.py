"""Figure Studio for saved runs: explicit alignment, saved spec reproduces the plot and its data, survives a source switch and export."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile

import pytest

from .test_front_conditions import review_run
from .test_run_control import SIM, save_source


def spec(run, **kw):
    return {"title": "T", "series": [{"run": run, "field": "rail_temperature_c", "offset_s": 0, **kw}]}


@pytest.mark.asyncio
async def test_saved_figure_reproduces_data_survives_source_switch_and_exports(client, bus):
    a = await review_run(client, "k1", t0_c=3.0)
    b = await review_run(client, "k2", t0_c=5.0)
    sp = {"title": "Rail T", "series": [{"run": a, "field": "rail_temperature_c", "offset_s": 0, "label": "A"},
                                        {"run": b, "field": "rail_temperature_c", "offset_s": 30, "label": "B shifted", "t_from_s": 10, "t_to_s": 50}]}
    p = await client.post(f"/api/portal/runs/{b}/figures/preview", json={"spec": sp})
    assert p.status_code == 200, p.text
    fig = p.json()["figure"]
    sb = fig["series"][1]
    assert sb["t_aligned_s"][0] == pytest.approx(sb["t_original_s"][0] + 30) and min(sb["t_original_s"]) >= 10 and max(sb["t_original_s"]) <= 50
    assert "first sample" in fig["series"][0]["time_zero"]
    assert (await client.get(f"/api/portal/runs/{b}/figures")).json()["figures"] == []                 # preview saves nothing
    r = await client.post(f"/api/portal/runs/{b}/figures", json={"request_id": "g1", "spec": sp})
    assert r.status_code == 201, r.text
    fid = r.json()["figure"]["id"]
    assert (await client.post(f"/api/portal/runs/{b}/figures", json={"request_id": "g1", "spec": sp})).json()["duplicate"] is True
    await save_source(client, SIM)                                                                        # switch active source
    re = (await client.get(f"/api/portal/runs/{b}/figures/{fid}")).json()
    assert re["matches_saved"] is True and re["rendered"]["series"][1]["n"] == sb["n"]
    text = (await client.get(f"/api/portal/runs/{b}/figures/{fid}/data.csv")).text
    rows = list(csv.DictReader(io.StringIO(text)))
    assert {x["series"] for x in rows} == {"A", "B shifted"} and len(rows) == r.json()["figure"]["n_points"]
    assert hashlib.sha256(text.encode()).hexdigest() == r.json()["figure"]["data_sha256"]
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{b}/package")).content))
    names = z.namelist()
    saved = json.loads(z.read(next(n for n in names if n.endswith(f"figure_{fid}.json"))))
    assert saved["spec"]["series"][1]["offset_s"] == 30.0 and saved["sources"][0]["source_mode"] == "CSV_IMPORT"
    assert z.read(next(n for n in names if n.endswith(f"figure_{fid}_data.csv"))).decode() == text


@pytest.mark.asyncio
@pytest.mark.parametrize("patch,code", [({"offset_s": None}, "alignment_required"), ({"field": "nope"}, "invalid_spec"), ({"t_from_s": 5, "t_to_s": 5}, "invalid_spec"),
                                        ({"run": "ghost"}, "run_not_found"), ({"t_from_s": 1e6, "t_to_s": 2e6}, "no_data")])
async def test_bad_specs_are_refused_and_nothing_saved(client, bus, patch, code):
    a = await review_run(client, "k1", t0_c=3.0)
    s = spec(a)
    s["series"][0].update(patch)
    r = await client.post(f"/api/portal/runs/{a}/figures", json={"request_id": "x", "spec": s})
    assert r.status_code in (404, 409, 422) and r.json()["code"] == code, r.text
    assert (await client.get(f"/api/portal/runs/{a}/figures")).json()["figures"] == []


@pytest.mark.asyncio
async def test_mixed_units_and_missing_channel_are_refused(client, bus):
    a = await review_run(client, "k1", t0_c=3.0)
    mixed = {"series": [{"run": a, "field": "rail_temperature_c", "offset_s": 0}, {"run": a, "field": "upstream_pressure_bar", "offset_s": 0}]}
    r = await client.post(f"/api/portal/runs/{a}/figures", json={"request_id": "m", "spec": mixed})
    assert r.status_code == 422 and r.json()["code"] == "mixed_units"
    flow = await client.post(f"/api/portal/runs/{a}/figures", json={"request_id": "f", "spec": spec(a, field="flow_h2o_ul_min")})
    assert flow.status_code == 409 and flow.json()["code"] == "no_data"                                   # imported file recorded no flow: nothing invented
