"""Failure injection: recording must stop if any frame cannot be written to disk."""
import asyncio
import pytest
from mh100_app import api

@pytest.mark.asyncio
async def test_failed_disk_writer_disarms_recording_and_persists_failure(client, bus, storage):
    created = await client.post("/api/experiments", json={"title":"Fault injection - not actual data"})
    eid = created.json()["experiment"]["id"]

    def storage_error(_eid, _frame):
        raise OSError("synthetic disk full")

    bus.record_sink = storage_error
    started = await client.post(f"/api/experiments/{eid}/start")
    assert started.status_code == 200
    await asyncio.sleep(0.30)

    status = (await client.get("/api/status")).json()
    assert status["recording"] is False
    assert status["recording_fault"]
    assert bus.experiment_id is None
    assert storage.get_experiment(eid).status == "failed"
    assert any(e["label"] == "recording_write_failed" for e in bus.events)
    assert (await client.post(f"/api/experiments/{eid}/stop")).status_code == 409
    assert (await client.post(f"/api/experiments/{eid}/start")).status_code == 409
    failed_frames = [frame for frame in bus.history() if frame.get("recording_error")]
    assert failed_frames
    assert failed_frames[-1]["recording"] is False
    assert any(ev["label"] == "recording_write_failed" for ev in storage.export_json(eid)["events"])
    # Restore fixture's real writer for any future calls within this test.
    bus.record_sink = storage.append_telemetry
