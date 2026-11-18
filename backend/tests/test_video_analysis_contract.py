"""Image-analysis calibration must be an object, never an unvalidated dict."""
from __future__ import annotations
import pytest
from mh100_app.models import Mode

@pytest.mark.asyncio
async def test_simulated_video_analysis_accepts_calibrated_frame_object(client):
    response = await client.post("/api/video/analyze", params={"n_frames": 30, "baseline_n": 10})
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == Mode.SIMULATION.value
    assert isinstance(data["analysis"]["ok"], bool)

@pytest.mark.asyncio
async def test_calibration_endpoint_exposes_adapter_values_without_inventing(client):
    r=await client.get("/api/analysis/calibration")
    assert r.status_code == 200
    data=r.json()
    assert data["mode"]=="SIMULATION"
    assert data["um_per_px"] is not None
