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


async def _figure(client, rid, request_id):
    """A figure of the run's rail temperature, once the simulated run has recorded samples (on a fast machine it may not have yet)."""
    import asyncio
    for _ in range(100):
        r = await client.post(f"/api/portal/runs/{rid}/figures", json={"request_id": request_id, "spec": {
            "title": "Baseline", "series": [{"run": rid, "field": "rail_temperature_c", "offset_s": 0}]}})
        if r.status_code != 409:
            return r
        await asyncio.sleep(0.1)
    return r


@pytest.mark.asyncio
async def test_baseline_run_record_review_eligibility_export(client, watch, monkeypatch):
    # 1. record a baseline run with Raman evidence (verified absolute reactor pressure stood in for the lab's)
    rid = await _run_with_spectra(client, watch, monkeypatch)
    # 2. review its evidence in Run Review
    sp = (await client.get(f"/api/run-review/runs/{rid}")).json()["spectra"]
    verdict = {"outcome": "hydrate onset", "verdict": "onset_confirmed", "reason": "3150 band rises at site A and stays",
               "links": [{"kind": "spectrum", "id": sp[5]["id"]}], "onset_observation": sp[5]["id"],
               "last_negative_observation": sp[4]["id"], "detection": "raman", "confidence": "high", "method": "O-H band ratio"}
    assert (await client.post(f"/api/run-review/runs/{rid}/outcomes", json=verdict)).status_code == 200
    # 3. exactly which analyses it qualifies for
    elig = (await client.get(f"/api/portal/runs/{rid}/eligibility")).json()
    names = {i["analysis"] for i in elig["analyses"]}
    assert names == {"detectable_onset", "front_propagation_rate", "measured_subcooling", "induction_statistics", "planning_estimate"}
    parts = [set(elig["eligible"]), set(elig["not_eligible"]), set(elig["needs_review"])]
    assert set().union(*parts) == names and sum(map(len, parts)) == len(names)
    assert {"detectable_onset", "measured_subcooling", "induction_statistics"} <= set(elig["eligible"])
    assert all(i["reasons"] and all(r["code"] and r["text"] for r in i["reasons"]) for i in elig["analyses"] if not i["eligible"])
    # a figure of the run
    fig = await _figure(client, rid, "acc-1")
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
                                  (empty, "detectable_onset", "no Raman spectra or microscope frames")):
        e = (await client.get(f"/api/portal/runs/{key}/eligibility")).json()
        item = next(i for i in e["analyses"] if i["analysis"] == analysis)
        assert not item["eligible"] and any(phrase in r["text"] for r in item["reasons"]), (key, analysis, item)
    # still listed in the run list and in the statistics' excluded list
    keys = {r["key"] for r in (await client.get("/api/portal/runs")).json()["runs"]}
    assert {rid, empty} <= keys
    st = (await client.get("/api/onset/statistics")).json()
    assert any(x["run_id"] == rid for x in st["excluded"])


@pytest.mark.asyncio
async def test_exported_run_reopens_elsewhere_with_the_same_review_evidence_figure_and_eligibility(client, watch, monkeypatch, tmp_path):
    from mh100_app import package_reopen as pr
    from mh100_app import portal_api as pa
    rid = await _run_with_spectra(client, watch, monkeypatch)
    sp = (await client.get(f"/api/run-review/runs/{rid}")).json()["spectra"]
    verdict = {"outcome": "hydrate onset", "verdict": "no_onset", "reason": "frost obscured the view after this spectrum",
               "links": [{"kind": "spectrum", "id": sp[3]["id"]}], "last_usable_observation": sp[3]["id"],
               "confirm_no_onset": True}
    r = await client.post(f"/api/run-review/runs/{rid}/outcomes", json=verdict)
    assert r.status_code == 200, r.text
    fig = (await _figure(client, rid, "re-1")).json()["figure"]
    live_elig = (await client.get(f"/api/portal/runs/{rid}/eligibility")).json()
    live_onset = (await client.get(f"/api/onset/runs/{rid}")).json()
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "baseline"})).status_code == 200
    package = (await client.get(f"/api/portal/runs/{rid}/package")).content
    z = zipfile.ZipFile(io.BytesIO(package))

    # "another computer": its own folder for reopened packages, and no access to the original lab record at all
    monkeypatch.setattr(pr, "_home", lambda: tmp_path / "home" / "reopened_packages")
    def no_lab_record(*a, **k):
        raise AssertionError("a reopened package must not read the original lab record")
    monkeypatch.setattr(pa, "_resolve", no_lab_record)
    monkeypatch.setattr(pa, "_evidence", no_lab_record)
    up = await client.post("/api/packages/reopen?filename=run.zip", content=package, headers={"content-type": "application/zip"})
    assert up.status_code == 201, up.text
    p = up.json()["package"]
    assert p["read_only"] and p["integrity"]["status"] == "verified" and p["integrity"]["evidence_files_checked"] > 0
    assert p["run"]["run_id"] == rid
    # same review
    assert p["review"]["verdicts"][-1]["verdict"] == "no_onset" and p["review"]["verdicts"][-1]["reason"] == verdict["reason"]
    assert p["onset"]["final"]["outcome"] == live_onset["final"]["outcome"]
    # same evidence, byte for byte, served from the package
    for s in sp:
        got = await client.get(f"/api/packages/{p['id']}/file", params={"path": "evidence/" + s["id"]})
        assert got.status_code == 200 and got.content == z.read("evidence/" + s["id"])
    assert {e["path"] for e in p["evidence"]} >= {"evidence/" + s["id"] for s in sp}
    # same figure: its spec and the very data file that was exported
    f = next(x for x in p["figures"] if x["id"] == fig["id"])
    assert f["title"] == "Baseline" and f["data_sha256"] == hashlib.sha256(z.read(f"run/figures/figure_{fig['id']}_data.csv")).hexdigest()
    # same eligibility
    assert [(i["analysis"], i["eligible"], i["reasons"]) for i in p["eligibility"]["analyses"]] == \
           [(i["analysis"], i["eligible"], i["reasons"]) for i in live_elig["analyses"]]
    # listed, reopened once (the same package again is the same copy), and never added to this computer's run list
    again = await client.post("/api/packages/reopen", content=package)
    assert again.status_code == 200 and again.json()["duplicate"] and again.json()["package"]["id"] == p["id"]
    assert [x["id"] for x in (await client.get("/api/packages")).json()["packages"]] == [p["id"]]
    assert (await client.get(f"/api/packages/{p['id']}/file", params={"path": "../reopened.json"})).status_code == 404

    # a package that was changed after export is refused, and names what changed
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as out:
        for info in z.infolist():
            data = z.read(info.filename)
            out.writestr(info.filename, data + b"0" if info.filename == "evidence/" + sp[0]["id"] else data)
    bad = await client.post("/api/packages/reopen", content=buf.getvalue())
    assert bad.status_code == 422 and bad.json()["code"] == "integrity_failed" and sp[0]["id"] in bad.json()["error"]
    assert (await client.post("/api/packages/reopen", content=b"not a zip")).json()["code"] == "not_a_zip"
