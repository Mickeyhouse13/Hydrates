"""Full SIMULATION experiment through the actual API and telemetry recording loop."""
from __future__ import annotations

import asyncio
import csv
import json
import pytest

@pytest.mark.asyncio
async def test_simulation_recording_roundtrip_api_to_disk_and_export(client, storage):
    created = await client.post("/api/experiments", json={"title":"E2E simulated run","operator":"CI"})
    assert created.status_code == 200
    eid = created.json()["experiment"]["id"]

    assert (await client.post(f"/api/experiments/{eid}/start")).status_code == 200
    assert (await client.post(f"/api/experiments/{eid}/start")).status_code == 409
    assert (await client.delete(f"/api/experiments/{eid}")).status_code == 409

    await asyncio.sleep(0.40)
    assert (await client.post(f"/api/experiments/{eid}/stop")).status_code == 200
    assert (await client.post(f"/api/experiments/{eid}/stop")).status_code == 409

    output = await client.get(f"/api/experiments/{eid}/export/json")
    assert output.status_code == 200
    data = output.json()
    assert len(data["telemetry"]) >= 2
    assert len(data["telemetry_samples"]) == len(data["telemetry"])
    assert data["telemetry_metadata"]["kind"] == "simulated"
    first = data["telemetry_samples"][0]
    assert first["mode"] == "SIMULATION"
    assert first["recording"] is True
    assert first["values"]["p_up_bar"]["kind"] == "simulated"
    assert first["values"]["t_rail_c"]["source"]
    assert all(s["kind"] == "simulated" for s in first["values"].values())
    csv_result = await client.get(f"/api/experiments/{eid}/export/csv")
    assert csv_result.status_code == 200
    assert "p_up_bar" in csv_result.text
    provenance_result = await client.get(f"/api/experiments/{eid}/export/samples")
    assert provenance_result.status_code == 200
    assert len([l for l in provenance_result.text.splitlines() if l]) >= 2

@pytest.mark.asyncio
async def test_invalid_experiment_cannot_be_armed(client):
    assert (await client.post("/api/experiments/nonexistent/start")).status_code == 404
    assert (await client.post("/api/experiments/nonexistent/stop")).status_code == 404
