"""TE Technology log reader. Every log here is a labelled FIXTURE ("FIXTURE - not a real TE log"): the real log's
layout/units/time zone are still to be verified (docs/commissioning/TE_LOG_CONTRACT.md)."""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from mh100_app.adapters import te_log as T
from mh100_app.models import Quality

HEADER = "Timestamp,Control Sensor (C),Setpoint (C)\n"          # FIXTURE header, not a real TE header


class Clk:
    t = 1000.0
    def __call__(self): return self.t


def make(tmp_path, content=HEADER, **kw):
    f = tmp_path / "te_fixture.csv"
    f.write_text(content)
    cfg = T.TeLogConfig(str(f), "Timestamp", "Control Sensor (C)", "Setpoint (C)", tz="UTC", **kw)
    clk = Clk()
    wall = {"t": 1_700_000_100.0}
    r = T.LiveTELogReader(cfg, clock=clk, wall=lambda: wall["t"])
    return r, f, clk, wall


def row(ts="2023-11-14T22:15:00", t=24.73, sp=10.0): return f"{ts},{t},{sp}\n"      # 1_700_000_100 == 22:15:00Z


@pytest.mark.asyncio
async def test_valid_row_gives_two_traces_with_source_and_receipt_times_kept_separate(tmp_path):
    r, f, clk, wall = make(tmp_path, HEADER + row())
    out = await r.read(1.0)
    assert out[T.CH_CONTROL].value == 24.73 and out[T.CH_SETPOINT].value == 10.0
    s = out[T.CH_CONTROL]
    assert s.source_unix_s == 1_700_000_100.0 and s.received_unix_s == 1_700_000_100.0 and s.quality == Quality.OK
    assert s.source == "live-te-log:te_fixture.csv" and r.connected


@pytest.mark.asyncio
async def test_incomplete_rows_are_not_used(tmp_path):
    r, f, *_ = make(tmp_path, HEADER + row(t=20.0) + "2023-11-14T22:15:01,24.8")        # unterminated, half written
    out = await r.read(1.0)
    assert out[T.CH_CONTROL].value == 20.0
    f.write_text(HEADER + row(t=20.0) + "2023-11-14T22:15:01,24.8,10\n")               # now complete
    assert (await r.read(2.0))[T.CH_CONTROL].value == 24.8
    f.write_text(HEADER + row(t=20.0) + "2023-11-14T22:15:02,abc,10\n")                # unparseable number: previous valid row wins
    assert (await r.read(3.0))[T.CH_CONTROL].value == 20.0


@pytest.mark.asyncio
async def test_duplicate_rows_are_not_new_samples(tmp_path):
    r, f, clk, wall = make(tmp_path, HEADER + row())
    a = await r.read(1.0)
    wall["t"] += 5; clk.t += 1
    b = await r.read(2.0)                                                                # unchanged file
    assert b[T.CH_CONTROL].received_unix_s == a[T.CH_CONTROL].received_unix_s            # still the first receipt time
    f.write_text(HEADER + row() + row("2023-11-14T22:15:05", 24.9))
    c = await r.read(3.0)
    assert c[T.CH_CONTROL].value == 24.9 and c[T.CH_CONTROL].received_unix_s == 1_700_000_105.0


@pytest.mark.asyncio
async def test_file_restart_resets_without_error(tmp_path):
    r, f, *_ = make(tmp_path, HEADER + row() * 1 + row("2023-11-14T22:15:09", 25.0))
    await r.read(1.0)
    f.write_text(HEADER + row("2023-11-14T22:16:00", 11.0))                                # replaced by a shorter, new file
    out = await r.read(2.0)
    assert out[T.CH_CONTROL].value == 11.0 and r.restarts == 1


@pytest.mark.asyncio
async def test_stale_when_the_log_stops_changing_and_missing_when_absent(tmp_path):
    r, f, clk, _ = make(tmp_path, HEADER + row(), stale_after_s=30.0)
    assert (await r.read(1.0))[T.CH_CONTROL].quality == Quality.OK
    clk.t += 31
    out = await r.read(2.0)
    assert out[T.CH_CONTROL].quality == Quality.STALE and out[T.CH_CONTROL].value == 24.73
    f.unlink()
    out = await r.read(3.0)
    assert not r.connected and out[T.CH_CONTROL].quality == Quality.STALE                # last value, flagged, never fresh
    r2 = T.LiveTELogReader(T.TeLogConfig(str(tmp_path / "nope.csv"), "a", "b", "c"))
    assert all(s.value is None for s in (await r2.read(0.0)).values())


@pytest.mark.asyncio
async def test_timestamp_offset_is_flagged_and_marks_stale(tmp_path):
    r, f, clk, wall = make(tmp_path, HEADER + row(), clock_tolerance_s=120.0)
    wall["t"] += 600                                                                     # log clock is 10 min behind the host
    out = await r.read(1.0)
    assert out[T.CH_CONTROL].quality == Quality.STALE and r.clock_discrepancy_s == pytest.approx(600)
    assert "CLOCK DISCREPANCY" in r.status(0.0).detail


@pytest.mark.asyncio
async def test_naive_timestamp_without_zone_records_no_absolute_source_time(tmp_path):
    f = tmp_path / "t.csv"; f.write_text(HEADER + row())
    r = T.LiveTELogReader(T.TeLogConfig(str(f), "Timestamp", "Control Sensor (C)", "Setpoint (C)"))
    s = (await r.read(1.0))[T.CH_CONTROL]
    assert s.source_unix_s is None and s.value == 24.73 and "no verified time zone" in r.status(0.0).detail


@pytest.mark.asyncio
async def test_wrong_mapping_fails_closed_and_tab_delimiter_is_detected(tmp_path):
    f = tmp_path / "t.tsv"; f.write_text("Timestamp\tControl Sensor (C)\tSetpoint (C)\n2023-11-14T22:15:00\t24.73\t10.0\n")
    ok = T.LiveTELogReader(T.TeLogConfig(str(f), "Timestamp", "Control Sensor (C)", "Setpoint (C)", tz="UTC"))
    assert (await ok.read(0.0))[T.CH_SETPOINT].value == 10.0
    bad = T.LiveTELogReader(T.TeLogConfig(str(f), "Timestamp", "Temp", "Setpoint (C)", tz="UTC"))
    out = await bad.read(0.0)
    assert out[T.CH_CONTROL].value is None and "not in log header" in bad.last_error


def test_config_requires_an_explicit_verified_mapping():
    assert T.resolve_te_log_config({}, live=True) is None
    assert T.resolve_te_log_config({"MH100_LIVE_TE_LOG_PATH": "x"}, live=False) is None
    with pytest.raises(T.TeLogConfigError, match="MH100_LIVE_TE_LOG_TEMP_COL"):
        T.resolve_te_log_config({"MH100_LIVE_TE_LOG_PATH": "x", "MH100_LIVE_TE_LOG_TIME_COL": "t", "MH100_LIVE_TE_LOG_SETPOINT_COL": "s"}, live=True)
    c = T.resolve_te_log_config({"MH100_LIVE_TE_LOG_PATH": "x", "MH100_LIVE_TE_LOG_TIME_COL": "t", "MH100_LIVE_TE_LOG_TEMP_COL": "c",
                                 "MH100_LIVE_TE_LOG_SETPOINT_COL": "s", "MH100_LIVE_TE_LOG_DELIMITER": "tab"}, live=True)
    assert c.delimiter == "\t" and c.stale_after_s == 30.0


def test_recorded_rows_dedupe_and_package_csv_matches_source(tmp_path, monkeypatch):
    from mh100_app import portal_api
    class St:
        def _exp_dir(self, eid): return tmp_path
    monkeypatch.setattr(portal_api, "_st", lambda: St())
    def fr(t, c, sp, src, rcv):
        mk = lambda ch, v: {"channel": ch, "value": v, "quality": "ok", "source": "live-te-log:te_fixture.csv", "source_unix_s": src, "received_unix_s": rcv}
        return {"t_s": t, "sampled_wall_unix_s": 1e9 + t, "values": {T.CH_CONTROL: mk(T.CH_CONTROL, c), T.CH_SETPOINT: mk(T.CH_SETPOINT, sp)}}
    frames = [fr(1, 24.7, 10.0, 100.0, 101.0), fr(2, 24.7, 10.0, 100.0, 101.0), fr(3, 24.8, 10.0, 105.0, 106.0), {"t_s": 4, "values": {}}]
    (tmp_path / "telemetry_samples.jsonl").write_text("\n".join(json.dumps(x) for x in frames) + "\n")
    rows = portal_api._te_log_rows("x")
    assert [r["control_temperature_c"] for r in rows] == [24.7, 24.8]                    # the repeated reading is one row
    lines = portal_api._te_log_csv(rows).decode().splitlines()
    assert lines[0].startswith("event,t_s,frame_wall_unix_s,backend_receipt_unix_s,source_log_unix_s,source_log_timestamp_text,control_sensor_temperature_c")
    assert lines[2].split(",")[4:8] == ["105.0", "", "24.8", "10.0"] and len(lines) == 3
    assert portal_api.run_temperature_log is not None


@pytest.mark.asyncio
async def test_log_readings_flow_through_the_bus_into_the_run_record(tmp_path):
    import asyncio
    from mh100_app.adapters.live import LiveCamera, LiveRaman
    from mh100_app.models import Mode
    from mh100_app.telemetry import TelemetryBus
    r, f, *_ = make(tmp_path, HEADER + row())
    frames = []
    bus = TelemetryBus(r, LiveCamera(), LiveRaman(watch_dir=None), mode=Mode.LIVE, sample_interval_s=0.01)
    bus.record_sink = lambda eid, fd: frames.append(fd)
    bus.recording, bus.experiment_id = True, "exp-x"
    await bus.start(); await asyncio.sleep(0.2); await bus.stop()
    v = frames[-1]["values"]
    assert v[T.CH_CONTROL]["value"] == 24.73 and v[T.CH_CONTROL]["source_unix_s"] == 1_700_000_100.0 and v[T.CH_SETPOINT]["value"] == 10.0


@pytest.mark.asyncio
async def test_rows_written_between_polls_are_all_recorded_exactly_once_and_survive_reopen_and_export(tmp_path, monkeypatch):
    from mh100_app import portal_api
    r, f, clk, wall = make(tmp_path, HEADER + row("2023-11-14T22:15:00", 20.0))
    frames = []
    first = await r.read(1.0)
    frames.append({"t_s": 1.0, "sampled_wall_unix_s": 1.0, "values": {k: v.model_dump() for k, v in first.items()}})
    wall["t"] += 1
    with open(f, "a") as fh:                                   # five rows arrive between two polls, a temperature excursion inside
        for i, temp in enumerate([20.5, 31.0, 29.0, 21.0, 20.2], start=1):
            fh.write(row(f"2023-11-14T22:15:0{i}", temp))
    second = await r.read(2.0)
    live = second[T.CH_CONTROL]
    assert live.value == 20.2 and [x["temp"] for x in live.rows] == [20.5, 31.0, 29.0, 21.0, 20.2]   # live value is still the latest
    frames.append({"t_s": 2.0, "sampled_wall_unix_s": 2.0, "values": {k: v.model_dump() for k, v in second.items()}})
    third = await r.read(3.0)                                  # nothing new: no duplicate rows
    assert third[T.CH_CONTROL].rows == []
    frames.append({"t_s": 3.0, "sampled_wall_unix_s": 3.0, "values": {k: v.model_dump() for k, v in third.items()}})
    (tmp_path / "telemetry_samples.jsonl").write_text("\n".join(json.dumps(x) for x in frames) + "\n")   # the run record
    class St:
        def _exp_dir(self, eid): return tmp_path
    monkeypatch.setattr(portal_api, "_st", lambda: St())
    rows = portal_api._te_log_rows("x")                        # "reopen the run"
    assert [x["control_temperature_c"] for x in rows] == [20.0, 20.5, 31.0, 29.0, 21.0, 20.2]   # the 31.0 excursion is kept, each once
    csv_lines = portal_api._te_log_csv(rows).decode().splitlines()                                   # "export"
    assert len(csv_lines) == 7 and [l.split(",")[6] for l in csv_lines[1:]] == ["20.0", "20.5", "31.0", "29.0", "21.0", "20.2"]
    assert csv_lines[3].split(",")[5] == "2023-11-14T22:15:02"                                       # original log timestamp text kept


@pytest.mark.asyncio
async def test_backend_restart_mid_run_does_not_replay_history(tmp_path):
    r, f, *_ = make(tmp_path, HEADER + row("2023-11-14T22:15:00", 20.0) + row("2023-11-14T22:15:01", 21.0))
    out = await r.read(1.0)
    assert [x["temp"] for x in out[T.CH_CONTROL].rows] == [21.0]                                      # first poll: latest only
    r2 = T.LiveTELogReader(r.cfg)                                                                      # restart: same file again
    out2 = await r2.read(1.0)
    assert [x["temp"] for x in out2[T.CH_CONTROL].rows] == [21.0]


@pytest.mark.asyncio
async def test_unmatched_last_row_after_file_replace_flags_a_possible_gap(tmp_path):
    r, f, *_ = make(tmp_path, HEADER + row("2023-11-14T22:15:00", 20.0))
    await r.read(1.0)
    f.write_text(HEADER + row("2023-11-14T22:20:00", 15.0) + row("2023-11-14T22:20:01", 15.5))
    out = await r.read(2.0)
    evs = out[T.CH_CONTROL].rows
    assert evs[0]["event"] == "gap" and [x["temp"] for x in evs[1:]] == [15.0, 15.5] and r.possible_gap and "gap" in r.status(0.0).detail

def test_te_log_and_direct_serial_are_mutually_exclusive_and_serial_has_no_default_port():
    log = {"MH100_LIVE_TE_LOG_PATH": "x"}
    assert T.resolve_te_source(log, live=True) == "log"
    assert T.resolve_te_source({"MH100_LIVE_TE_CONTROLLER_PORT": "COM9"}, live=True) == "serial"
    assert T.resolve_te_source({}, live=True) is None                  # LIVE alone no longer opens COM9
    assert T.resolve_te_source({**log, "MH100_LIVE_TE_CONTROLLER_PORT": "COM9"}, live=False) is None
    with pytest.raises(T.TeLogConfigError, match="mutually exclusive"):
        T.resolve_te_source({**log, "MH100_LIVE_TE_CONTROLLER_PORT": "COM9"}, live=True)
    import mh100_app.main as m
    assert m.LIVE_TE_CONTROLLER_PORT is None or "MH100_LIVE_TE_CONTROLLER_PORT" in __import__("os").environ


@pytest.mark.asyncio
async def test_a_batch_larger_than_the_per_poll_cap_drains_across_polls_without_losing_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "MAX_ROWS_PER_POLL", 3)
    r, f, *_ = make(tmp_path, HEADER + row("2023-11-14T22:15:00", 20.0))
    await r.read(0.0)
    with open(f, "a") as fh:
        for i in range(1, 11):
            fh.write(row(f"2023-11-14T22:15:{i:02d}", 20.0 + i))
    got = []
    for k in range(1, 6):                                                    # live value is the newest from the first poll on
        out = await r.read(float(k))
        assert out[T.CH_CONTROL].value == 30.0
        got += [x["temp"] for x in out[T.CH_CONTROL].rows]
    assert got == [20.0 + i for i in range(1, 11)] and not r.possible_gap     # all 10 rows, in order, exactly once


@pytest.mark.asyncio
async def test_a_replaced_shorter_file_saves_a_visible_gap_event_in_the_record_and_export(tmp_path, monkeypatch):
    from mh100_app import portal_api
    big = HEADER + "".join(row(f"2023-11-14T22:15:{i:02d}", 20.0 + i) for i in range(10))
    r, f, *_ = make(tmp_path, big)
    frames = []
    for t in (1.0, 2.0, 3.0):
        if t == 2.0:
            f.write_text(HEADER + row("2023-11-14T22:30:00", 12.0))            # shorter replacement: continuity cannot be shown
        out = await r.read(t)
        frames.append({"t_s": t, "sampled_wall_unix_s": t, "values": {k: v.model_dump() for k, v in out.items()}})
    (tmp_path / "telemetry_samples.jsonl").write_text("\n".join(json.dumps(x) for x in frames) + "\n")
    class St:
        def _exp_dir(self, eid): return tmp_path
    monkeypatch.setattr(portal_api, "_st", lambda: St())
    events = portal_api._te_log_rows("x")
    kinds = [e["event"] for e in events]
    assert kinds.count("gap") == 1 and kinds.index("gap") < kinds.index("row", 1)           # gap sits before the new file's rows
    assert [e["control_temperature_c"] for e in events if e["event"] == "row"] == [29.0, 12.0] and r.restarts == 1
    lines = portal_api._te_log_csv(events).decode().splitlines()
    assert any(l.startswith("gap,") and "continuity" in l for l in lines)                      # visible in the export
