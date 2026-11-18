"""Scientific Raman and microscope evidence belongs to one actively recording experiment."""
import asyncio
import json
import pytest

@pytest.mark.asyncio
async def test_operator_requested_simulation_snapshots_are_saved_with_provenance(client, storage, bus):
    r=await client.post("/api/experiments",json={"title":"Simulated multimodal evidence"})
    eid=r.json()["experiment"]["id"]
    assert (await client.post(f"/api/experiments/{eid}/capture/image")).status_code==409
    assert (await client.post(f"/api/experiments/{eid}/capture/raman")).status_code==409
    assert (await client.post(f"/api/experiments/{eid}/start")).status_code==200
    await asyncio.sleep(0.15)
    image_result=await client.post(f"/api/experiments/{eid}/capture/image")
    assert image_result.status_code==200
    assert image_result.json()["evidence"]["kind"]=="simulated"
    raman_result=await client.post(f"/api/experiments/{eid}/capture/raman")
    assert raman_result.status_code==200
    assert raman_result.json()["evidence"]["kind"]=="simulated"
    assert (await client.post(f"/api/experiments/{eid}/stop")).status_code==200
    assert (await client.post(f"/api/experiments/{eid}/capture/image")).status_code==409

    files=(await client.get(f"/api/experiments/{eid}/files")).json()["files"]
    indexed={f["path"] for f in files}
    assert any(p.startswith("images/") and p.endswith(".png") for p in indexed)
    img_meta=next(p for p in indexed if p.startswith("images/") and p.endswith(".json"))
    img_doc=json.loads((storage._exp_dir(eid)/img_meta).read_text())
    assert img_doc["mode"]=="SIMULATION"
    assert img_doc["requested_by"]=="operator_explicit_click"
    assert img_doc["frame_metadata"]["kind"]=="simulated"
    ram_meta=next(p for p in indexed if p.startswith("raman/") and p.endswith(".json"))
    spec_doc=json.loads((storage._exp_dir(eid)/ram_meta).read_text())
    assert spec_doc["kind"]=="simulated"
    assert spec_doc["clock_basis"]=="host_monotonic_poll_not_instrument_trigger"
    assert spec_doc["n_points"]>=2
    assert (await client.get(f"/api/experiments/{eid}/files")).status_code==200
    assert (await client.get("/api/experiments/notexist/files")).status_code==404
