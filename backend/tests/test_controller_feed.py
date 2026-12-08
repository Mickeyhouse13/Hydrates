"""The desktop controller's feed writer and the web app's reader, against each other. No hardware."""
from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "Controller"))

import feed
from mh100_app.adapters.bronkhorst import BRONKHORST_CHANNELS, CH_FLOW
from mh100_app.adapters.controller_feed import (ControllerFeedConfigError, LiveControllerFeed,
                                                controller_feed_members)
from mh100_app.adapters.phd_ultra import CH_RATE, CH_RECEIVED, CH_STATE, CH_VOLUME, PUMP_CHANNELS
from mh100_app.adapters.te_log import CH_CONTROL, CH_SETPOINT
from mh100_app.models import Quality

PUMP = {"direction": "withdraw", "running": True, "stalled": False, "rate_ul_min": 5.0, "volume_ul": 2.0,
        "elapsed_s": 3.0}


def write(folder, name, to_row, data):
    f = feed.Feed(folder / f"{name}.csv", to_row)
    f.write(data)
    f.close()


@pytest.mark.asyncio
async def test_all_three_feeds_reach_the_web_channels(tmp_path):
    write(tmp_path, "temperature", feed.temperature_row, {"units": "°C", "temperature": -2.0, "setpoint": -7.0})
    write(tmp_path, "pump", feed.pump_row, PUMP)
    write(tmp_path, "flow", feed.flow_row, {"unit": "g/h", "fluid": "H2O", "flow": 1.5, "temperature": 25.0})
    out = {}
    for member in controller_feed_members({"MH100_LIVE_CONTROLLER_FEED": str(tmp_path)}, str(tmp_path / "data")):
        out.update(await member.read(1.0))
    assert (out[CH_CONTROL].value, out[CH_SETPOINT].value) == (-2.0, -7.0)
    assert (out[CH_RATE].value, out[CH_VOLUME].value, out[CH_STATE].value) == (-5.0, -2.0, 2.0)
    assert out[CH_FLOW].value == 1.5 and out[CH_RECEIVED].value == out[CH_RATE].source_unix_s
    assert all(s.quality == Quality.OK for s in out.values())


@pytest.mark.asyncio
async def test_old_rows_are_stale_and_partial_rows_ignored(tmp_path):
    write(tmp_path, "pump", feed.pump_row, PUMP)
    path = tmp_path / "pump.csv"
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("2099-01-01T00:00:00+00:00,999")  # no newline: still being written
    later = LiveControllerFeed(path, PUMP_CHANNELS, wall=lambda: 4e9)
    out = await later.read(1.0)
    assert out[CH_RATE].value == -5.0 and out[CH_RATE].quality == Quality.STALE and not later.connected


@pytest.mark.asyncio
async def test_missing_file_and_unavailable_flow_are_missing_not_zero(tmp_path):
    reader = LiveControllerFeed(tmp_path / "flow.csv", BRONKHORST_CHANNELS)
    assert (await reader.read(0.0))[CH_FLOW].value is None and "FileNotFoundError" in reader.status(0.0).detail
    write(tmp_path, "flow", feed.flow_row, {"unit": "ml/min", "fluid": "H2O", "flow": 1.5, "temperature": 25.0})
    assert (await reader.read(1.0))[CH_FLOW].value is None


def test_feed_excludes_direct_instrument_settings(tmp_path):
    assert controller_feed_members({}, str(tmp_path)) is None
    with pytest.raises(ControllerFeedConfigError):
        controller_feed_members({"MH100_LIVE_CONTROLLER_FEED": "x", "MH100_LIVE_PHD_PORT": "COM3"}, str(tmp_path))
