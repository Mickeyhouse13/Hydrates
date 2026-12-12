"""Analysis eligibility: one backend rule (eligibility-2) for detectable onset, front propagation rate and measured subcooling,
with reason codes, plain explanations, evidence references and coverage, consumed alike by Run Review, cohorts and exports.

Regression scenarios: a confirmed onset bracket, a reviewed no-onset run, a rejected candidate with frost-obscured evidence, a
simulated run, a run with declared pressure only, a loss of valid pressure during the analysis window, a front fit with missing
calibration, a legacy review record, and the same verdict appearing in Run Review, cohort selection and the exported package."""
from __future__ import annotations

import io
import json
import zipfile

import pytest

from mh100_app import analysis_eligibility as ae
from mh100_app import front_analysis as fa
from mh100_app import onset as on
from mh100_app import portal_api as pa
from mh100_app import run_review as rv

from .co2_baseline import DECLARED, T0, measured
from .test_onset import co2_run, watch  # noqa: F401  (watch is a fixture)
from .test_run_review import _run_with_spectra
from .test_run_control import SIM, save_source

SIMS = {"include_simulated": "true"}


def by(e):
    return {i["analysis"]: i for i in e["analyses"]}


async def elig(client, rid):
    r = await client.get(f"/api/portal/runs/{rid}/eligibility")
    assert r.status_code == 200, r.text
    return r.json()


async def review(client, rid, verdict, **kw):
    sp = (await client.get(f"/api/run-review/runs/{rid}")).json()["spectra"]
    body = {"outcome": "hydrate onset", "verdict": verdict, "reason": kw.pop("reason", f"{verdict} because"),
            "links": [{"kind": "spectrum", "id": sp[5]["id"]}]}
    if verdict == "onset_confirmed":
        body.update(onset_observation=sp[5]["id"], last_negative_observation=sp[4]["id"], detection="raman", confidence="high",
                    method="O-H band ratio rises and stays")
    elif verdict == "no_onset":
        body.update(last_usable_observation=sp[7]["id"], confirm_no_onset=True)
    elif verdict == "inconclusive":
        body["category"] = "frost_or_fog"
    elif verdict == "invalid":
        body["affects"] = list(rv.AFFECTS)
    elif verdict == "candidate_rejected":
        body["candidate_observation"] = sp[5]["id"]
    r = await client.post(f"/api/run-review/runs/{rid}/outcomes", json={**body, **kw})
    assert r.status_code == 200, r.text
    return sp


@pytest.mark.asyncio
async def test_confirmed_onset_bracket_and_the_three_results_judged_independently(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    a = by(await elig(client, rid))
    assert a["detectable_onset"]["status"] == "needs_review" and a["detectable_onset"]["codes"] == ["NOT_REVIEWED"]
    assert a["measured_subcooling"]["status"] == "eligible"                           # verified pressure, labelled temperature, covered
    ms = a["measured_subcooling"]
    assert ms["equilibrium_model"]["gas"] == "CO2" and ms["equilibrium_model"]["version"]
    assert ms["temperature"]["location"] and ms["coverage"]["pressure"]["ok"] and ms["coverage"]["temperature"]["ok"]
    assert a["front_propagation_rate"]["codes"] == ["NO_FRONT_ANALYSIS"]
    assert all(i["rule_version"] == "eligibility-2" for i in a.values())

    sp = await review(client, rid, "onset_confirmed")
    e = await elig(client, rid)
    a = by(e)
    d = a["detectable_onset"]
    assert d["status"] == "eligible" and d["result"] == "event"
    assert d["verdict"]["bracket"]["from_t"] == sp[4]["t"] and d["verdict"]["bracket"]["to_t"] == sp[5]["t"]
    assert d["verdict"]["detection"] == "raman" and d["verdict"]["confidence"] == "high" and d["verdict"]["revision"] == 1
    assert d["induction_time"]["available"] and d["induction_time"]["rule"] == "stability_zone_entry"
    assert a["induction_statistics"]["status"] == "eligible"
    assert e["window"]["from_t"] == pytest.approx(T0 + 60) and e["window"]["to_t"] == sp[5]["t"]
    # the cohort still keeps a simulated, unfinished run out of study results by default, and says why
    assert set(e["cohort"]["codes"]) == {"SIMULATED_SOURCE", "RUN_NOT_COMPLETED"} and e["source"]["simulated"]

    # without a named negative observation the lower bound stays unknown
    await review(client, rid, "onset_confirmed", last_negative_observation=None)
    d = by(await elig(client, rid))["detectable_onset"]
    assert d["verdict"]["bracket"]["from_t"] is None and d["verdict"]["bracket"]["lower_bound"] == "unknown"


@pytest.mark.asyncio
async def test_reviewed_no_onset_is_right_censored_at_its_evidence(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    sp = await review(client, rid, "no_onset")
    d = by(await elig(client, rid))["detectable_onset"]
    assert d["status"] == "eligible" and d["result"] == "right_censored"
    assert d["verdict"]["censored_at"]["evidence"] == {"kind": "spectrum", "id": sp[7]["id"]}


@pytest.mark.asyncio
async def test_rejected_candidate_with_frost_is_not_censored_until_a_separate_outcome(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    await review(client, rid, "candidate_rejected", category="frost_or_fog", reason="frost on the window: the dyad shift is ice")
    b = (await client.get(f"/api/run-review/runs/{rid}")).json()
    o = b["outcomes"][0]
    assert o["current"] is None and o["rejections"][0]["category"] == "frost_or_fog" and b["review_status"] == "not_reviewed"
    a = by(await elig(client, rid))
    d = a["detectable_onset"]
    assert d["status"] == "needs_review" and d["codes"] == ["CANDIDATE_REJECTED_NO_OUTCOME"] and d["result"] is None
    assert "frost on the window" in d["reasons"][0]["text"] and d["reasons"][0]["evidence"]
    assert d["rejected_candidates"][0]["category"] == "frost_or_fog"
    out = (await client.get("/api/kinetics/reviewed-comparison", params=SIMS)).json()
    assert any(x["run_id"] == rid and "CANDIDATE_REJECTED_NO_OUTCOME" in x["codes"] for x in out["excluded"])
    # only an explicit no-onset verdict makes it right-censored
    await review(client, rid, "no_onset")
    assert by(await elig(client, rid))["detectable_onset"]["result"] == "right_censored"


@pytest.mark.asyncio
async def test_declared_pressure_only_keeps_the_onset_but_not_measured_subcooling(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    monkeypatch.setattr(on, "_pressure", lambda exp, ctx: DECLARED)
    await review(client, rid, "onset_confirmed")
    e = await elig(client, rid)
    a = by(e)
    assert a["detectable_onset"]["status"] == "eligible"                                # Raman onset still reviewable
    assert a["measured_subcooling"]["codes"] == ["PRESSURE_NOT_VERIFIED"]
    assert not e["time_zero"]["available"] and "needs measured subcooling" in e["time_zero"]["reason"]
    assert a["detectable_onset"]["induction_time"]["available"] is False                # evidence kept, induction time explained
    assert {"INDUCTION_TIME_UNAVAILABLE", "PRESSURE_NOT_VERIFIED"} <= set(a["induction_statistics"]["codes"])
    pl = a["planning_estimate"]
    assert pl["eligible"] and pl["basis"] == "declared" and "declared" in pl["inputs"][0]["provenance"]
    o = (await client.get(f"/api/onset/runs/{rid}")).json()
    assert o["conditions"]["measured"] is False and "subcooling_k" not in o["final"] and "points" not in o["conditions"]["pressure"]


@pytest.mark.asyncio
async def test_losing_valid_pressure_inside_the_analysis_window_is_caught(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    monkeypatch.setattr(on, "_pressure", measured(drop_out=(T0 + 3600, T0 + 7200)))
    await review(client, rid, "onset_confirmed")
    a = by(await elig(client, rid))
    ms = a["measured_subcooling"]
    assert ms["codes"] == ["PRESSURE_GAP_IN_WINDOW"] and ms["coverage"]["temperature"]["ok"]
    gap = ms["coverage"]["pressure"]["gaps"][0]
    assert gap["from_t"] < T0 + 3600 and gap["to_t"] > T0 + 7200
    assert ms["reasons"][0]["evidence"][0]["kind"] == "moment"
    assert a["detectable_onset"]["status"] == "eligible" and a["induction_statistics"]["codes"] == ["PRESSURE_GAP_IN_WINDOW"]
    # a gap outside the window does not matter
    monkeypatch.setattr(on, "_pressure", measured(drop_out=(T0 + 20 * 3600, T0 + 21 * 3600)))
    assert by(await elig(client, rid))["measured_subcooling"]["status"] == "eligible"


def _marks(cal):
    return [{"observation_id": i, "evidence_id": f"image/f{i}.png", "file": f"f{i}.png", "x_px": 10.0 + 20 * i, "y_px": 50.0,
             "width_px": 640, "height_px": 480, "acquired_unix_s": T0 + 36000 + 10 * i, "acquired_utc": None, "calibration": cal}
            for i in range(4)]


@pytest.mark.asyncio
async def test_front_fit_needs_calibration_and_an_axis_but_not_the_induction_time(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    monkeypatch.setattr(on, "_pressure", lambda exp, ctx: DECLARED)                     # induction time unavailable
    exp, ctx = pa._resolve(rid)
    axis = {"origin": {"x_px": 0, "y_px": 50}, "through": {"x_px": 600, "y_px": 50}}
    res = fa.compute(_marks(None), None, axis, None, True)
    pa._st().add_front_analysis(exp.id, rid, {"inputs": {}, "result": res, "computed_utc": "x"}, "f1")
    f = by(await elig(client, rid))["front_propagation_rate"]
    assert f["codes"] == ["CALIBRATION_MISSING"] and f["evidence"]
    cal = {"um_per_px": 0.5, "um_per_px_sigma": 0.01, "reference": "stage micrometer 2026-12-01"}
    pa._st().add_front_analysis(exp.id, rid, {"inputs": {}, "result": fa.compute(_marks(cal), None, None, None, True), "computed_utc": "x"}, "f2")
    assert by(await elig(client, rid))["front_propagation_rate"]["codes"] == ["AXIS_NOT_DEFINED"]
    pa._st().add_front_analysis(exp.id, rid, {"inputs": {}, "result": fa.compute(_marks(cal), None, axis, None, True), "computed_utc": "x"}, "f3")
    a = by(await elig(client, rid))
    f = a["front_propagation_rate"]
    assert f["status"] == "eligible" and f["rate"]["v_um_s"] == pytest.approx(1.0) and f["rate"]["uncertainty_basis"]
    assert f["fit_interval"]["t_to_s"] == pytest.approx(30) and f["n_points"] == 4
    rows = (await client.get("/api/portal/front-analyses/compare")).json()["rows"]       # the comparison shows the same rule
    judged = [r["eligibility"] for r in rows if r["eligibility"]["judged_analysis"]]
    assert judged and judged[0]["front_propagation_rate"]["status"] == "eligible" and judged[0]["rule_version"] == ae.RULE_VERSION
    assert not a["induction_statistics"]["eligible"]                                     # independent of each other
    # invalid for front rate only: the onset verdict stands
    await review(client, rid, "onset_confirmed")
    await review(client, rid, "invalid", affects=["front_propagation_rate"], reason="the frames are of the wrong capillary")
    a = by(await elig(client, rid))
    assert a["front_propagation_rate"]["codes"] == ["REVIEW_INVALID"] and a["detectable_onset"]["result"] == "event"


@pytest.mark.asyncio
async def test_legacy_review_records_stay_readable_and_need_review(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    sp = (await client.get(f"/api/run-review/runs/{rid}")).json()["spectra"]
    exp, _ = pa._resolve(rid)
    old = {"outcome": "hydrate onset", "verdict": "onset_confirmed", "reason": "recorded before rule 2", "utc": "2026-12-01T00:00:00+00:00",
           "actor": "erfan", "links": [{"kind": "spectrum", "id": sp[5]["id"]}],
           "onset_observation": {"kind": "spectrum", "id": sp[5]["id"], "t": sp[5]["t"], "utc": sp[5]["utc"]},
           "bracket": {"from_t": sp[4]["t"], "to_t": sp[5]["t"], "from_utc": sp[4]["utc"], "to_utc": sp[5]["utc"], "note": "old"}}
    rv._path(exp).write_text(json.dumps([old]), encoding="utf-8")
    b = (await client.get(f"/api/run-review/runs/{rid}")).json()
    assert b["review_status"] == "needs_review" and b["outcomes"][0]["current"]["reason"] == "recorded before rule 2"
    assert any("how the onset was detected" in m for m in b["outcomes"][0]["needs_review"])
    d = by(await elig(client, rid))["detectable_onset"]
    assert d["status"] == "needs_review" and d["codes"] == ["LEGACY_REVIEW"]
    assert (await client.get("/api/portal/runs", params={"review": "needs_review"})).json()["runs"][0]["key"] == rid


@pytest.mark.asyncio
async def test_no_usable_evidence_keeps_the_run_listed_with_its_reason(client, watch, monkeypatch):
    await save_source(client, SIM)
    rid = await co2_run(client, "bare", {"id": "cap-9"})
    d = by(await elig(client, rid))["detectable_onset"]
    assert d["status"] == "not_eligible" and d["codes"] == ["NO_USABLE_EVIDENCE"]
    assert d["reasons"][0]["text"] == "no Raman spectra or microscope frames are saved with this run"
    assert (await client.get("/api/portal/runs/none-such/eligibility")).status_code == 404


@pytest.mark.asyncio
async def test_the_same_verdict_in_run_review_cohort_selection_and_the_export(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    await review(client, rid, "onset_confirmed")
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "x"})).status_code == 200
    live = await elig(client, rid)
    assert live["cohort"]["codes"] == ["SIMULATED_SOURCE"]
    # cohort selection: excluded by default as simulated, included (labelled) when simulations are asked for
    real = (await client.get("/api/kinetics/reviewed-comparison")).json()
    assert [x["codes"] for x in real["excluded"] if x["run_id"] == rid] == [["SIMULATED_SOURCE"]]
    sims = (await client.get("/api/kinetics/reviewed-comparison", params=SIMS)).json()
    run = next(r for g in sims["groups"] for r in g["runs"] if r["run_id"] == rid)
    assert run["simulated"] and run["detection"] == "raman" and run["verdict"] == live["analyses"][0]["verdict"]["verdict"]
    # the export carries the same result
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    packed = json.loads(z.read("run/analysis_eligibility.json"))
    strip = lambda e: [(i["analysis"], i["status"], i["codes"], [r["text"] for r in i["reasons"]]) for i in e["analyses"]]
    assert strip(packed) == strip(live) and packed["rule_version"] == ae.RULE_VERSION
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert man["eligibility_rule"] == ae.RULE_VERSION and {i["analysis"] for i in man["analysis_eligibility"]} >= set(ae.OUTCOMES)


def test_time_zero_follows_the_study_rule(monkeypatch):
    class St:
        def list_run_events(self, rid):
            return [{"kind": "step_changed", "step_index": 2, "ts_utc": "2026-12-09T01:00:00+00:00"}]
    monkeypatch.setattr(pa, "_st", lambda: St())
    ctx = lambda rule, step=None: {"run_id": "r", "started_utc": "2026-12-09T00:00:00+00:00",
                                   "template_snapshot": {"steps": [{"id": "a"}, {"id": "b"}, {"id": "hold"}]},
                                   "meta": {"study": {"id": "S", "revision": 2, "plan": {"time_zero": {"rule": rule, "step_id": step}}}}}
    cond = {"measured": True, "t_enter": T0 + 60}
    assert ae.time_zero(None, ctx("run_start"), cond)["t"] == T0
    tz = ae.time_zero(None, ctx("step_start", "hold"), cond)
    assert tz["t"] == T0 + 3600 and tz["defined_by"] == "study plan S revision 2"
    assert ae.time_zero(None, ctx("step_start", "c9"), cond)["reason"] == "the run's protocol has no step c9"
    assert ae.time_zero(None, ctx("stability_zone_entry"), cond)["t"] == T0 + 60
    no = ae.time_zero(None, ctx("stability_zone_entry"), {"measured": False, "t_enter": T0 + 60, "planning_only_reasons": ["declared pressure"]})
    assert not no["available"] and "declared pressure" in no["reason"]
