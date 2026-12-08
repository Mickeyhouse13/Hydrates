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


def make(tmp_path, content=HEADER, checkpoint_path=None, **kw):
    f = tmp_path / "te_fixture.csv"
    f.write_text(content)
    cfg = T.TeLogConfig(str(f), "Timestamp", "Control Sensor (C)", "Setpoint (C)", tz="UTC", checkpoint_path=checkpoint_path, **kw)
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
    assert b[T.CH_CONTROL].received_unix_s == a[T.CH_CONTROL].received_unix_s and b[T.CH_CONTROL].rows == []   # nothing new
    f.write_text(HEADER + row() + row("2023-11-14T22:15:05", 24.9))
    c = await r.read(3.0)
    assert c[T.CH_CONTROL].value == 24.9 and c[T.CH_CONTROL].received_unix_s == 1_700_000_105.0


@pytest.mark.asyncio
async def test_file_restart_resets_without_error(tmp_path):
    r, f, *_ = make(tmp_path, HEADER + row() * 1 + row("2023-11-14T22:15:09", 25.0))
    await r.read(1.0)
    f.write_text(HEADER + row("2023-11-14T22:16:00", 11.0))                                # replaced by a shorter, new file
    out = await r.read(2.0)
    assert out[T.CH_CONTROL].value == 11.0 and r.restarts == 1 and out[T.CH_CONTROL].rows[0]["event"] == "gap"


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




# ---------- regression: the three data-loss cases, through the real Storage recorder, reopened-run endpoint and export ----------
import io
import zipfile

from mh100_app.models import Mode, TelemetryFrame


def _frame(out, t):
    return TelemetryFrame(t_s=t, mode=Mode.LIVE, values=out, sampled_wall_unix_s=1_700_000_000.0 + t).model_dump(mode="json")


class Run:
    """A real Storage experiment fed exactly the way the bus feeds it (storage.append_telemetry), read back through the portal API."""
    def __init__(self, storage, client):
        from mh100_app.models import ExperimentCreate
        self.storage, self.client = storage, client
        self.eid = storage.create_experiment(ExperimentCreate(title="TE log regression"), Mode.LIVE).id
        self.n = 0

    async def poll(self, reader):
        self.n += 1
        out = await reader.read(float(self.n))
        self.storage.append_telemetry(self.eid, _frame(out, float(self.n)))
        return out

    def resend_last(self, out):                              # a retry that re-delivers the same frame
        self.storage.append_telemetry(self.eid, _frame(out, float(self.n)))

    async def reopened(self):
        body = (await self.client.get(f"/api/portal/runs/{self.eid}/temperature-log")).json()
        z = zipfile.ZipFile(io.BytesIO((await self.client.get(f"/api/portal/runs/{self.eid}/package")).content))
        name = next(n for n in z.namelist() if n.endswith("run/temperature_log.csv"))
        import csv
        export = list(csv.DictReader(io.StringIO(z.read(name).decode())))
        return body, export


@pytest.fixture
def run_env(client, storage, monkeypatch):
    from mh100_app import portal_api
    return lambda: Run(storage, client)


@pytest.mark.asyncio
async def test_case1_batch_above_the_cap_loses_nothing(tmp_path, monkeypatch, run_env):
    monkeypatch.setattr(T, "MAX_ROWS_PER_POLL", 3)
    r, f, *_ = make(tmp_path, HEADER + row("2023-11-14T22:15:00", 20.0))
    run = run_env()
    await run.poll(r)
    with open(f, "a") as fh:
        for i in range(1, 5):                                                    # four appended readings, cap three
            fh.write(row(f"2023-11-14T22:15:0{i}", 20.0 + i))
    first = await run.poll(r)
    assert first[T.CH_CONTROL].value == 24.0 and len(first[T.CH_CONTROL].rows) == 3        # live = newest; 3 handed to the recorder
    second = await run.poll(r)
    assert [x["temp"] for x in second[T.CH_CONTROL].rows] == [24.0]                       # the next poll drains the rest
    body, export = await run.reopened()
    assert [x["control_temperature_c"] for x in body["rows"]] == [20.0, 21.0, 22.0, 23.0, 24.0] and not body["gaps"]
    assert [x["control_sensor_temperature_c"] for x in export if x["event"] == "row"] == ["20.0", "21.0", "22.0", "23.0", "24.0"]


@pytest.mark.asyncio
async def test_case2_shorter_replacement_file_keeps_its_first_rows_and_saves_a_gap(tmp_path, run_env):
    r, f, *_ = make(tmp_path, HEADER + "".join(row(f"2023-11-14T22:15:0{i}", 20.0 + i) for i in range(5)))
    run = run_env()
    await run.poll(r)
    f.write_text(HEADER + row("2023-11-14T22:30:00", 12.0) + row("2023-11-14T22:30:01", 13.0))     # shorter: two complete rows
    out = await run.poll(r)
    assert [x.get("temp", x["event"]) for x in out[T.CH_CONTROL].rows] == ["gap", 12.0, 13.0]       # gap first, then BOTH rows
    body, export = await run.reopened()
    assert len(body["gaps"]) == 1 and [x["control_temperature_c"] for x in body["rows"]] == [24.0, 12.0, 13.0]
    assert [e["event"] for e in export] == ["row", "gap", "row", "row"] and "continuity" in export[1]["note"]


@pytest.mark.asyncio
async def test_case3_identical_looking_rows_are_distinct_and_retries_do_not_duplicate(tmp_path, run_env):
    r, f, *_ = make(tmp_path, HEADER + row("2023-11-14T22:15:00", 20.0))
    run = run_env()
    await run.poll(r)
    with open(f, "a") as fh:                                                     # same timestamp text, same setpoint: 31 then back to 20
        fh.write(row("2023-11-14T22:15:00", 31.0)); fh.write(row("2023-11-14T22:15:00", 20.0))
    out = await run.poll(r)
    assert [x["temp"] for x in out[T.CH_CONTROL].rows] == [31.0, 20.0] and out[T.CH_CONTROL].value == 20.0   # live stays the latest
    run.resend_last(out)                                                         # a retry delivers the same frame again
    body, export = await run.reopened()
    assert [x["control_temperature_c"] for x in body["rows"]] == [20.0, 31.0, 20.0]                          # excursion kept, no duplicates
    ids = [e["source_row_id"] for e in export]
    assert len(ids) == 3 == len(set(ids))


@pytest.mark.asyncio
async def test_backend_restart_resumes_from_the_checkpoint_without_loss_or_replay(tmp_path, run_env):
    ck = str(tmp_path / "ckpt.json")
    r, f, clk, wall = make(tmp_path, HEADER + row("2023-11-14T22:15:00", 20.0), checkpoint_path=ck)
    run = run_env()
    await run.poll(r)
    with open(f, "a") as fh:
        fh.write(row("2023-11-14T22:15:01", 21.0))
    await run.poll(r)
    await run.poll(r)                                                            # checkpoint saved once the batch was handed off
    with open(f, "a") as fh:                                                     # rows written while the backend is down
        fh.write(row("2023-11-14T22:15:02", 22.0)); fh.write(row("2023-11-14T22:15:03", 23.0))
    r2 = T.LiveTELogReader(r.cfg, clock=clk, wall=lambda: wall["t"])             # "restart": new process, same checkpoint
    out = await run.poll(r2)
    assert [x["temp"] for x in out[T.CH_CONTROL].rows] == [22.0, 23.0]           # resumes: nothing lost, nothing replayed
    body, _ = await run.reopened()
    assert [x["control_temperature_c"] for x in body["rows"]] == [20.0, 21.0, 22.0, 23.0] and not body["gaps"]


@pytest.mark.asyncio
async def test_restart_before_the_last_batch_was_checkpointed_redelivers_rows_that_export_drops(tmp_path, run_env):
    ck = str(tmp_path / "ckpt.json")
    r, f, clk, wall = make(tmp_path, HEADER + row("2023-11-14T22:15:00", 20.0), checkpoint_path=ck)
    run = run_env()
    await run.poll(r)
    with open(f, "a") as fh:
        fh.write(row("2023-11-14T22:15:01", 21.0))
    await run.poll(r)                                                            # handed off, but killed before the next poll saved it
    r2 = T.LiveTELogReader(r.cfg, clock=clk, wall=lambda: wall["t"])
    out = await run.poll(r2)                                                     # resumes from the older checkpoint: 21.0 comes again
    assert [x["temp"] for x in out[T.CH_CONTROL].rows] == [21.0]
    body, export = await run.reopened()
    assert [x["control_temperature_c"] for x in body["rows"]] == [20.0, 21.0]    # same row id -> exported once


@pytest.mark.asyncio
async def test_restart_with_a_checkpoint_that_no_longer_matches_the_file_records_a_gap(tmp_path, run_env):
    ck = str(tmp_path / "ckpt.json")
    r, f, clk, wall = make(tmp_path, HEADER + row("2023-11-14T22:15:00", 20.0) + row("2023-11-14T22:15:01", 21.0), checkpoint_path=ck)
    run = run_env()
    await run.poll(r); await run.poll(r)
    f.write_text(HEADER + row("2023-11-14T23:00:00", 5.0) + row("2023-11-14T23:00:01", 6.0) + row("2023-11-14T23:00:02", 7.0))   # replaced while down
    r2 = T.LiveTELogReader(r.cfg, clock=clk, wall=lambda: wall["t"])
    await run.poll(r2)
    body, _ = await run.reopened()
    assert len(body["gaps"]) == 1
    assert [x["control_temperature_c"] for x in body["rows"]][-3:] == [5.0, 6.0, 7.0]


@pytest.mark.asyncio
async def test_a_malformed_complete_line_is_reported_not_silently_skipped(tmp_path):
    r, f, *_ = make(tmp_path, HEADER + row("2023-11-14T22:15:00", 20.0))
    await r.read(0.0)
    with open(f, "a") as fh:
        fh.write("2023-11-14T22:15:01,oops,10\n"); fh.write(row("2023-11-14T22:15:02", 22.0))
    out = await r.read(1.0)
    ev = out[T.CH_CONTROL].rows
    assert [e["event"] for e in ev] == ["gap", "row"] and "could not be parsed" in ev[0]["note"] and r.skipped_rows == 1


