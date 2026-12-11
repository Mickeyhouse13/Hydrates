"""Study plans: validation, revisions, the plan a run keeps, and ready-to-record vs ready-for-quantitative-analysis."""
from __future__ import annotations

import pytest

from mh100_app.studies import analysis_readiness

from .test_run_control import CSV, ITEMS, SIM, create, save_source

PLAN = {
    "id": "SBA15-vs-glass", "title": "Does SBA-15 shorten CO₂ hydrate induction?",
    "research_question": "Is the induction time in SBA-15-coated capillaries shorter than in bare glass at 3 K subcooling?",
    "comparison": {"factor": "coating", "held_constant": "CO₂, 26.5 bar abs, 3 K subcooling",
                   "groups": [{"label": "bare glass", "capillary_ids": ["GL-01"]},
                              {"label": "SBA-15", "capillary_ids": ["SBA15-01"], "coating_batch": "B-2026-11"}]},
    "reuse_cycles": {"min": 1, "max": 3}, "planned_hold_min": 120,
    "time_zero": {"rule": "stability_zone_entry"},
    "outcomes": [{"name": "hydrate onset", "evidence": ["raman_spectra", "temperature_record"]}],
}


async def _caps(client):
    assert (await client.post("/api/capillaries", json={"id": "GL-01", "coating": "none"})).status_code == 200
    r = await client.post("/api/capillaries", json={"id": "SBA15-01", "coating": "SBA-15", "coating_batch": "B-2026-11"})
    assert r.status_code == 200 and r.json()["capillary"]["coating_batch"] == "B-2026-11"


def _co2(**over):
    return {"gas": "CO2", "params": {"pressure_bar": 26.5, "subcooling_k": 3}, **over}


@pytest.mark.asyncio
async def test_a_study_plan_is_validated_and_listed(client):
    r = await client.post("/api/studies", json=PLAN)
    assert r.status_code == 200, r.text
    s = r.json()["study"]
    assert s["revision"] == 1 and s["runs"] == 0 and s["runs_per_group"] == {"bare glass": 0, "SBA-15": 0}
    assert (await client.post("/api/studies", json={**PLAN, "id": "sba15-VS-glass"})).json()["code"] == "duplicate_id"
    for broken, words in [
        ({"research_question": ""}, "research question"),
        ({"comparison": {**PLAN["comparison"], "groups": []}}, "at least one comparison group"),
        ({"comparison": {**PLAN["comparison"], "factor": "colour"}}, "compared factor"),
        ({"time_zero": {"rule": "step_start"}}, "Name the protocol step"),
        ({"outcomes": [{"name": "onset", "evidence": ["smell"]}]}, "required evidence"),
        ({"planned_hold_min": 0}, "planned hold"),
        ({"reuse_cycles": {"min": 3, "max": 1}}, "Reuse cycles"),
    ]:
        bad = await client.post("/api/studies", json={**PLAN, "id": "X", **broken})
        assert bad.status_code == 422 and words in bad.json()["error"], (broken, bad.text)
    listing = (await client.get("/api/studies")).json()
    assert [x["id"] for x in listing["studies"]] == ["SBA15-vs-glass"]
    assert set(listing["evidence_kinds"]) == {"raman_spectra", "microscope_images", "temperature_record", "pressure_record"}
    assert "ISCO" in listing["evidence_kinds"]["pressure_record"]          # pump pressure is never reactor pressure


@pytest.mark.asyncio
async def test_a_run_keeps_the_plan_it_was_created_under(client):
    await save_source(client, SIM)
    await _caps(client)
    await client.post("/api/studies", json=PLAN)
    bad = await create(client, "k0", **_co2(capillary={"registry_id": "GL-01"}, study={"id": "SBA15-vs-glass", "group": "PTFE"}))
    assert bad.status_code == 422 and bad.json()["code"] == "study_invalid"
    r = await create(client, "k1", **_co2(capillary={"registry_id": "GL-01"}, study={"id": "SBA15-vs-glass", "group": "bare glass"}))
    assert r.status_code == 200, r.text
    run = r.json()["run"]
    assert run["meta"]["study"]["revision"] == 1 and run["meta"]["study"]["group"] == "bare glass"
    assert run["meta"]["study"]["plan"]["planned_hold_min"] == 120
    # a new revision of the plan changes later runs, never this one; a group in use cannot be dropped
    edited = await client.put("/api/studies/SBA15-vs-glass", json={**PLAN, "planned_hold_min": 180})
    assert edited.json()["study"]["revision"] == 2 and edited.json()["study"]["runs_per_group"]["bare glass"] == 1
    drop = await client.put("/api/studies/SBA15-vs-glass", json={**PLAN, "comparison": {**PLAN["comparison"], "groups": PLAN["comparison"]["groups"][1:]}})
    assert drop.status_code == 409 and drop.json()["code"] == "group_in_use"
    again = (await client.get(f"/api/lab-runs/{run['run_id']}")).json()["run"]
    assert again["meta"]["study"]["plan"]["planned_hold_min"] == 120 and again["meta"]["study"]["revision"] == 1
    # a closed study takes no new runs
    await client.post("/api/studies/SBA15-vs-glass/close", json={})
    shut = await create(client, "k2", **_co2(capillary={"registry_id": "GL-01"}, study={"id": "SBA15-vs-glass", "group": "bare glass"}))
    assert shut.status_code == 422 and "closed" in shut.json()["error"]


@pytest.mark.asyncio
async def test_ready_to_record_is_not_ready_for_analysis(client):
    await save_source(client, SIM)
    await _caps(client)
    await client.post("/api/studies", json=PLAN)
    explore = (await create(client, "k-x", **_co2())).json()["run"]["run_id"]
    rd = (await client.get(f"/api/lab-runs/{explore}/readiness")).json()
    assert rd["record"]["ready"] is False and "checklist" in rd["record"]["reason"]
    assert rd["analysis"]["ready"] is False and rd["analysis"]["items"][0]["reason"].startswith("Exploratory run")

    rid = (await create(client, "k-s", **_co2(capillary={"registry_id": "GL-01"},
                                              study={"id": "SBA15-vs-glass", "group": "bare glass"}))).json()["run"]["run_id"]
    for it in ITEMS:
        await client.post(f"/api/lab-runs/{rid}/checklist", json={"item": it, "confirmed": True})
    rd = (await client.get(f"/api/lab-runs/{rid}/readiness")).json()
    assert rd["record"]["ready"] is True                                   # it can be recorded...
    a = rd["analysis"]
    state = {i["id"]: i["state"] for i in a["items"]}
    assert a["ready"] is False and state["measured"] == "missing"          # ...but simulated data never enters a comparison
    assert state["capillary"] == state["cycle"] == state["time_zero"] == "ok"
    assert state["hold"] == "pending" and state["evidence:hydrate onset:raman_spectra"] == "pending"
    assert a["study"] == {"id": "SBA15-vs-glass", "revision": 1, "group": "bare glass", "title": PLAN["title"]}


@pytest.mark.asyncio
async def test_an_imported_run_is_judged_against_what_it_recorded(client):
    await save_source(client, CSV)
    await _caps(client)
    await client.post("/api/studies", json={**PLAN, "planned_hold_min": 0.001})
    # the SBA-15 group needs SBA15-01 from batch B-2026-11; GL-01 is the wrong capillary for it
    wrong = (await create(client, "k-w", **_co2(capillary={"registry_id": "GL-01"},
                                                study={"id": "SBA15-vs-glass", "group": "SBA-15"}))).json()["run"]["run_id"]
    items = {i["id"]: i for i in (await client.get(f"/api/lab-runs/{wrong}/readiness")).json()["analysis"]["items"]}
    assert items["capillary"]["state"] == "missing" and "SBA15-01" in items["capillary"]["reason"]
    assert items["measured"]["state"] == "ok"

    rid = (await create(client, "k-r", **_co2(capillary={"registry_id": "SBA15-01"},
                                              study={"id": "SBA15-vs-glass", "group": "SBA-15"}))).json()["run"]["run_id"]
    for it in ITEMS:
        await client.post(f"/api/lab-runs/{rid}/checklist", json={"item": it, "confirmed": True})
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={})).status_code == 200
    a = (await client.get(f"/api/lab-runs/{rid}/readiness")).json()["analysis"]
    items = {i["id"]: i for i in a["items"]}
    assert items["coating_batch"]["state"] == "ok"
    assert items["evidence:hydrate onset:temperature_record"]["state"] == "ok"   # the file's temperature column
    raman = items["evidence:hydrate onset:raman_spectra"]
    assert raman["state"] == "missing" and "None was recorded" in raman["reason"]
    assert a["ready"] is False


def test_step_time_zero_needs_the_step_and_ungassed_runs_have_no_stability_zone():
    plan = {**{k: PLAN[k] for k in ("title", "research_question", "comparison", "reuse_cycles", "planned_hold_min", "outcomes")},
            "time_zero": {"rule": "step_start", "step_id": "b3_stabilize"}}
    ctx = {"status": "running", "started_utc": "2026-12-11T10:00:00+00:00", "source_mode": "LAB_CONTROLLER",
           "meta": {"capillary": {"registry_id": "GL-01", "cycle": 4}, "study": {"id": "S", "revision": 1, "group": "bare glass", "plan": plan}},
           "template_snapshot": {"template": {"id": "B"}, "steps": [{"id": "b1_prime"}, {"id": "b2_flow"}, {"id": "b3_stabilize"}]}}
    items = {i["id"]: i for i in analysis_readiness(ctx, events=[])["items"]}
    assert items["time_zero"]["state"] == "pending"
    assert items["cycle"]["state"] == "missing" and "use 4" in items["cycle"]["reason"]
    reached = [{"kind": "step_changed", "step_index": 2}]
    assert {i["id"]: i for i in analysis_readiness(ctx, events=reached)["items"]}["time_zero"]["state"] == "ok"
    ctx["template_snapshot"]["steps"] = [{"id": "c1_pressure"}]
    assert {i["id"]: i for i in analysis_readiness(ctx, events=[])["items"]}["time_zero"]["state"] == "missing"
    ctx["meta"]["study"]["plan"] = {**plan, "time_zero": {"rule": "stability_zone_entry"}}
    ctx["meta"]["gas_assumed"] = True
    assert "assumed" in {i["id"]: i for i in analysis_readiness(ctx, events=[])["items"]}["time_zero"]["reason"]


def test_lab_controller_readings_count_only_when_valid_and_pump_pressure_is_not_reactor_pressure():
    from mh100_app.studies import recorded
    tele = {"available": True, "samples": [
        {"t_run_s": 0.0, "channels": {"te_control_temp_c": {"value": -2.0, "quality": "ok"},
                                      "isco_co2_pressure_bar": {"value": 26.5, "quality": "ok"}}},
        {"t_run_s": 1.0, "channels": {"te_control_temp_c": {"value": -2.1, "quality": "stale"},
                                      "p_up_bar": {"value": None, "quality": "missing"}}},
    ]}
    ctx = {"source_mode": "LAB_CONTROLLER", "started_utc": "2026-12-11T10:00:00+00:00", "ended_utc": "2026-12-11T12:30:00+00:00",
           "paused_total_s": 600, "status": "ended",
           "meta": {"capillary": {"registry_id": "GL-01", "cycle": 1},
                    "study": {"id": "S", "revision": 1, "group": "bare glass",
                              "plan": {**{k: PLAN[k] for k in ("title", "research_question", "comparison", "reuse_cycles", "time_zero")},
                                       "planned_hold_min": 120,
                                       "outcomes": [{"name": "onset", "evidence": ["temperature_record", "pressure_record"]}]}}},
           "template_snapshot": {"template": {"id": "B"}, "steps": []}}
    rec = recorded(tele, ctx)
    assert rec == {"valid": {"te_control_temp_c": 1, "isco_co2_pressure_bar": 1}, "duration_s": 8400.0}
    items = {i["id"]: i for i in analysis_readiness(ctx, events=[], telemetry=rec)["items"]}
    assert items["hold"]["state"] == "ok"                                  # 150 min recorded, 10 min paused, 120 planned
    assert items["evidence:onset:temperature_record"]["state"] == "ok"
    assert items["evidence:onset:pressure_record"]["state"] == "missing"   # ISCO pump pressure is not reactor pressure
