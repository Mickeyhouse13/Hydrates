"""API route tests."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_status(client):
    r = await client.get("/api/status")
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] == "SIMULATION"
    assert d["running"] is True
    assert "instruments" in d


@pytest.mark.asyncio
async def test_status_matches_the_frontend_s_expected_contract(client):
    """Audit fix, 2026-11-17: frontend/src/pages/SystemStatus.tsx used to declare its own local
    StatusResponse type with fields (version, channels, bus_running) /api/status never returned --
    every field the frontend's shared StatusResponse type (frontend/src/types/index.ts) expects must
    actually be present in this response."""
    from mh100_app import __version__
    from mh100_app.channels import CHANNELS

    r = await client.get("/api/status")
    d = r.json()
    for field in ("mode", "version", "channels", "uptime_s", "running", "experiment_id",
                  "recording", "ring_size", "ws_clients", "instruments"):
        assert field in d, f"/api/status is missing {field!r}, which the frontend's StatusResponse type expects"
    assert d["version"] == __version__
    assert d["channels"] == len(CHANNELS)


@pytest.mark.asyncio
async def test_stage_interface_status_is_fail_closed_and_read_only(client):
    r = await client.get("/api/stage/interface-status")
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] == "SIMULATION"
    assert d["release_state"] == "PLANNING_ONLY"
    assert d["required_interface_count"] == 10
    assert len(d["missing_required_interfaces"]) == 10
    assert d["inadmissible_evidence_interfaces"] == []
    assert d["final_interface_ready"] is False
    assert d["fabrication_ready"] is False
    assert d["pressure_or_methane_authorized"] is False


@pytest.mark.asyncio
async def test_mode(client):
    r = await client.get("/api/mode")
    assert r.json()["mode"] == "SIMULATION"


@pytest.mark.asyncio
async def test_channels(client):
    r = await client.get("/api/channels")
    assert r.status_code == 200
    ch = r.json()
    assert "p_up_bar" in ch
    assert "bar" in ch["p_up_bar"]["unit"]
    assert ch["p_up_bar"]["pressure_reference"] == "absolute"  # upstream is absolute


@pytest.mark.asyncio
async def test_instruments(client):
    r = await client.get("/api/instruments")
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] == "SIMULATION"
    assert len(d["instruments"]) == 3  # sensors, camera, raman


@pytest.mark.asyncio
async def test_telemetry_latest(client):
    r = await client.get("/api/telemetry/latest")
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] == "SIMULATION"
    frame = d["frame"]
    assert frame is not None
    assert "p_up_bar" in frame["values"]
    # all values must be tagged kind=simulated
    for ch, s in frame["values"].items():
        assert s["kind"] == "simulated", f"{ch} should be simulated"


@pytest.mark.asyncio
async def test_telemetry_history(client):
    r = await client.get("/api/telemetry/history", params={"last_n": 3})
    assert r.status_code == 200
    frames = r.json()["frames"]
    assert 1 <= len(frames) <= 3


@pytest.mark.asyncio
async def test_video_frame(client):
    r = await client.get("/api/video/frame")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert "X-Mode" in r.headers
    meta = r.headers.get("X-Frame-Meta")
    assert meta is not None
    import json
    m = json.loads(meta)
    assert m["kind"] == "simulated"


@pytest.mark.asyncio
async def test_raman_latest(client):
    r = await client.get("/api/raman/latest")
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] == "SIMULATION"
    # spectrum may be None if t < raman_delay, that's OK


@pytest.mark.asyncio
async def test_equilibrium(client):
    r = await client.get("/api/analysis/equilibrium", params={"p_bar": 50})
    assert r.status_code == 200
    teq = r.json()["t_eq_c"]
    # at 50 bar, Teq should be around 7 °C
    assert 5 < teq < 10


@pytest.mark.asyncio
async def test_calibration(client):
    r = await client.get("/api/analysis/calibration")
    assert r.status_code == 200
    d = r.json()
    assert "um_per_px" in d


@pytest.mark.asyncio
async def test_plugging_prediction(client):
    r = await client.get("/api/analysis/plugging")
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is False
    assert "reason" in d


@pytest.mark.asyncio
async def test_events(client):
    r = await client.get("/api/events")
    assert r.status_code == 200
    assert "events" in r.json()
