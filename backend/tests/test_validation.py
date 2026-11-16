"""Validation tests: timestamp sync, missing sensors, sim/measured separation."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_timestamp_monotonic(bus):
    """Telemetry timestamps should be monotonically increasing."""
    frames = bus.history(last_n=10)
    times = [f["t_s"] for f in frames]
    for i in range(1, len(times)):
        assert times[i] >= times[i - 1], f"non-monotonic at index {i}: {times[i-1]} -> {times[i]}"


@pytest.mark.asyncio
async def test_mode_in_every_frame(bus):
    """Every frame must carry the active mode."""
    for f in bus.history(last_n=5):
        assert "mode" in f
        assert f["mode"] == "SIMULATION"


@pytest.mark.asyncio
async def test_sim_values_never_claim_measured(bus):
    """In SIMULATION mode, no value should claim kind=measured."""
    for f in bus.history(last_n=5):
        for ch, s in f.get("values", {}).items():
            assert s["kind"] != "measured", (
                f"SIMULATION frame at t={f['t_s']} has channel {ch} claiming measured"
            )


@pytest.mark.asyncio
async def test_missing_sensor_handling(client):
    """When a sensor is not available, the value should be quality=missing, not fabricated."""
    r = await client.get("/api/telemetry/latest")
    frame = r.json()["frame"]
    # In simulation mode all channels are present, but estimated/inferred ones
    # should be clearly tagged
    for ch, s in frame["values"].items():
        if s["quality"] == "missing":
            assert s["value"] is None, f"missing channel {ch} should have null value"
