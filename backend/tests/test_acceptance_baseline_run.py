"""Acceptance: a baseline run end to end. Record it, review its evidence, show exactly which analyses it qualifies for, export it,
and find in the package the same review, evidence, figure and eligibility the app shows. A run with missing reactor pressure or
unusable evidence stays visible with an explicit eligibility reason. (Reopening the package inside the Lab Controller on another
computer is the next step and is checked against these same files.)"""
from __future__ import annotations

import hashlib
import io
import json
import zipfile

import pytest

from mh100_app import onset as on

from .test_onset import co2_run, watch  # noqa: F401  (watch is a fixture)
from .test_run_review import _run_with_spectra
from .test_run_control import SIM, save_source


@pytest.mark.asyncio
async def test_baseline_run_record_review_eligibility_export(client, watch, monkeypatch):
    # 1. record a baseline run with Raman evidence (verified absolute reactor pressure stood in for the lab's)
    rid = await _run_with_spectra(client, watch, monkeypatch)
    # 2. review its evidence in Run Review
    sp = (await client.get(f"/api/run-review/runs/{rid}")).json()["spectra"]
    verdict = {"outcome": "hydrate onset", "verdict": "onset_confirmed", "reason": "3150 band rises at site A and stays",
               "links": [{"kind": "spectrum", "id": sp[5]["id"]}], "onset_observation": sp[5]["id"]}
    assert (await client.post(f"/api/run-review/runs/{rid}/outcomes", json=verdict)).status_code == 200
    # 3. exactly which analyses it qualifies for
    elig = (await client.get(f"/api/portal/runs/{rid}/eligibility")).json()
    names = {i["analysis"] for i in elig["analyses"]}
    assert names == {"onset_review", "measured_subcooling", "induction_statistics", "pressure_comparison", "front_propagation_rate", "planning_estimate"}
    assert set(elig["eligible"]) | set(elig["not_eligible"]) == names and not set(elig["eligible"]) & set(elig["not_eligible"])
    assert {"onset_review", "measured_subcooling", "pressure_comparison"} <= set(elig["eligible"])
    assert all(i["reasons"] for i in elig["analyses"] if not i["eligible"])           # every "no" says why
    # a figure of the run
    fig = await client.post(f"/api/portal/runs/{rid}/figures", json={"request_id": "acc-1", "spec": {
        "title": "Baseline", "series": [{"run": rid, "field": "rail_temperature_c", "offset_s": 0}]}})
    assert fig.status_code in (200, 201), fig.text
    fid = fig.json()["figure"]["id"]
    # 4. export
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "baseline"})).status_code == 200
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    names_in = set(z.namelist())
    # the same review
    reviews = json.loads(z.read("evidence/outcome_reviews.json"))
    assert reviews[-1]["verdict"] == "onset_confirmed" and reviews[-1]["reason"] == verdict["reason"]
    # the same evidence, byte for byte
    man = json.loads(z.read("MH100_EXPERIMENT_MANIFEST.json"))
    for f in man["files"]:
        assert hashlib.sha256(z.read("evidence/" + f["path"])).hexdigest() == f["sha256"]
    assert all(f"evidence/{s['id']}" in names_in for s in sp)
    # the same figure (spec and its data)
    spec = json.loads(z.read(f"run/figures/figure_{fid}.json"))
    assert spec["spec"]["title"] == "Baseline" and f"run/figures/figure_{fid}_data.csv" in names_in
    # the same eligibility the app shows, and the onset result with its outcome
    packed = json.loads(z.read("run/analysis_eligibility.json"))
    assert [(i["analysis"], i["eligible"], i["reasons"]) for i in packed["analyses"]] == \
           [(i["analysis"], i["eligible"], i["reasons"]) for i in elig["analyses"]]
    assert json.loads(z.read("run/onset.json"))["final"]["outcome"] in ("onset", "censored", "inconclusive")
    run_man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert run_man["hardware_commands_issued"] is False and run_man["analysis_eligibility"]


@pytest.mark.asyncio
async def test_missing_pressure_and_unusable_evidence_stay_visible_with_reasons(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    monkeypatch.setattr(on, "_pressure", lambda exp, ctx: {"bar_abs": None, "source": "no measured or declared pressure", "n": 0,
                                                          "verified": False, "basis": None, "reason": "no reactor pressure was recorded with this run"})
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "x"})).status_code == 200
    await save_source(client, SIM)
    empty = await co2_run(client, "empty", {"id": "cap-e"})
    for key, analysis, phrase in ((rid, "measured_subcooling", "no reactor pressure was recorded"),
                                  (rid, "planning_estimate", "no measured or declared pressure"),
                                  (empty, "onset_review", "no Raman spectra or microscope frames")):
        e = (await client.get(f"/api/portal/runs/{key}/eligibility")).json()
        item = next(i for i in e["analyses"] if i["analysis"] == analysis)
        assert not item["eligible"] and any(phrase in r for r in item["reasons"]), (key, analysis, item)
    # still listed in the run list and in the statistics' excluded list
    keys = {r["key"] for r in (await client.get("/api/portal/runs")).json()["runs"]}
    assert {rid, empty} <= keys
    st = (await client.get("/api/onset/statistics")).json()
    assert any(x["run_id"] == rid for x in st["excluded"])
