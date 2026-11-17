"""Telemetry bus, ring buffer, stale detection, sim/measured separation."""
from __future__ import annotations

import asyncio

import pytest

from mh100_app.adapters.live import LiveCompositeSensors, LiveSerialSensors, LiveTETemperatureController
from mh100_app.models import Mode
from mh100_app.telemetry import RingBuffer, TelemetryBus


def test_ring_buffer():
    rb = RingBuffer(maxlen=5)
    for i in range(8):
        rb.append({"t_s": float(i), "v": i})
    assert len(rb) == 5
    assert rb.last(1)[0]["v"] == 7
    assert len(rb.since(5.0)) == 3
    assert len(rb.all()) == 5


@pytest.mark.asyncio
async def test_bus_produces_frames(bus):
    assert len(bus.ring) >= 1
    f = bus.latest()
    assert f is not None
    assert f["mode"] == "SIMULATION"


@pytest.mark.asyncio
async def test_all_simulated_values_tagged(bus):
    """Every value in SIMULATION mode must carry kind=simulated."""
    f = bus.latest()
    for ch, s in f["values"].items():
        assert s["kind"] == "simulated", f"channel {ch} not tagged simulated"


@pytest.mark.asyncio
async def test_ws_subscription(bus):
    q = bus.subscribe()
    # wait for at least one frame
    frame = await asyncio.wait_for(q.get(), timeout=2.0)
    assert "values" in frame
    assert frame["mode"] == "SIMULATION"
    bus.unsubscribe(q)


@pytest.mark.asyncio
async def test_stale_detection(bus):
    instruments = bus.instruments()
    for inst in instruments:
        # in sim mode everything should be connected and not stale
        assert inst["state"] in ("simulated", "connected"), inst


def test_instruments_surfaces_composite_members_individually():
    """Audit fix, 2026-11-17: LiveCompositeSensors merges several adapters (e.g. the TE controller and
    the still-stubbed DAQ serial sensors) behind one SensorAdapter interface so the sampling loop only
    ever calls one `read()`. Before this fix, instruments() reported only the composite's own generic
    status -- losing exactly the detail (TE controller protocol_family, identification state) a reader
    needs. It must now report each member as its own row."""
    te = LiveTETemperatureController(protocol_family="rs485")
    serial_sensors = LiveSerialSensors()
    composite = LiveCompositeSensors(members=(serial_sensors, te))
    live_bus = TelemetryBus(sensors=composite, mode=Mode.LIVE)
    rows = live_bus.instruments()
    ids = {r["id"] for r in rows}
    assert te.id in ids and serial_sensors.id in ids
    te_row = next(r for r in rows if r["id"] == te.id)
    assert "rs485" in te_row["detail"]


@pytest.mark.asyncio
async def test_event_recording(bus):
    ev = bus.record_event("test_event", "detail")
    assert ev["label"] == "test_event"
    assert len(bus.events) >= 1
