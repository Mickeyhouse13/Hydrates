"""Tests for LiveCompositeSensors (backend/mh100_app/adapters/live.py), added 2026-11-17 alongside
LiveTETemperatureController becoming a real driver. TelemetryBus only wires one SensorAdapter
(telemetry.py's _loop calls a single `self.sensors.read(t)`), but LiveSerialSensors and
LiveTETemperatureController both claim t_rail_c/t_rail_setpoint_c -- this composite must let the real
TC-720 driver's values win on the overlap while the still-stubbed DAQ channels (pressure/flow) still
report missing."""
from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "backend"))

from mh100_app.adapters.live import LiveCompositeSensors, LiveSerialSensors, LiveTETemperatureController


@pytest.mark.asyncio
async def test_channel_set_is_the_union_of_all_members_with_no_duplicates():
    c = LiveCompositeSensors((LiveSerialSensors(), LiveTETemperatureController()))
    assert set(c.channels) == {"p_up_bar", "p_down_bar", "dp_mbar", "t_rail_c", "t_rail_setpoint_c",
                                "q_ch4_sccm", "q_h2o_ul_min", "purge_slpm", "tec_current_a"}
    assert len(c.channels) == len(set(c.channels))


@pytest.mark.asyncio
async def test_te_controller_values_win_on_the_overlapping_channels():
    """With the TE controller listed second, its real-protocol values for t_rail_c/t_rail_setpoint_c must
    override LiveSerialSensors' permanently-stubbed (always-missing) versions of the same channels."""
    te = LiveTETemperatureController()
    te._connected = True

    class _FakeSerial:
        def write(self, data):
            pass

        def read_until(self, terminator):
            return b"*00fa27^"   # manual's own 2.50 C example, for every query

    te._serial = _FakeSerial()
    c = LiveCompositeSensors((LiveSerialSensors(), te))
    out = await c.read(1.0)
    assert out["t_rail_c"].value == 2.50   # real value, not LiveSerialSensors' stub "missing"


@pytest.mark.asyncio
async def test_daq_only_channels_stay_honestly_missing():
    c = LiveCompositeSensors((LiveSerialSensors(), LiveTETemperatureController()))
    out = await c.read(0.0)
    assert out["p_up_bar"].value is None
    assert out["q_ch4_sccm"].value is None


@pytest.mark.asyncio
async def test_connected_if_any_member_connects():
    class _AlwaysConnects(LiveTETemperatureController):
        async def connect(self):
            self._connected = True

    c = LiveCompositeSensors((LiveSerialSensors(), _AlwaysConnects()))
    await c.connect()
    assert c.connected is True
