"""The desktop controller's feed writer and the web app's reader, against each other. No hardware."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import pathlib
import sys
import time
import zipfile
from datetime import datetime

import pytest
from httpx import ASGITransport, AsyncClient

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "Controller"))

import feed
from mh100_app.adapters.bronkhorst import BRONKHORST_CHANNELS, CH_FLOW
from mh100_app.adapters.controller_feed import (ControllerFeedConfigError, LiveControllerFeed,
                                                controller_feed_members, instrument_descriptions)
from mh100_app.adapters.controller_feed import PURGE_CHANNELS
from mh100_app.adapters.phd_ultra import CH_RATE, CH_RECEIVED, CH_STATE, CH_VOLUME, PUMP_CHANNELS
from mh100_app.adapters.te_log import CH_CONTROL, CH_SETPOINT
from mh100_app.adapters.live import LiveCompositeSensors
from mh100_app.api import configure
from mh100_app.main import app
from mh100_app.models import Mode, Quality
from mh100_app.protocol_api import configure as configure_protocols
from mh100_app.storage import Storage
from mh100_app.telemetry import TelemetryBus

PUMP = {"direction": "withdraw", "running": True, "stalled": False, "rate_ul_min": 5.0, "volume_ul": 2.0,
        "elapsed_s": 3.0, "infuse_rate": "0.25 ml/min"}
TEMP = {"units": "°C", "temperature": -2.0, "setpoint": -7.0, "output_on": False, "power_pct": 0.0, "alarms": "none"}
FLOW = {"unit": "g/h", "fluid": "H2O", "flow": -0.064, "temperature": 25.0}
PURGE = {"block_c": -4.5, "air_c": 15.0, "air_rh_pct": 3.0, "dew_c": -27.0, "frost_c": -24.6, "margin_k": 20.1,
         "margin_probe_index": 1, "flow_slpm": 0.8, "valve_cmd": 1, "flow_confirmed": 1, "mode": "AUTO",
         "phase": "COLD", "fault_mask": 0, "faults": [], "dry": 1, "host_lost": 0, "device_ms": 120000}


def write(folder, name, to_row, data):
    f = feed.Feed(folder / f"{name}.csv", to_row)
    f.write(data)
    f.close()


@pytest.mark.asyncio
async def test_all_three_feeds_reach_the_web_channels(tmp_path):
    write(tmp_path, "temperature", feed.temperature_row, TEMP)
    write(tmp_path, "pump", feed.pump_row, PUMP)
    write(tmp_path, "flow", feed.flow_row, FLOW)
    now_qpc = time.perf_counter()
    write(tmp_path, "purge", feed.purge_row, {**PURGE, "host_qpc_s": now_qpc, "acq_qpc_s": now_qpc - 0.25,
                                              "clock_unc_ms": 3.0})
    write(tmp_path, "interlock", feed.interlock_row, {"running": True, "armed": True, "tripped": False, "alarms": ["frost"]})
    out = {}
    members = controller_feed_members({"MH100_LIVE_CONTROLLER_FEED": str(tmp_path)})
    for member in members:
        out.update(await member.read(1.0))
    purge = {ch: out.pop(ch) for ch in list(out) if ch in PURGE_CHANNELS and out[ch].value is None}
    assert set(purge) == {"stage_surface_2_c", "stage_surface_3_c", "room_air_c", "room_rh_pct", "room_dewpoint_c",
                          "stage_margin_unc_k"}  # not fitted / not sent: missing, never zero
    block = out["stage_block_surface_c"]
    assert (block.value, block.unit, block.timestamp_basis, block.read_seq, block.repeat) == \
        (-4.5, "°C", "device_acquisition", 1, False)
    assert block.acquired_qpc_s == pytest.approx(now_qpc - 0.25) and block.received_qpc_s == pytest.approx(now_qpc)
    assert block.delayed is False and block.device_time_ms == 120000
    assert out[CH_CONTROL].timestamp_basis == "host_receipt"
    again = await next(m for m in members if m.path.stem == "purge").read(2.0)  # the same row on the next tick is the same reading
    assert again["stage_block_surface_c"].repeat is True and again["stage_block_surface_c"].latency_s is None
    assert (out[CH_CONTROL].value, out[CH_SETPOINT].value) == (-2.0, -7.0)
    assert (out[CH_RATE].value, out[CH_VOLUME].value, out[CH_STATE].value) == (-5.0, -2.0, 2.0)
    assert [out[f"interlock_{k}"].value for k in ("armed", "tripped", "alarm_count")] == [1.0, 0.0, 1.0]
    assert (out["te_output_on"].value, out["pump_infuse_rate_set_ul_min"].value) == (0.0, 250.0)  # zeros are readings
    assert out[CH_FLOW].value == -0.064 and out[CH_RECEIVED].value == out[CH_RATE].source_unix_s
    assert out["capillary_wall_c"].quality != Quality.OK and out["capillary_wall_c"].value is None   # no probe column: missing
    assert all(s.quality == Quality.OK for ch, s in out.items() if ch != "capillary_wall_c")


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
    assert controller_feed_members({}) is None
    with pytest.raises(ControllerFeedConfigError):
        controller_feed_members({"MH100_LIVE_CONTROLLER_FEED": "x", "MH100_LIVE_PHD_PORT": "COM3"})


def test_open_sensor_withholds_the_control_temperature_only():
    row = feed.temperature_row({**TEMP, "alarms": "open sensor 1, open sensor 2"})
    assert row["te_control_temp_c"] is None and row["te_setpoint_c"] == -7.0 and row["te_alarm_count"] == 2
    assert feed.temperature_row({**TEMP, "alarms": "open sensor 2"})["te_control_temp_c"] == -2.0


def test_instrument_description_follows_the_connection(tmp_path):
    f = feed.Feed(tmp_path / "flow.csv", feed.flow_row)
    f.describe(identity="ML120 (M1)", port="COM4")
    f.write({**FLOW, "control_mode_name": "Analog"})
    info = instrument_descriptions(tmp_path)["flow"]
    assert info["connected"] and info["port"] == "COM4" and info["details"]["Setpoint source"] == "Analog"
    f.close()
    assert instrument_descriptions(tmp_path)["flow"]["connected"] is False


def test_a_controller_that_stopped_without_closing_is_not_connected(tmp_path):
    """A killed controller leaves "connected": true behind; once its feed goes quiet the instrument is not connected."""
    f = feed.Feed(tmp_path / "pump.csv", feed.pump_row)
    f.describe(identity="PHD ULTRA SIM", port="SIM")
    f.write(PUMP)
    fresh = instrument_descriptions(tmp_path)["pump"]
    assert fresh["connected"] and fresh["simulated"] and not fresh["stale"]
    later = instrument_descriptions(tmp_path, now=time.time() + 60)["pump"]
    assert later["connected"] is False and later["stale"] and later["simulated"]


@pytest.mark.asyncio
async def test_a_lab_controller_run_is_recorded_reopened_and_exported(tmp_path, monkeypatch):
    folder = tmp_path / "feed"
    monkeypatch.setenv("MH100_LIVE_CONTROLLER_FEED", str(folder))
    writers = {name: feed.Feed(folder / f"{name}.csv", to_row) for name, to_row in
               (("temperature", feed.temperature_row), ("pump", feed.pump_row), ("flow", feed.flow_row))}

    def poll():
        for name, data in (("temperature", TEMP), ("pump", PUMP), ("flow", FLOW)):
            writers[name].write(data)

    poll()
    # recorded on hardware: the controller reports serial ports while the run is created
    hardware = {"temperature": ("TE Technology TC-36-25", "COM5"), "pump": ("PHD ULTRA 4400", "COM6"), "flow": ("ML120 (M1234)", "COM7")}
    for name, (ident, port) in hardware.items():
        writers[name].describe(identity=ident, port=port, connected=True, details={"Alarms": "none"} if name == "temperature" else {})
    members = controller_feed_members({"MH100_LIVE_CONTROLLER_FEED": str(folder)})
    bus = TelemetryBus(LiveCompositeSensors(members), None, None, mode=Mode.LIVE, sample_interval_s=0.05)
    storage = Storage(str(tmp_path / "data"))
    await bus.start()
    configure(bus, storage)
    configure_protocols(storage)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/api/setup/active")).json()["active"]["mode"] == "LAB_CONTROLLER"
            created = await client.post("/api/lab-runs", json={
                "template_id": "B", "name": "Bench", "params": {"pressure_bar": 50, "subcooling_k": 3}})
            rid = created.json()["run"]["run_id"]
            for item in ("calibration_reviewed", "configuration_reviewed", "scope_acknowledged"):
                await client.post(f"/api/lab-runs/{rid}/checklist", json={"item": item, "confirmed": True})
            started = await client.post(f"/api/lab-runs/{rid}/start")
            assert started.status_code == 200, started.text
            for _ in range(8):
                poll()
                await asyncio.sleep(0.05)
            assert (await client.post(f"/api/lab-runs/{rid}/finish", json={})).status_code == 200
            # the live setup changes afterwards: the controller now runs simulated instruments
            for name in hardware:
                writers[name].describe(identity=f"{name} SIM", port="SIM", connected=True)
            poll()
            saved = (await client.get(f"/api/portal/runs/{rid}/telemetry")).json()
            package = await client.get(f"/api/portal/runs/{rid}/package")
            coverage = (await client.get(f"/api/portal/runs/{rid}/coverage")).json()
            history = (await client.get(f"/api/lab/history?run={rid}")).json()
            timed = (await client.get(f"/api/lab/history?run={rid}&times=bronkhorst_water_mass_flow,not_a_channel")).json()
            live = (await client.get("/api/lab/history?seconds=60")).json()
            live_instruments = (await client.get("/api/lab/instruments")).json()["instruments"]
            route = await client.post("/api/lab/ui", json={"page": "pump"})
    finally:
        await bus.stop()
        for writer in writers.values():
            writer.close()
    assert saved["source_mode"] == "LAB_CONTROLLER" and saved["label"] == "Lab Controller" and saved["n_samples"] > 0
    assert saved["channel_units"]["bronkhorst_water_mass_flow"] == "g/h"
    flow = saved["samples"][-1]["channels"]["bronkhorst_water_mass_flow"]
    assert flow["value"] == -0.064 and flow["source"] == "controller-feed:flow.csv" and flow["collected_utc"]
    assert history["last_valid"]["bronkhorst_water_mass_flow"]["value"] == -0.064
    assert history["latest"]["pump_rate_h2o_ul_min"]["collected_unix_s"] and live["points"] and route.json()["ok"]
    assert package.status_code == 200
    # the saved run keeps the instruments that recorded it; live shows what is connected now
    rec = history["recorded"]
    assert rec["run_id"] == rid and rec["source_mode"] == "LAB_CONTROLLER" and rec["source_label"] == "Lab Controller"
    assert {n: (i["identity"], i["port"]) for n, i in rec["instruments"].items()} == hardware
    assert all("connected" not in i and "stale" not in i for i in rec["instruments"].values())   # no live state in a record
    assert {n: i["port"] for n, i in live_instruments.items() if i} == {"temperature": "SIM", "pump": "SIM", "flow": "SIM"}
    assert live_instruments["purge"] == {}             # no stage purge controller described: an empty entry, not a fake one
    assert "recorded" not in live
    # opt-in per-point read times, for the Hydrodynamics cursor: only for valid readings, unknown channels ignored
    assert "c" not in history["points"][-1]
    tp = timed["points"][-1]
    assert set(tp["c"]) == {"bronkhorst_water_mass_flow"} and tp["c"]["bronkhorst_water_mass_flow"] <= tp["t"]
    assert tp["c"]["bronkhorst_water_mass_flow"] == pytest.approx(
        datetime.fromisoformat(flow["collected_utc"]).timestamp(), abs=1e-3)
    z = zipfile.ZipFile(io.BytesIO(package.content))
    names = z.namelist()
    assert any(n.endswith("telemetry_samples.jsonl") for n in names), names
    # every reading exported with its run time, frame time, unit, quality and the time Lab Controller read it
    rows = list(csv.DictReader(io.StringIO(z.read("run/lab_channels.csv").decode("utf-8"))))
    last_flow = [r for r in rows if r["channel"] == "bronkhorst_water_mass_flow"][-1]
    assert last_flow["unit"] == "g/h" and float(last_flow["value"]) == -0.064 and last_flow["quality"] == "ok"
    assert last_flow["collected_utc"] == flow["collected_utc"] and float(last_flow["t_run_s"]) == saved["samples"][-1]["t_run_s"]
    assert last_flow["sampled_utc"].startswith("20")
    # each reading once: a frame that only repeated an earlier reading adds no row
    assert len({r["t_run_s"] for r in rows}) <= saved["n_samples"]
    flow_rows = [r for r in rows if r["channel"] == "bronkhorst_water_mass_flow"]
    # coverage: every channel valid in every sample of this short clean run, in the package too
    cov = {c["channel"]: c for c in coverage["channels"]}
    assert coverage["available"] and coverage["n_samples"] == saved["n_samples"]
    assert cov["bronkhorst_water_mass_flow"]["unit"] == "g/h" and cov["bronkhorst_water_mass_flow"]["n_valid"] == len(flow_rows)
    assert cov["bronkhorst_water_mass_flow"]["last_valid"]["value"] == -0.064
    assert json.loads(z.read("run/coverage.json"))["channels"] == coverage["channels"]
