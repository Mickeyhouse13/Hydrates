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


# -- what the figure rested on ------------------------------------------------------------------------------------------------

async def onset_review(client, rid, frames, pos, neg):
    r = await client.post(f"/api/run-review/runs/{rid}/outcomes", json={"outcome": "hydrate onset", "verdict": "onset_confirmed", "reason": "front seen",
        "links": [{"kind": "frame", "id": frames[pos]}], "detection": "optical_candidate", "confidence": "moderate", "method": "dark front",
        "onset_observation": frames[pos], "last_negative_observation": frames[neg]})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.asyncio
async def test_front_positions_align_on_the_reviewed_onset_and_the_recipe_says_what_it_rested_on(client, bus):
    from .test_front_conditions import save, sequence
    a = await review_run(client, "k1", t0_c=3.0)
    frames, marks = await sequence(client, a)
    axis = {"origin": {"x_px": 0, "y_px": 50}, "through": {"x_px": 400, "y_px": 50}}
    await save(client, a, marks, "one", axis=axis, interval={"t_from_s": 0, "t_to_s": 8})
    first = (await client.get(f"/api/portal/runs/{a}/front-analyses")).json()["analyses"][-1]["id"]
    await onset_review(client, a, frames, 2, 1)
    sp = {"title": "Front", "align_event": "reviewed onset", "series": [{"run": a, "field": "front_position_um", "offset_s": 0, "t_from_s": -4, "t_to_s": 8}]}
    r = await client.post(f"/api/portal/runs/{a}/figures", json={"request_id": "q", "spec": sp})
    assert r.status_code == 201, r.text
    f = r.json()["figure"]
    assert f["spec"]["series"][0]["analysis_id"] == first and f["unit"] == "µm"
    pv = f["provenance"]
    run = pv["runs"][0]
    assert run["reviews"][0]["revision"] == 1 and {"kind": "frame", "id": frames[2]} in run["reviews"][0]["evidence"]
    assert run["event"]["name"] == "reviewed onset" and run["event"]["review_revision"] == 1
    fit = run["front_fits"][0]
    assert fit["interval"] == {"t_from_s": 0.0, "t_to_s": 8.0} and fit["window_on_figure_s"] == pytest.approx([-4, 4]) and fit["frames"] == frames[:5]
    assert pv["series"][0]["unit"] == "µm" and pv["series"][0]["keep_from_s"] == -4 and pv["filters"]["smoothing"] == "none"
    assert pv["versions"]["eligibility_rule"] == "eligibility-3" and run["eligibility"]["results"]["front_propagation_rate"]["status"] == "eligible"
    url = f"/api/portal/runs/{a}/figures/{f['id']}"
    got = (await client.get(url)).json()
    assert got["matches_saved"] is True and got["changes"] == [] and got["rendered"]["series"][0]["t_aligned_s"][0] == pytest.approx(-4)

    # a newer fit does not change the saved figure; a new review revision moves its zero, and the reopened figure says so
    await save(client, a, marks, "two", axis=axis)
    assert (await client.get(url)).json()["matches_saved"] is True
    await onset_review(client, a, frames, 3, 2)
    got = (await client.get(url)).json()
    assert got["matches_saved"] is False
    assert any("was revision 1" in c and "now revision 2" in c for c in got["changes"]) and any("alignment event moved" in c for c in got["changes"])
    z = zipfile.ZipFile(io.BytesIO((await client.get(url + "/bundle.zip")).content))
    rec = json.loads(z.read(next(n for n in z.namelist() if n.endswith("_recipe.json"))))
    assert rec["format"].endswith("/2") and rec["provenance"]["runs"][0]["reviews"][0]["revision"] == 1 and rec["changed_since_saved"] == got["changes"]
    assert "<circle" in z.read(next(n for n in z.namelist() if n.endswith(".svg"))).decode()


@pytest.mark.asyncio
async def test_a_rejected_candidate_after_the_verdict_keeps_the_reviewed_onset(client, bus):
    from .test_front_conditions import sequence
    a = await review_run(client, "k1", t0_c=3.0)
    frames, _ = await sequence(client, a)
    await onset_review(client, a, frames, 2, 1)
    r = await client.post(f"/api/run-review/runs/{a}/outcomes", json={"outcome": "hydrate onset", "verdict": "candidate_rejected", "reason": "frost",
        "links": [{"kind": "frame", "id": frames[0]}], "candidate_observation": frames[0]})
    assert r.status_code == 200, r.text
    ev = (await client.get("/api/portal/figure-events", params={"runs": a})).json()
    assert "reviewed onset" in ev["common"]


@pytest.mark.asyncio
async def test_front_positions_need_a_calibrated_saved_fit(client, bus):
    from .test_front_conditions import save, sequence
    a = await review_run(client, "k1", t0_c=3.0)
    r = await client.post(f"/api/portal/runs/{a}/figures/preview", json={"spec": spec(a, field="front_position_um")})
    assert r.status_code == 409 and "no saved front analysis" in r.json()["error"]
    _, marks = await sequence(client, a, calibration=None)
    await save(client, a, marks)
    r = await client.post(f"/api/portal/runs/{a}/figures/preview", json={"spec": spec(a, field="front_position_um")})
    assert r.status_code == 409 and "pixel scale" in r.json()["error"]


@pytest.mark.asyncio
async def test_a_package_reports_a_figure_whose_other_run_is_missing(client, bus, monkeypatch):
    from mh100_app import figure_runs_api as fr
    a = await review_run(client, "k1", t0_c=3.0)
    fid = (await client.post(f"/api/portal/runs/{a}/figures", json={"request_id": "p", "spec": spec(a)})).json()["figure"]["id"]
    def gone(_spec):
        raise fr.SpecError("run_not_found", "Run 'other' was not found.", 404)
    monkeypatch.setattr(fr, "render", gone)
    r = await client.get(f"/api/portal/runs/{a}/package")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert any(n.endswith(f"figure_{fid}.json") for n in z.namelist()) and not any(n.endswith(f"figure_{fid}_data.csv") for n in z.namelist())
    man = next(json.loads(z.read(n)) for n in z.namelist() if n.endswith(".json") and b"missing_artifacts" in z.read(n))
    assert any(f"figure_{fid}_data.csv" in m["artifact"] and "not found" in m["reason"] for m in man["missing_artifacts"])
