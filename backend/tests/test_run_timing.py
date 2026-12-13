"""The shared run timeline: one host clock, each reading once, purge events, gaps, and the timing files. No hardware."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import pathlib
import sys
import time
import zipfile

import pytest
from httpx import ASGITransport, AsyncClient

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "Controller"))

import feed
from mh100_app import bench_report, clock, run_timing
from mh100_app.adapters.controller_feed import controller_feed_members
from mh100_app.adapters.live import LiveCompositeSensors
from mh100_app.api import configure
from mh100_app.main import app
from mh100_app.models import Mode
from mh100_app.protocol_api import configure as configure_protocols
from mh100_app.storage import Storage
from mh100_app.telemetry import TelemetryBus

TEMP = {"units": "°C", "temperature": -2.0, "setpoint": -7.0, "output_on": True, "power_pct": 40.0, "alarms": "none"}
PURGE = {"block_c": -4.5, "air_c": 15.0, "air_rh_pct": 3.0, "dew_c": -27.0, "frost_c": -24.6, "margin_k": 20.1,
         "margin_unc_k": 0.4, "margin_probe_index": 1, "flow_slpm": 0.8, "valve_cmd": 1, "flow_confirmed": 1,
         "mode": "MANUAL", "phase": "MANUAL", "fault_mask": 0, "faults": [], "dry": 1, "host_lost": 0}


def board_event(seq: int, kind: str, detail: str, delay_s: float = 0.003) -> dict:
    """An event as stage_purge.StagePurge.read() reports it: acquired on the board, received a little later."""
    received = time.perf_counter()
    return {"seq": seq, "kind": kind, "detail": detail, "device_ms": 1000 + seq, "acq_qpc_s": received - delay_s,
            "acq_wall_unix_s": time.time() - delay_s, "received_qpc_s": received, "received_wall_unix_s": time.time()}


def test_gap_threshold_and_percentile():
    assert clock.gap_threshold_s([]) == clock.GAP_MIN_S
    assert clock.gap_threshold_s([2.0, 2.0, 2.0]) == 6.0
    assert clock.percentile([1, 2, 3, 4, 100], 0.5) == 3 and clock.percentile([], 0.5) is None


def _package(path, rows):
    """A minimal exported package: lab_channels.csv rows of (t_run_s, channel, value)."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["t_run_s", "sampled_utc", "channel", "unit", "value", "quality", "collected_utc", "source"])
    for t, ch, v in rows:
        w.writerow([t, "", ch, "", v, "ok", "", ""])
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("run/lab_channels.csv", buf.getvalue())
        z.writestr("run/run.json", json.dumps({"run_id": path.stem}))
    return path


def _hold_run(path, sample_offset):
    """Room temperature for 10 s, then a hold at -5 C: the sample probe reads the TE sensor + sample_offset."""
    rows = []
    for t in range(30):
        sp = 20.0 if t < 10 else -5.0
        rows += [(t, "te_setpoint_c", sp), (t, "te_control_temp_c", sp), (t, "stage_surface_2_c", sp + (0.0 if t < 10 else sample_offset))]
    return _package(path, rows)


def test_bench_report_compares_the_sample_location_with_the_purge_off_baseline(tmp_path):
    base = bench_report.load(_hold_run(tmp_path / "baseline.zip", 0.30))
    small = bench_report.load(_hold_run(tmp_path / "purge_small.zip", 0.45))
    large = bench_report.load(_hold_run(tmp_path / "purge_large.zip", 1.30))
    assert bench_report.hold_offset(base) == pytest.approx(0.30)
    assert bench_report.temperature_impact(small, 0.5, base)["shift"] == pytest.approx(0.15)
    assert bench_report.temperature_impact(small, 0.5, base)["verdict"] == "PASS"
    assert bench_report.temperature_impact(large, 0.5, base)["verdict"] == "FAIL"
    assert bench_report.temperature_impact(small, 0.5)["verdict"] == "not assessed (no baseline run given)"
    assert bench_report.temperature_impact(small, None, base)["verdict"] == "not assessed (no tolerance agreed)"
    text = bench_report.report([small], None, 0.5, base)
    assert "Purge-off baseline: baseline.zip" in text and "| Hold offset, this run / baseline / change | 0.45 / 0.30 / 0.15 K |" in text


@pytest.mark.asyncio
async def test_a_restarted_controller_reusing_a_read_number_is_still_a_new_reading(tmp_path):
    folder = tmp_path / "feed"
    first = feed.Feed(folder / "temperature.csv", feed.temperature_row)
    first.write({**TEMP, "host_qpc_s": 100.0})
    first.close()
    member = next(m for m in controller_feed_members({"MH100_LIVE_CONTROLLER_FEED": str(folder)}) if "temperature" in m.source)
    before = (await member.read(1.0))["te_control_temp_c"]
    (folder / "temperature.csv").unlink()
    again = feed.Feed(folder / "temperature.csv", feed.temperature_row)   # the controller restarted: read_seq is 1 again
    again.write({**TEMP, "temperature": -3.0, "host_qpc_s": 200.0})
    again.close()
    after = (await member.read(2.0))["te_control_temp_c"]
    assert before.read_seq == after.read_seq == 1 and after.repeat is False and after.value == -3.0
    assert (await member.read(3.0))["te_control_temp_c"].repeat is True


def test_purge_lines_become_run_events_with_both_times():
    host = run_timing.purge_run_event({"seq": None, "kind": "host_command", "detail": "purge MANUAL low",
                                       "received_qpc_s": 10.0, "received_wall_unix_s": 1.7e9}, "R1")
    board = run_timing.purge_run_event(board_event(3, "flow_confirmed", "0.80 slpm"), "R1")
    assert host["kind"] == "purge_command" and host["detail"]["time_basis"] == "host_send"
    assert board["kind"] == "purge_first_airflow" and board["detail"]["time_basis"] == "device_acquisition"
    assert board["detail"]["acquired_utc"] < board["detail"]["received_utc"] and board["ts_utc"] == board["detail"]["acquired_utc"]
    assert run_timing.purge_run_event({"seq": 9, "kind": "something_new"}, "R1")["kind"] == "purge_something_new"


@pytest.mark.asyncio
async def test_a_run_keeps_one_clock_each_reading_once_and_the_purge_events(tmp_path, monkeypatch):
    folder = tmp_path / "feed"
    monkeypatch.setenv("MH100_LIVE_CONTROLLER_FEED", str(folder))
    monkeypatch.setattr(clock, "GAP_MIN_S", 0.3)
    temp = feed.Feed(folder / "temperature.csv", feed.temperature_row)
    purge = feed.Feed(folder / "purge.csv", feed.purge_row)
    temp.write(TEMP)
    device = {"ms": 1000}

    def poll_purge(events=()):
        device["ms"] += 100
        temp.write(TEMP)
        now = time.perf_counter()
        purge.write({**PURGE, "device_ms": device["ms"], "host_qpc_s": now, "acq_qpc_s": now - 0.004,
                     "clock_unc_ms": 2.0, "host_wall_unix_s": time.time(), "events": list(events)})

    poll_purge()
    members = controller_feed_members({"MH100_LIVE_CONTROLLER_FEED": str(folder)})
    bus = TelemetryBus(LiveCompositeSensors(members), None, None, mode=Mode.LIVE, sample_interval_s=0.05)
    storage = Storage(str(tmp_path / "data"))
    await bus.start()
    configure(bus, storage)
    configure_protocols(storage)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            created = await client.post("/api/lab-runs", json={
                "template_id": "B", "name": "Timing", "params": {"pressure_bar": 50, "subcooling_k": 3}})
            rid = created.json()["run"]["run_id"]
            for item in ("calibration_reviewed", "configuration_reviewed", "scope_acknowledged"):
                await client.post(f"/api/lab-runs/{rid}/checklist", json={"item": item, "confirmed": True})
            assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
            await asyncio.sleep(0.15)
            # the operator's command, then the board applying it and the first airflow (board clock)
            purge.event({"seq": None, "kind": "host_command", "detail": "purge MANUAL low", "device_ms": None,
                         "acq_qpc_s": None, "acq_wall_unix_s": None, "received_qpc_s": time.perf_counter(),
                         "received_wall_unix_s": time.time()})
            # the interlock writes its own file, beside the purge's
            guard = feed.Feed(folder / "interlock.csv", feed.interlock_row)
            guard.event({"seq": None, "kind": "trip", "detail": "Cold block too warm", "received_qpc_s": time.perf_counter(),
                         "received_wall_unix_s": time.time()})
            await asyncio.sleep(0.02)
            poll_purge([board_event(1, "command", "MODE MANUAL"), board_event(2, "valve", "open")])
            for _ in range(6):                     # the purge board reads every 0.1 s, the bus every 0.05 s
                await asyncio.sleep(0.1)
                poll_purge()
            poll_purge([board_event(3, "flow_confirmed", "0.80 slpm")])
            await asyncio.sleep(0.8)               # the board's feed stops: a gap
            for _ in range(4):
                poll_purge()
                await asyncio.sleep(0.1)
            assert (await client.post(f"/api/lab-runs/{rid}/finish", json={})).status_code == 200
            timeline = (await client.get(f"/api/portal/runs/{rid}/timeline")).json()["timeline"]
            saved = (await client.get(f"/api/portal/runs/{rid}/telemetry?limit=5000")).json()
            package = await client.get(f"/api/portal/runs/{rid}/package")
    finally:
        await bus.stop()
        temp.close()
        purge.close()

    kinds = [i["kind"] for i in timeline]
    started = next(i for i in timeline if i["kind"] == "started")
    assert isinstance(started["detail"]["started_qpc_s"], float)
    # command, board acceptance and first airflow are separate events, in that order
    order = [k for k in kinds if k in ("purge_command", "purge_command_applied", "purge_first_airflow")]
    assert order == ["purge_command", "purge_command_applied", "purge_first_airflow"]
    trips = [i for i in timeline if i["kind"] == "interlock_trip"]
    assert len(trips) == 1 and trips[0]["detail"]["text"] == "Cold block too warm"
    gaps = {i["detail"]["instrument"]: i for i in timeline if i["kind"] == "data_gap"}
    assert set(gaps) == {"temperature", "purge"} and gaps["purge"]["detail"]["source"] == "Stage purge controller"
    resumed = [i for i in timeline if i["kind"] == "data_resumed" and i["detail"]["instrument"] == "purge"]
    assert len(resumed) == 1 and resumed[0]["detail"]["gap_s"] > 0.5

    # each purge reading once: frames that carried the same reading are marked repeat
    block = [s["channels"]["stage_block_surface_c"] for s in saved["samples"] if "stage_block_surface_c" in s["channels"]]
    new = [r for r in block if not r["repeat"]]
    assert len(new) < len(block) and len({r["read_seq"] for r in new}) == len(new)
    assert all(r["basis"] == "device_acquisition" and r["t_reading_run_s"] is not None for r in new)
    assert saved["run_clock"]["started_qpc_s"] == started["detail"]["started_qpc_s"]

    z = zipfile.ZipFile(io.BytesIO(package.content))
    rows = list(csv.DictReader(io.StringIO(z.read("run/timing.csv").decode("utf-8"))))
    times = [float(r["t_run_s"]) for r in rows if r["t_run_s"]]
    assert times == sorted(times)                      # one time axis, in order
    events = [r["channel_or_event"] for r in rows if r["row"] == "event"]
    assert events.index("purge_command") < events.index("purge_command_applied") < events.index("purge_first_airflow")
    readings = [r for r in rows if r["row"] == "reading" and r["channel_or_event"] == "stage_block_surface_c"]
    assert len(readings) == len(new) and readings[0]["unit"] == "°C" and readings[0]["time_basis"] == "device_acquisition"
    assert float(readings[0]["clock_unc_ms"]) == 2.0 and readings[0]["acquired_utc"] < readings[0]["received_utc"]
    lab = list(csv.DictReader(io.StringIO(z.read("run/lab_channels.csv").decode("utf-8"))))
    assert len([r for r in lab if r["channel"] == "stage_block_surface_c"]) == len(new)
    summary = json.loads(z.read("run/timing_summary.json"))
    ch = summary["channels"]["stage_block_surface_c"]
    assert ch["n_valid_readings"] == len(new) and ch["time_basis"] == ["device_acquisition"]
    assert 0.05 < ch["update_interval_s"]["median"] < 0.2 and ch["gaps"] and ch["clock_uncertainty_ms_max"] == 2.0
    assert summary["clock"]["started_qpc_s"] == started["detail"]["started_qpc_s"] and summary["events"]["purge"] >= 3
    assert summary["channels"]["te_control_temp_c"]["time_basis"] == ["host_receipt"]

    # the bench report reads the exported package: what was recorded, and "not recorded" / "not assessed" for the rest
    pkg = tmp_path / "timing_run.zip"
    pkg.write_bytes(package.content)
    loose = bench_report.report([bench_report.load(pkg)], None, None)
    assert "Smallest margin | 20.1 K" in loose and "set by block surface (s1)" in loose
    assert loose.count("not assessed (no tolerance agreed)") == 1 and "Tolerances: minimum dew/frost margin NOT AGREED" in loose
    assert "| Sample-location criterion | not recorded |" in loose       # no sample-location probe in this run
    assert "Sample location − block surface | not recorded" in loose     # no independent sample-location probe fitted
    assert "purge_first_airflow" in loose and "## Not tested" in loose
    strict = bench_report.report([bench_report.load(pkg)], 2.0, 0.5)
    assert "| Margin criterion | PASS |" in strict and "| Sample-location criterion | not recorded |" in strict
    assert bench_report.main([str(pkg), "--out", str(tmp_path / "r.md"), "--min-margin-k", "25"]) == 0
    assert "| Margin criterion | FAIL |" in (tmp_path / "r.md").read_text(encoding="utf-8")
