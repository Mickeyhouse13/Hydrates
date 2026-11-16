"""Experiment CRUD and storage tests."""
from __future__ import annotations

import pytest

from mh100_app.models import ExperimentCreate, Mode


@pytest.mark.asyncio
async def test_experiment_lifecycle(client, storage):
    # create
    r = await client.post("/api/experiments", json={
        "title": "Test run 001",
        "notes": "Integration test",
        "operator": "pytest",
    })
    assert r.status_code == 200
    exp = r.json()["experiment"]
    eid = exp["id"]
    assert exp["title"] == "Test run 001"
    assert exp["mode"] == "SIMULATION"
    assert exp["status"] == "created"

    # list
    r = await client.get("/api/experiments")
    assert any(e["id"] == eid for e in r.json()["experiments"])

    # get
    r = await client.get(f"/api/experiments/{eid}")
    assert r.json()["experiment"]["id"] == eid

    # start
    r = await client.post(f"/api/experiments/{eid}/start")
    assert r.status_code == 200
    assert r.json()["started"] == eid

    # add event
    r = await client.post(f"/api/experiments/{eid}/event", params={
        "label": "test_marker", "detail": "unit test event",
    })
    assert r.status_code == 200
    assert r.json()["event"]["label"] == "test_marker"

    # stop
    r = await client.post(f"/api/experiments/{eid}/stop")
    assert r.status_code == 200

    # export json
    r = await client.get(f"/api/experiments/{eid}/export/json")
    assert r.status_code == 200
    assert r.json()["id"] == eid

    # delete
    r = await client.delete(f"/api/experiments/{eid}")
    assert r.status_code == 200

    r = await client.get(f"/api/experiments/{eid}")
    assert r.status_code == 404


def test_storage_roundtrip(storage):
    exp = storage.create_experiment(
        ExperimentCreate(title="Roundtrip", operator="test"), Mode.SIMULATION
    )
    assert exp.id
    assert storage.get_experiment(exp.id).title == "Roundtrip"
    storage.append_telemetry(exp.id, {"t_s": 0.0, "values": {"p_up_bar": {"value": 50.0}}})
    files = storage.experiment_files(exp.id)
    assert any("telemetry.csv" in str(f) for f in files)
    j = storage.export_json(exp.id)
    assert len(j["telemetry"]) == 1
