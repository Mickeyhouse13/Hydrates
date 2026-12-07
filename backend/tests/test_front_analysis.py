"""Step 6: hydrate front propagation from saved front marks: position along the axis, rate fit, uncertainty, save, package."""
from __future__ import annotations

import base64
import csv
import io
import json
import math
import zipfile

import pytest
from PIL import Image, ImageDraw

from mh100_app import front_analysis as fa

from .test_portal_api import finished_sim_run

CAL = {"um_per_px": 2.5, "um_per_px_sigma": 0.05, "reference": "stage micrometer 2026-02-01"}
V_TRUE_UM_S = 50.0                      # known rate of the synthetic sequence
V_PX_S = V_TRUE_UM_S / CAL["um_per_px"]  # 20 px/s
X0_PX, DT_S, N = 30.0, 2.0, 7
T_START = "2026-03-03T10:00:00+00:00"


def frame_png(x_front: float, w=400, h=100) -> bytes:
    """A synthetic frame: a bright band whose leading edge is at x_front (the thing the operator would mark)."""
    im = Image.new("L", (w, h), 30)
    ImageDraw.Draw(im).rectangle([0, 30, int(x_front), 70], fill=180)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def stamp(i: float) -> str:
    base = 1_772_532_000.0 + i * DT_S                     # 2026-03-03T10:00:00Z + i*DT
    from datetime import datetime, timezone
    return datetime.fromtimestamp(base, timezone.utc).isoformat()


async def build(client, rid, n=N, noise=0.0, calibration=CAL, timestamps=True, tag="s", y_px=50.0, x_fn=None):
    """Import n frames of the synthetic sequence, mark the front on each, return (frame_ids, mark_ids)."""
    frames, marks = [], []
    for i in range(n):
        x = x_fn(i) if x_fn else X0_PX + V_PX_S * i * DT_S + (noise if i % 2 else -noise)
        body = {"request_id": f"{tag}-f{i}", "filename": f"seq_{i}.png", "content_base64": base64.b64encode(frame_png(x)).decode()}
        if timestamps:
            body["acquired_utc"] = stamp(i)
        if calibration:
            body["calibration"] = calibration
        r = await client.post(f"/api/portal/runs/{rid}/evidence/frames", json=body)
        assert r.status_code == 201, r.text
        fid = r.json()["evidence"]["id"]
        o = await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": f"{tag}-m{i}", "evidence_id": fid, "kind": "front_position", "x_px": x, "y_px": y_px})
        assert o.status_code == 201, o.text
        frames.append(fid)
        marks.append(o.json()["observation"]["id"])
    return frames, marks


async def compute(client, rid, marks, **kw):
    body = {"mark_ids": marks, "shared_reference": True, **kw}
    return await client.post(f"/api/portal/runs/{rid}/front-analyses/compute", json=body)


@pytest.mark.asyncio
async def test_known_rate_is_recovered_with_zero_residuals_and_composed_uncertainty(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    _, marks = await build(client, rid)
    r = await compute(client, rid, marks)
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    ph, fit = res["physical"], res["fit"]
    assert ph["available"] and ph["v_um_s"] == pytest.approx(V_TRUE_UM_S, abs=1e-9) and fit["v_px_s"] == pytest.approx(V_PX_S, abs=1e-9)
    assert fit["n"] == N and all(abs(p["residual_um"]) < 1e-9 for p in res["points"] if p["in_fit"]) and fit["r2"] == pytest.approx(1.0)
    assert ph["sigma_fit_um_s"] == pytest.approx(0.0, abs=1e-9)
    assert ph["sigma_cal_um_s"] == pytest.approx(V_TRUE_UM_S * CAL["um_per_px_sigma"] / CAL["um_per_px"])            # 1 um/s from the scale alone
    assert ph["sigma_total_um_s"] == pytest.approx(math.hypot(ph["sigma_fit_um_s"], ph["sigma_cal_um_s"]))
    assert [p["t_s"] for p in res["points"]] == [pytest.approx(i * DT_S) for i in range(N)]                       # elapsed seconds from the first frame
    assert res["time_zero"]["source"] == "first_included_frame"
    assert res["points"][3]["position_um"] == pytest.approx((X0_PX + V_PX_S * 6) * CAL["um_per_px"])


@pytest.mark.asyncio
async def test_noisy_sequence_slope_is_within_its_stated_uncertainty(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    _, marks = await build(client, rid, n=9, noise=1.5)
    ph = (await compute(client, rid, marks)).json()["result"]["physical"]
    assert abs(ph["v_um_s"] - V_TRUE_UM_S) < 3 * ph["sigma_total_um_s"] and ph["sigma_fit_um_s"] > 0
    assert ph["ci95_halfwidth_um_s"] > ph["sigma_total_um_s"]


@pytest.mark.asyncio
async def test_interval_selects_points_and_reports_exclusions(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    _, marks = await build(client, rid, x_fn=lambda i: X0_PX + V_PX_S * i * DT_S + (60 if i >= 5 else 0))     # a stall-break after frame 4
    full = (await compute(client, rid, marks)).json()["result"]
    part = (await compute(client, rid, marks, interval={"t_from_s": 0, "t_to_s": 8})).json()["result"]
    assert part["physical"]["v_um_s"] == pytest.approx(V_TRUE_UM_S, abs=1e-9) and part["fit"]["n"] == 5
    assert abs(full["physical"]["v_um_s"] - V_TRUE_UM_S) > 5                                                       # the whole range is not the clean rate
    out = [p for p in part["points"] if not p["in_fit"]]
    assert len(out) == 2 and all(p["exclusion_reason"] == "outside the selected interval" and p["residual_um"] is None for p in out)
    bad = await compute(client, rid, marks, interval={"t_from_s": 8, "t_to_s": 2})
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_interval"
    few = (await compute(client, rid, marks, interval={"t_from_s": 0, "t_to_s": 2})).json()["result"]
    assert few["fit"]["available"] is False and few["physical"]["available"] is False


@pytest.mark.asyncio
async def test_uncalibrated_sequence_stays_in_pixels_and_gives_no_physical_rate(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    _, marks = await build(client, rid, calibration=None)
    res = (await compute(client, rid, marks)).json()["result"]
    assert res["fit"]["v_px_s"] == pytest.approx(V_PX_S) and res["physical"]["available"] is False
    assert any("pixel scale" in r for r in res["physical"]["reasons"]) and "v_um_s" not in res["physical"]
    assert all(p["position_um"] is None and p["residual_um"] is None for p in res["points"]) and res["points"][1]["position_px"] > 0


@pytest.mark.asyncio
async def test_physical_rate_needs_the_shared_reference_declaration_and_one_scale(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    _, marks = await build(client, rid)
    no_ref = (await client.post(f"/api/portal/runs/{rid}/front-analyses/compute", json={"mark_ids": marks})).json()["result"]
    assert no_ref["physical"]["available"] is False and "share one spatial reference" in no_ref["physical"]["reasons"][0] and no_ref["fit"]["available"]
    _, other = await build(client, rid, calibration={**CAL, "um_per_px": 3.0}, tag="t", n=3)
    mixed = (await compute(client, rid, marks[:4] + other)).json()["result"]
    assert mixed["physical"]["available"] is False and any("different pixel scales" in r for r in mixed["physical"]["reasons"])


@pytest.mark.asyncio
async def test_frames_without_timestamps_are_listed_but_not_fitted(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    _, stamped = await build(client, rid, n=5)
    _, bare = await build(client, rid, n=2, timestamps=False, tag="u")
    res = (await compute(client, rid, stamped + bare)).json()["result"]
    assert res["physical"]["available"] and res["fit"]["n"] == 5
    no_t = [p for p in res["points"] if not p["usable_time"]]
    assert len(no_t) == 2 and all(p["t_s"] is None and p["exclusion_reason"] == "no acquisition timestamp" for p in no_t)
    none = (await compute(client, rid, bare)).json()["result"]
    assert none["fit"]["available"] is False and none["time_zero"]["source"] == "none"
    assert all(p["position_px"] is not None for p in none["points"])                                                # still reviewable in pixels


@pytest.mark.asyncio
async def test_onset_frame_sets_time_zero_and_axis_projection(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    frames, marks = await build(client, rid, n=5, y_px=60.0)
    on = await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": "on", "evidence_id": frames[1], "kind": "candidate_onset", "x_px": 10, "y_px": 50})
    assert on.status_code == 201
    res = (await compute(client, rid, marks, onset_mark_id=on.json()["observation"]["id"])).json()["result"]
    assert res["time_zero"]["source"] == "candidate_onset" and res["time_zero"]["evidence_id"] == frames[1]
    assert res["points"][0]["t_s"] == pytest.approx(-DT_S) and res["points"][1]["t_s"] == pytest.approx(0.0)
    # a 45-degree axis from (0,0): position = (x + y) / sqrt(2); the rate is the axial component
    ax = {"origin": {"x_px": 0, "y_px": 0}, "through": {"x_px": 100, "y_px": 100}}
    d = (await compute(client, rid, marks, axis=ax)).json()["result"]
    assert d["axis"]["defined_by"] == "operator_points"
    assert d["points"][2]["position_px"] == pytest.approx((X0_PX + V_PX_S * 4 + 60.0) / math.sqrt(2))
    assert d["fit"]["v_px_s"] == pytest.approx(V_PX_S / math.sqrt(2))
    bad = await compute(client, rid, marks, axis={"origin": {"x_px": 0, "y_px": 0}, "through": {"x_px": 1, "y_px": 1}})
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_axis"


@pytest.mark.asyncio
async def test_marks_must_belong_to_the_run_and_be_usable(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    frames, marks = await build(client, rid, n=3)
    assert (await compute(client, rid, [marks[0], 99999])).status_code == 404
    assert (await compute(client, rid, marks[:1])).json()["code"] == "too_few_marks"
    dup = await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": "d2", "evidence_id": frames[0], "kind": "front_position", "x_px": 40, "y_px": 50})
    assert (await compute(client, rid, [marks[0], dup.json()["observation"]["id"], marks[1]])).json()["code"] == "duplicate_frame"
    big = await client.post(f"/api/portal/runs/{rid}/evidence/frames", json={"request_id": "big", "filename": "b.png", "content_base64": base64.b64encode(frame_png(30, w=500)).decode(), "acquired_utc": stamp(9)})
    bm = await client.post(f"/api/portal/runs/{rid}/observations", json={"evidence_id": big.json()["evidence"]["id"], "kind": "front_position", "x_px": 30, "y_px": 50})
    assert (await compute(client, rid, marks + [bm.json()["observation"]["id"]])).json()["code"] == "frame_size_mismatch"
    on = await client.post(f"/api/portal/runs/{rid}/observations", json={"evidence_id": frames[0], "kind": "candidate_onset", "x_px": 5, "y_px": 5})
    assert (await compute(client, rid, [on.json()["observation"]["id"], marks[1], marks[2]])).status_code == 404       # an onset is not a front mark
    assert (await compute(client, "nope", marks)).status_code == 404
    assert (await compute(client, rid, marks, run_id="someone-else")).json()["code"] == "run_mismatch"


@pytest.mark.asyncio
async def test_save_is_idempotent_reopens_and_goes_in_the_package(client, bus):
    rid, eid, *_ = await finished_sim_run(client, bus)
    frames, marks = await build(client, rid)
    body = {"request_id": "an-1", "mark_ids": marks, "shared_reference": True, "interval": {"t_from_s": 0, "t_to_s": 12}, "note": "clean run"}
    a = await client.post(f"/api/portal/runs/{rid}/front-analyses", json=body)
    assert a.status_code == 201, a.text
    again = await client.post(f"/api/portal/runs/{rid}/front-analyses", json=body)
    assert again.status_code == 200 and again.json()["duplicate"] is True and again.json()["analysis"]["id"] == a.json()["analysis"]["id"]
    clash = await client.post(f"/api/portal/runs/{rid}/front-analyses", json={**body, "interval": {"t_from_s": 0, "t_to_s": 8}})
    assert clash.status_code == 409 and clash.json()["code"] == "request_id_conflict"
    listed = (await client.get(f"/api/portal/runs/{eid}/front-analyses")).json()                                      # reached from the experiment id too
    assert listed["run_id"] == rid and len(listed["analyses"]) == 1
    saved = listed["analyses"][0]
    assert saved["result"]["physical"]["v_um_s"] == pytest.approx(V_TRUE_UM_S) and saved["inputs"]["note"] == "clean run" and saved["actor"] is None
    assert saved["open_link"].startswith("/hydrate?view=run-analysis&run=")
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    aid = saved["id"]
    meta = json.loads(z.read(f"run/front_propagation/analysis_{aid}.json"))
    assert meta["physical"]["v_um_s"] == pytest.approx(V_TRUE_UM_S) and meta["interval"] == {"t_from_s": 0.0, "t_to_s": 12.0}
    assert meta["source_frame_ids"] == frames and meta["fit_frame_ids"] == frames and meta["fit"]["n"] == N
    rows = list(csv.DictReader(io.StringIO(z.read(f"run/front_propagation/analysis_{aid}_points.csv").decode())))
    assert [r["frame_id"] for r in rows] == frames and [r["in_fit"] for r in rows] == ["yes"] * N
    assert float(rows[3]["position_um"]) == pytest.approx((X0_PX + V_PX_S * 6) * CAL["um_per_px"]) and float(rows[6]["t_s"]) == pytest.approx(12.0)
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert man["front_propagation_analyses"][0]["physical"]["v_um_s"] == pytest.approx(V_TRUE_UM_S)
    assert {"path": f"run/front_propagation/analysis_{aid}_points.csv", "kind": "front_propagation_points"} in man["included_artifacts"]


@pytest.mark.asyncio
async def test_uncalibrated_analysis_can_be_saved_and_exports_pixels_only(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    _, marks = await build(client, rid, calibration=None)
    a = (await client.post(f"/api/portal/runs/{rid}/front-analyses", json={"mark_ids": marks, "shared_reference": True})).json()["analysis"]
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    rows = list(csv.DictReader(io.StringIO(z.read(f"run/front_propagation/analysis_{a['id']}_points.csv").decode())))
    assert all(r["position_um"] == "" and r["residual_um"] == "" and r["position_px"] for r in rows)
    meta = json.loads(z.read(f"run/front_propagation/analysis_{a['id']}.json"))
    assert meta["physical"]["available"] is False and meta["fit"]["v_px_s"] == pytest.approx(V_PX_S)


def test_pure_compute_matches_hand_calculation():
    marks = [{"observation_id": i, "evidence_id": f"images/{i}", "file": f"images/{i}", "x_px": 10.0 + 4 * i, "y_px": 0.0, "width_px": 100, "height_px": 50,
              "acquired_unix_s": 100.0 + i, "acquired_utc": "x", "calibration": {"um_per_px": 2.0, "um_per_px_sigma": 0.1, "reference": "r"}} for i in range(4)]
    res = fa.compute(marks, None, None, None, True)
    assert res["physical"]["v_um_s"] == pytest.approx(8.0) and res["physical"]["sigma_cal_um_s"] == pytest.approx(8.0 * 0.1 / 2.0)
    with pytest.raises(fa.AnalysisError):
        fa.compute(marks[:1], None, None, None, True)
