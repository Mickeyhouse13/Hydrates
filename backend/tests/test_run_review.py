"""Run Review: one time axis across telemetry, spectra, frames and events, and reviewed outcome verdicts with evidence."""
from __future__ import annotations

import time

import pytest

from mh100_app import labspec_watch as lw
from mh100_app import onset as on
from mh100_app import raman_peaks as rp
from mh100_app.run_review import status_of

from .co2_baseline import cold, measured
from .test_onset import co2_run, drop, save_all, watch  # noqa: F401  (watch is a fixture)
from .test_run_control import SIM, create, save_source
from .test_studies import PLAN


async def _run_with_spectra(client, watch, monkeypatch):
    monkeypatch.setattr(on, "_pressure", measured())          # the deterministic CO₂ baseline: known pressure and temperature
    monkeypatch.setattr(rp, "_temperature_series", cold)
    await save_source(client, SIM)
    rid = await co2_run(client, "k1", {"id": "cap-1"})
    await client.post("/api/labspec/config", json={"folder": str(watch), "units_cm1_confirmed": True})
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 600})
    drop(watch, "Site A", [0, 0, 0, 0, 0, 2500, 2700, 2900])
    await save_all()
    return rid


@pytest.mark.asyncio
async def test_one_axis_for_telemetry_spectra_and_events_with_the_automatic_onset_as_a_suggestion(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    b = (await client.get(f"/api/run-review/runs/{rid}")).json()
    assert b["run_id"] == rid and b["study"] is None and b["review_status"] == "not_reviewed"
    assert [o["name"] for o in b["outcomes"]] == ["hydrate onset"]                  # exploratory: the default outcome
    assert len(b["spectra"]) == 8 and all(s["t"] is not None and s["utc"] for s in b["spectra"])
    assert [s["t"] for s in b["spectra"]] == sorted(s["t"] for s in b["spectra"])
    assert any(e["kind"] == "started" for e in b["events"])
    ax = b["axis"]
    assert ax["from_t"] <= min(s["t"] for s in b["spectra"]) and ax["to_t"] >= max(s["t"] for s in b["spectra"])
    assert b["automatic"]["available"] and b["automatic"]["found"] and b["automatic"]["evidence_id"] == b["spectra"][5]["id"]
    assert set(b["verdicts"]) == {"onset_confirmed", "no_onset", "inconclusive", "invalid"}
    # the simulator may not have sent a sample yet: then the series says why instead of naming a channel
    ser = b["series"]
    assert (ser["temperature"]["label"] if ser["available"] else ser["reason"]) and ser["pressure"]["unit"] == "bar"


@pytest.mark.asyncio
async def test_verdicts_need_a_reason_evidence_links_and_the_observation_that_places_them(client, watch, monkeypatch):
    rid = await _run_with_spectra(client, watch, monkeypatch)
    b = (await client.get(f"/api/run-review/runs/{rid}")).json()
    sp = b["spectra"]
    url = f"/api/run-review/runs/{rid}/outcomes"
    base = {"outcome": "hydrate onset", "verdict": "onset_confirmed", "reason": "3150 band rises and stays",
            "links": [{"kind": "spectrum", "id": sp[5]["id"]}], "onset_observation": sp[5]["id"],
            "last_negative_observation": sp[4]["id"], "detection": "raman", "confidence": "high", "method": "O-H band ratio"}
    for broken, code in [({"outcome": "plugging"}, "unknown_outcome"), ({"verdict": "maybe"}, "invalid_verdict"),
                         ({"reason": "  "}, "reason_required"), ({"links": []}, "links_required"),
                         ({"links": [{"kind": "spectrum", "id": "raman/nope.csv"}]}, "invalid_link"),
                         ({"links": [{"kind": "moment"}]}, "invalid_link"),
                         ({"onset_observation": None}, "onset_observation_required"),
                         ({"detection": None}, "detection_required"), ({"confidence": "sure"}, "confidence_required"),
                         ({"method": " "}, "method_required"),
                         ({"last_negative_observation": sp[6]["id"]}, "negative_after_positive")]:
        r = await client.post(url, json={**base, **broken})
        assert r.status_code == 422 and r.json()["code"] == code, (broken, r.text)

    ok = (await client.post(url, json={**base, "links": base["links"] + [{"kind": "moment", "t": sp[5]["t"], "label": "cold block"}]})).json()
    cur = ok["outcomes"][0]["current"]
    assert cur["verdict"] == "onset_confirmed" and "actor" in cur and cur["utc"]
    assert cur["onset_observation"]["id"] == sp[5]["id"]
    assert cur["bracket"]["from_t"] == sp[4]["t"] and cur["bracket"]["to_t"] == sp[5]["t"]   # interval-censored
    assert cur["bracket"]["lower_bound"] == "last usable negative observation" and cur["detection"] == "raman"
    assert {"kind": "spectrum", "id": sp[4]["id"]} in cur["links"] and cur["rule_version"] == 2 and cur["revision"] == 1
    assert cur["links"][1]["utc"] and ok["review_status"] == "reviewed"

    # a later verdict supersedes it; both stay in the history
    later = (await client.post(url, json={"outcome": "hydrate onset", "verdict": "no_onset", "reason": "the change was ice",
                                          "links": [{"kind": "spectrum", "id": sp[7]["id"]}],
                                          "last_usable_observation": sp[7]["id"], "confirm_no_onset": True})).json()
    o = later["outcomes"][0]
    assert o["current"]["verdict"] == "no_onset" and o["current"]["censored_at"]["t"] == sp[7]["t"]
    assert [h["verdict"] for h in o["history"]] == ["onset_confirmed", "no_onset"]
    # the automatic result is untouched by reviews
    assert later["automatic"]["found"] and (await client.get(f"/api/onset/runs/{rid}")).json()["final"]["source"] == "automatic"

    assert [h["revision"] for h in o["history"]] == [1, 2] and o["current"]["censored_at"]["evidence"]["id"] == sp[7]["id"]
    noconf = await client.post(url, json={"outcome": "hydrate onset", "verdict": "no_onset", "reason": "x", "links": [{"kind": "spectrum", "id": sp[7]["id"]}],
                                          "last_usable_observation": sp[7]["id"]})
    assert noconf.status_code == 422 and noconf.json()["code"] == "confirmation_required"
    ev_link = [{"kind": "event", "id": next(e["id"] for e in b["events"])}]
    nocat = await client.post(url, json={"outcome": "hydrate onset", "verdict": "inconclusive", "reason": "gap", "links": ev_link})
    assert nocat.json()["code"] == "category_required"
    inc = (await client.post(url, json={"outcome": "hydrate onset", "verdict": "inconclusive", "reason": "gap across the window",
                                        "category": "timing_uncertain", "links": ev_link})).json()
    assert inc["outcomes"][0]["current"]["verdict"] == "inconclusive"


@pytest.mark.asyncio
async def test_study_outcomes_and_the_portal_filters(client, watch, monkeypatch):
    await save_source(client, SIM)
    await client.post("/api/capillaries", json={"id": "GL-01", "coating": "none"})
    await client.post("/api/studies", json={**PLAN, "outcomes": [
        {"name": "hydrate onset", "evidence": ["raman_spectra"]}, {"name": "plugging", "evidence": ["pressure_record"]}]})
    sid = (await create(client, "k-s", gas="CO2", params={"pressure_bar": 26.5, "subcooling_k": 3}, capillary={"registry_id": "GL-01"},
                        study={"id": "SBA15-vs-glass", "group": "bare glass"})).json()["run"]["run_id"]
    xid = (await create(client, "k-x", gas="CO2", params={"pressure_bar": 26.5, "subcooling_k": 3})).json()["run"]["run_id"]
    b = (await client.get(f"/api/run-review/runs/{sid}")).json()
    assert [o["name"] for o in b["outcomes"]] == ["hydrate onset", "plugging"] and b["study"]["group"] == "bare glass"
    ev = next(e["id"] for e in b["events"])
    r = await client.post(f"/api/run-review/runs/{sid}/outcomes", json={"outcome": "plugging", "verdict": "invalid",
                                                                         "reason": "reactor pressure is not connected", "affects": ["measured_subcooling"],
                                                                         "links": [{"kind": "event", "id": ev}]})
    assert r.json()["review_status"] == "partly_reviewed"

    rows = lambda **q: client.get("/api/portal/runs", params=q)
    assert [x["key"] for x in (await rows(study="SBA15-vs-glass")).json()["runs"]] == [sid]
    assert [x["key"] for x in (await rows(study="none")).json()["runs"]] == [xid]
    assert [x["key"] for x in (await rows(review="partly_reviewed")).json()["runs"]] == [sid]
    row = next(x for x in (await rows()).json()["runs"] if x["key"] == sid)
    assert row["study"] == {"id": "SBA15-vs-glass", "group": "bare glass"} and row["review_status"] == "partly_reviewed"
    assert (await client.get("/api/run-review/runs/none-such")).status_code == 404


def test_review_status_counts_only_the_runs_outcomes_and_flags_legacy_records():
    outs = [{"name": "a"}, {"name": "b"}]
    v = lambda o, **k: {"outcome": o, "verdict": "inconclusive", "rule_version": 2, "category": "other", **k}
    assert status_of(outs, []) == "not_reviewed"
    assert status_of(outs, [v("a"), v("zzz")]) == "partly_reviewed"
    assert status_of(outs, [v("a"), v("b")]) == "reviewed"
    assert status_of(outs, [v("a"), {"outcome": "b", "verdict": "candidate_rejected", "rule_version": 2}]) == "partly_reviewed"
    assert status_of(outs, [v("a"), {"outcome": "b", "verdict": "no_onset"}]) == "needs_review"      # rule 1: no explicit confirmation
