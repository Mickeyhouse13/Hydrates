"""API tests for the Experimental Protocol Explorer (backend/mh100_app/protocol_api.py)."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_list_templates(client):
    r = await client.get("/api/protocols/templates")
    assert r.status_code == 200
    ids = {t["id"] for t in r.json()["templates"]}
    assert ids == {"A", "B", "C", "D"}


@pytest.mark.asyncio
async def test_preview_template_worked_example(client):
    r = await client.get("/api/protocols/templates/A", params={"pressure_bar": 60.8, "subcooling_k": 3.0})
    assert r.status_code == 200
    body = r.json()
    dissociate = next(s for s in body["steps"] if s["id"] == "a5_dissociate")
    growth = next(s for s in body["steps"] if s["id"] == "a6_growth")
    assert dissociate["target"]["t_c"] == pytest.approx(9.20, abs=0.01)
    assert growth["target"]["t_c"] == pytest.approx(5.20, abs=0.01)


@pytest.mark.asyncio
async def test_preview_template_rejects_non_table_pressure(client):
    r = await client.get("/api/protocols/templates/A", params={"pressure_bar": 55.0})
    assert r.status_code == 400
    assert "error" in r.json()


@pytest.mark.asyncio
async def test_chen_pressures(client):
    r = await client.get("/api/protocols/pressures/chen2017")
    assert r.json()["pressures_bar"] == [30.0, 39.6, 49.5, 60.8, 71.5, 80.9]


@pytest.mark.asyncio
async def test_comparison_endpoint(client):
    r = await client.get("/api/protocols/comparison", params={"pressure_bar": 60.8, "subcooling_k": 3.0})
    assert r.status_code == 200
    rows = r.json()["rows"]
    assert any(row["dimension"] == "Flow regime" for row in rows)


@pytest.mark.asyncio
async def test_run_full_lifecycle(client):
    # create
    r = await client.post("/api/protocols/runs", json={
        "template_id": "B", "pressure_bar": 50.0, "subcooling_k": 3.0, "experiment_id": "exp-xyz",
    })
    assert r.status_code == 200
    run = r.json()["run"]
    run_id = run["run_id"]
    assert run["status"] == "not_started"
    assert run["experiment_id"] == "exp-xyz"

    # start
    r = await client.post(f"/api/protocols/runs/{run_id}/start")
    assert r.status_code == 200
    run = r.json()["run"]
    assert run["status"] == "running"
    assert run["steps"][0]["status"] == "active"

    # cannot advance without evidence
    r = await client.post(f"/api/protocols/runs/{run_id}/next")
    assert r.status_code == 400

    # attach evidence
    step0 = run["template"]
    r = await client.post(f"/api/protocols/runs/{run_id}/evidence", json={
        "evidence_key": "pressure_stable", "payload": {"p_up_bar": 50.0},
    })
    assert r.status_code == 200

    # cannot confirm without operator_confirmed=True
    r = await client.post(f"/api/protocols/runs/{run_id}/confirm", json={"operator_confirmed": False})
    assert r.status_code == 400

    # confirm properly
    r = await client.post(f"/api/protocols/runs/{run_id}/confirm", json={
        "operator_confirmed": True, "notes": "pressure settled at 50.0 bar abs",
    })
    assert r.status_code == 200
    assert r.json()["run"]["steps"][0]["status"] == "completed"

    # advance
    r = await client.post(f"/api/protocols/runs/{run_id}/next")
    assert r.status_code == 200
    assert r.json()["run"]["current_index"] == 1

    # go back to inspect step 0, evidence preserved
    r = await client.post(f"/api/protocols/runs/{run_id}/previous")
    assert r.status_code == 200
    run = r.json()["run"]
    assert run["current_index"] == 0
    assert run["steps"][0]["status"] == "completed"
    assert run["steps"][0]["evidence"]["pressure_stable"] == {"p_up_bar": 50.0}

    # pause / resume
    r = await client.post(f"/api/protocols/runs/{run_id}/pause")
    assert r.json()["run"]["status"] == "paused"
    r = await client.post(f"/api/protocols/runs/{run_id}/next")
    assert r.status_code == 400  # blocked while paused
    r = await client.post(f"/api/protocols/runs/{run_id}/resume")
    assert r.json()["run"]["status"] == "running"

    # skip a step by reason
    r = await client.post(f"/api/protocols/runs/{run_id}/goto", params={"index": 1})
    assert r.status_code == 200
    r = await client.post(f"/api/protocols/runs/{run_id}/skip", json={"reason": "flow already characterized today"})
    assert r.status_code == 200
    assert r.json()["run"]["steps"][1]["status"] == "skipped"

    # add a note
    r = await client.post(f"/api/protocols/runs/{run_id}/note", json={"note": "ambient temp high today", "step_index": 1})
    assert r.status_code == 200
    assert "ambient temp high today" in r.json()["run"]["steps"][1]["notes"]

    # end the run
    r = await client.post(f"/api/protocols/runs/{run_id}/end", json={"final_notes": "paused for the day"})
    assert r.status_code == 200
    assert r.json()["run"]["status"] == "ended"

    # list and get
    r = await client.get("/api/protocols/runs")
    assert any(rr["id"] == run_id for rr in r.json()["runs"])
    r = await client.get(f"/api/protocols/runs/{run_id}")
    assert r.json()["run"]["run_id"] == run_id

    # export
    r = await client.get(f"/api/protocols/runs/{run_id}/export/json")
    assert r.status_code == 200
    assert r.json()["run_id"] == run_id

    # delete
    r = await client.delete(f"/api/protocols/runs/{run_id}")
    assert r.status_code == 200
    r = await client.get(f"/api/protocols/runs/{run_id}")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_create_run_rejects_bad_template(client):
    r = await client.post("/api/protocols/runs", json={"template_id": "Z"})
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_create_run_rejects_non_table_pressure_for_protocol_a(client):
    r = await client.post("/api/protocols/runs", json={"template_id": "A", "pressure_bar": 55.0})
    assert r.status_code == 400
