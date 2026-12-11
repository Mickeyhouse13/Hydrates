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


# -- My Run Figures: alignment by a named event, Lab Controller channels, and the figure + data + recipe bundle ---------------

@pytest.mark.asyncio
async def test_series_align_on_each_runs_own_named_event_and_a_run_without_it_is_refused(client, bus, monkeypatch):
    from mh100_app import figure_runs_api as fr
    a = await review_run(client, "k1", t0_c=3.0)
    b = await review_run(client, "k2", t0_c=5.0)
    base = {"title": "T", "series": [{"run": a, "field": "rail_temperature_c", "offset_s": 0}, {"run": b, "field": "rail_temperature_c", "offset_s": 0}]}
    plain = (await client.post(f"/api/portal/runs/{a}/figures/preview", json={"spec": base})).json()["figure"]
    # "first sample" is a real event of an imported run: aligning on it gives the run's own axis back
    first = (await client.post(f"/api/portal/runs/{a}/figures/preview", json={"spec": {**base, "align_event": "first sample"}})).json()["figure"]
    assert first["series"][0]["t_aligned_s"] == pytest.approx(plain["series"][0]["t_aligned_s"])
    assert first["align_event"] == "first sample" and "from first sample" in first["x_label"]
    assert first["series"][0]["run_serial"].startswith("MH100-") and first["series"][0]["label"].startswith(first["series"][0]["run_serial"])
    # each run is shifted by ITS OWN event time
    real = fr.named_events
    def shifted(exp, ctx, tele=None):
        ev = real(exp, ctx, tele)
        t0 = next(e["t"] for e in ev if e["name"] == "first sample")
        return ev + [{"name": "valve opened", "t": t0 + (20 if ctx["run_id"] == a else 50), "utc": "x", "source": "test"}]
    monkeypatch.setattr(fr, "named_events", shifted)
    al = (await client.post(f"/api/portal/runs/{a}/figures/preview", json={"spec": {**base, "align_event": "valve opened"}})).json()["figure"]
    for i, d in ((0, 20), (1, 50)):
        assert al["series"][i]["t_aligned_s"] == pytest.approx([t - d for t in plain["series"][i]["t_aligned_s"]])
        assert al["series"][i]["event"]["name"] == "valve opened" and "valve opened of this run" in al["series"][i]["time_zero"]
    off = {**base, "align_event": "valve opened", "series": [base["series"][0], {**base["series"][1], "offset_s": 5}]}
    al5 = (await client.post(f"/api/portal/runs/{a}/figures/preview", json={"spec": off})).json()["figure"]
    assert al5["series"][1]["t_aligned_s"][0] == pytest.approx(al["series"][1]["t_aligned_s"][0] + 5)       # a stated offset still adds
    r = await client.post(f"/api/portal/runs/{a}/figures/preview", json={"spec": {**base, "align_event": "reviewed onset"}})
    assert r.status_code == 409 and r.json()["code"] == "event_missing" and "reviewed onset" in r.json()["error"]
    ev = (await client.get("/api/portal/figure-events", params={"runs": f"{a},{b}"})).json()
    assert "valve opened" in ev["common"] and "first sample" in ev["common"] and all(r["run_serial"] for r in ev["runs"])


@pytest.mark.asyncio
async def test_bundle_holds_the_figure_its_data_and_its_recipe(client, bus):
    a = await review_run(client, "k1", t0_c=3.0)
    sp = {"title": "Rail T", "align_event": "first sample", "series": [{"run": a, "field": "rail_temperature_c", "offset_s": 0, "label": "A"}]}
    r = await client.post(f"/api/portal/runs/{a}/figures", json={"request_id": "b1", "spec": sp})
    assert r.status_code == 201, r.text
    fid = r.json()["figure"]["id"]
    resp = await client.get(f"/api/portal/runs/{a}/figures/{fid}/bundle.zip")
    assert resp.status_code == 200 and resp.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(resp.content))
    names = sorted(z.namelist())
    assert [n.rsplit("_figure", 1)[1] for n in names] == [f"{fid}.svg", f"{fid}_data.csv", f"{fid}_recipe.json"]
    assert names[0].startswith("MH100-")                                                      # named by the run serial
    svg = z.read(next(n for n in names if n.endswith(".svg"))).decode()
    assert svg.startswith("<svg") and "Rail T" in svg and "<path" in svg
    rec = json.loads(z.read(next(n for n in names if n.endswith("_recipe.json"))))
    assert rec["spec"]["align_event"] == "first sample" and rec["rendered_now_matches_saved"] is True
    assert rec["sources"][0]["run_serial"].startswith("MH100-") and rec["sources"][0]["event"]["name"] == "first sample"
    data = z.read(next(n for n in names if n.endswith("_data.csv"))).decode()
    assert hashlib.sha256(data.encode()).hexdigest() == rec["data_sha256"]


def test_lab_controller_channels_are_offered_and_read_only_when_quality_is_ok():
    from mh100_app import figure_runs_api as fr
    f = fr.all_fields()
    assert "te_control_temp_c" in f and "p_up_bar" in f and "rail_temperature_c" in f and "te_output_on" not in f
    assert fr.value_of({"channels": {"p_up_bar": {"value": 26.5, "quality": "ok"}}}, "p_up_bar") == 26.5
    assert fr.value_of({"channels": {"p_up_bar": {"value": 26.5, "quality": "stale"}}}, "p_up_bar") is None
    assert fr.value_of({"rail_temperature_c": 4.0}, "rail_temperature_c") == 4.0
