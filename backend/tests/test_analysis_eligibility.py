"""Analysis eligibility: which analyses a run qualifies for, with the reason for each it does not. Runs are never dropped silently."""
from __future__ import annotations

import io
import json
import zipfile

import pytest

from mh100_app import onset as on

from .test_onset import co2_run, watch  # noqa: F401  (watch is a fixture)
from .test_run_review import _run_with_spectra
from .test_run_control import SIM, save_source

DECLARED = {"bar_abs": 26.5, "source": "declared in the run's template (not measured): planning estimate only", "n": 0,
            "verified": False, "basis": "declared", "reason": "no reactor pressure was recorded with this run"}


def by(e):
    return {i["analysis"]: i for i in e["analyses"]}


@pytest.mark.asyncio
async def test_a_reviewed_baseline_run_qualifies_and_says_so(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)                     # verified pressure stood in for the lab's
    e = (await client.get(f"/api/portal/runs/{rid}/eligibility")).json()
    a = by(e)
    assert a["onset_review"]["eligible"] and a["measured_subcooling"]["eligible"] and a["pressure_comparison"]["eligible"]
    assert a["measured_subcooling"]["pressure"]["verified"] is True and a["measured_subcooling"]["temperature_basis"]
    assert not a["induction_statistics"]["eligible"] and a["induction_statistics"]["reasons"][0] == "not reviewed in Run Review"
    assert not a["front_propagation_rate"]["eligible"] and "at least 3" in a["front_propagation_rate"]["reasons"][0]
    sp = (await client.get(f"/api/run-review/runs/{rid}")).json()["spectra"]
    r = await client.post(f"/api/run-review/runs/{rid}/outcomes", json={
        "outcome": "hydrate onset", "verdict": "onset_confirmed", "reason": "3150 band rises and stays",
        "links": [{"kind": "spectrum", "id": sp[5]["id"]}], "onset_observation": sp[5]["id"]})
    assert r.status_code == 200, r.text
    a = by((await client.get(f"/api/portal/runs/{rid}/eligibility")).json())
    if a["induction_statistics"]["eligible"]:
        assert a["induction_statistics"]["verdict"]["verdict"] == "onset_confirmed"
    else:                                                                          # the simulator's temperature may not reach T_eq
        assert a["induction_statistics"]["reasons"] == ["the run never entered the hydrate stability zone, or its temperature is unknown"]
    # an inconclusive verdict keeps the run out of the statistics, with the reviewer's reason
    await client.post(f"/api/run-review/runs/{rid}/outcomes", json={
        "outcome": "hydrate onset", "verdict": "inconclusive", "reason": "frost on the window after 10:20",
        "links": [{"kind": "spectrum", "id": sp[3]["id"]}]})
    a = by((await client.get(f"/api/portal/runs/{rid}/eligibility")).json())
    assert not a["induction_statistics"]["eligible"] and "frost on the window" in a["induction_statistics"]["reasons"][0]


@pytest.mark.asyncio
async def test_missing_reactor_pressure_keeps_the_run_visible_with_the_reason(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    monkeypatch.setattr(on, "_pressure", lambda exp, ctx: DECLARED)
    e = (await client.get(f"/api/portal/runs/{rid}/eligibility")).json()
    a = by(e)
    assert a["onset_review"]["eligible"]                                           # an onset can still be reviewed
    assert a["planning_estimate"]["eligible"] and a["planning_estimate"]["basis"] == "declared"
    for k in ("measured_subcooling", "pressure_comparison", "induction_statistics"):
        assert not a[k]["eligible"] and any("not verified absolute reactor pressure" in r for r in a[k]["reasons"]), k
    o = (await client.get(f"/api/onset/runs/{rid}")).json()
    assert o["conditions"]["measured"] is False and "subcooling_k" not in o["final"]
    assert o["final"].get("planning_estimate", {}).get("pressure_source", DECLARED["source"]) == DECLARED["source"]
    # the onset comparison and statistics still list it, as excluded with the reason
    st = (await client.get("/api/onset/statistics")).json()
    assert any(x["run_id"] == rid and x["reason"].startswith("measured subcooling unavailable") for x in st["excluded"])


@pytest.mark.asyncio
async def test_a_run_without_usable_evidence_says_why_and_the_package_carries_eligibility(client, watch, monkeypatch):
    await save_source(client, SIM)
    rid = await co2_run(client, "bare", {"id": "cap-9"})
    a = by((await client.get(f"/api/portal/runs/{rid}/eligibility")).json())
    assert not a["onset_review"]["eligible"] and a["onset_review"]["reasons"] == ["no Raman spectra or microscope frames are saved with this run"]
    assert (await client.get("/api/portal/runs/none-such/eligibility")).status_code == 404
    await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "x"})
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    elig = json.loads(z.read("run/analysis_eligibility.json"))
    assert elig["run_id"] == rid and "onset_review" in elig["not_eligible"]
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert {i["analysis"] for i in man["analysis_eligibility"]} >= {"onset_review", "measured_subcooling", "induction_statistics"}
