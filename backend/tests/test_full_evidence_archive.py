"""All scientific evidence exports as a SHA-verifiable ZIP, only after stopping."""
from __future__ import annotations
import io
import hashlib
import json
import zipfile
import pytest

@pytest.mark.asyncio
async def test_complete_archive_denied_while_running_and_validated_after_stop(client):
    created=await client.post("/api/experiments",json={"title":"ZIP of simulated evidence"})
    eid=created.json()["experiment"]["id"]
    assert (await client.post(f"/api/experiments/{eid}/start")).status_code==200
    assert (await client.get(f"/api/experiments/{eid}/export/archive")).status_code==409
    assert (await client.post(f"/api/experiments/{eid}/capture/raman")).status_code==200
    assert (await client.post(f"/api/experiments/{eid}/capture/image")).status_code==200
    assert (await client.post(f"/api/experiments/{eid}/stop")).status_code==200
    result=await client.get(f"/api/experiments/{eid}/export/archive")
    assert result.status_code==200
    assert result.headers["content-type"]=="application/zip"
    with zipfile.ZipFile(io.BytesIO(result.content)) as file:
        manifest=json.loads(file.read("MH100_EXPERIMENT_MANIFEST.json"))
        assert manifest["experiment_id"]==eid
        assert manifest["external_hardware_verified"] is False
        names=set(file.namelist())
        assert any(n.startswith("evidence/images/") and n.endswith(".png") for n in names)
        assert any(n.startswith("evidence/raman/") and n.endswith(".csv") for n in names)
        for item in manifest["files"]:
            data=file.read("evidence/"+item["path"])
            assert len(data)==item["size_bytes"]
            assert hashlib.sha256(data).hexdigest()==item["sha256"]
    assert (await client.get("/api/experiments/nonexistent/export/archive")).status_code==404
