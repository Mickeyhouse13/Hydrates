"""PHD ULTRA 4400 read-only adapter: fake serial device only, never hardware.

The `status` reply layout used here is the ASSUMED one documented in adapters/phd_ultra_protocol.py
(UNVERIFIED against the real pump). These tests pin the adapter's behaviour for that layout; they are not
evidence of what the real pump sends.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from mh100_app.adapters import phd_ultra_protocol as P
from mh100_app.adapters.phd_ultra import (CH_ELAPSED, CH_RATE, CH_RECEIVED, CH_STATE, CH_VOLUME, LivePhdUltraPump,
                                          PumpConfig, PumpConfigError, resolve_pump_config)
from mh100_app.channels import CHANNELS
from mh100_app.models import Quality


def reply(rate, elapsed, vol, flags, prompt=":"):
    return f"{rate} {elapsed} {vol} {flags}\r\n{prompt}".encode()


class FakeSerial:
    def __init__(self, script):
        self.script, self.written, self.buf, self.closed = script, [], b"", False

    def reset_input_buffer(self): self.buf = b""

    def write(self, data):
        self.written.append(data)
        step = self.script.pop(0) if self.script else None
        if isinstance(step, Exception):
            raise step
        self.buf = step or b""

    def read(self, n):
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def close(self): self.closed = True


class Clock:
    t = 100.0
    def __call__(self): return self.t


def make(script_per_open, **kw):
    """script_per_open: list of lists; each (re)open of the port consumes one device script."""
    devices = []
    def factory(port, baudrate, timeout):
        if not script_per_open:
            raise OSError("port gone")
        d = FakeSerial(script_per_open.pop(0)); devices.append(d); return d
    clk = Clock()
    p = LivePhdUltraPump("COM5", 115200, serial_factory=factory, clock=clk, wall=lambda: 1_700_000_000.5, **kw)
    return p, devices, clk


# ---- conversions & parsing -------------------------------------------------------------------------------
def test_unit_conversions_are_exact():
    assert P.fl_per_s_to_ul_per_min(1e9 / 60) == pytest.approx(1.0)       # 1 uL/min
    assert P.fl_per_s_to_ul_per_min(1.6666667e7) == pytest.approx(1.0, rel=1e-6)
    assert P.fl_to_ul(2.5e9) == pytest.approx(2.5)


@pytest.mark.parametrize("flags,rate,state", [
    (0, 0, P.PumpState.IDLE), (1, 1e7, P.PumpState.INFUSING), (1, -1e7, P.PumpState.WITHDRAWING),
    (3, 1e7, P.PumpState.STALLED), (2, 0, P.PumpState.STALLED), (4, 0, P.PumpState.IDLE)])
def test_state_flags(flags, rate, state):
    assert P.decode_status(reply(rate, 12.5, 3e9, flags)).state == state


def test_direction_is_preserved_and_address_prefix_accepted():
    s = P.decode_status(b"00:-1.6666667e7 30 -5e8 1\r\n:")
    assert s.rate_ul_min == pytest.approx(-1.0, rel=1e-6) and s.volume_ul == pytest.approx(-0.5)
    assert s.state == P.PumpState.WITHDRAWING and s.elapsed_s == 30


@pytest.mark.parametrize("raw", [b"", b"1 2 3 1", b"1 2 3 1\r\n", b"1 2\r\n:", b"a b c d\r\n:", b"1 -2 3 1\r\n:",
                                 b"1 2 3 1\r\nextra\r\n:", b"nan 2 3 1\r\n:", b"\xff\xfe\r\n:", b"x" * 400 + b":"])
def test_partial_or_malformed_replies_are_rejected(raw):
    with pytest.raises(P.ProtocolError):
        P.decode_status(raw)


# ---- adapter against a fake serial device ----------------------------------------------------------------
@pytest.mark.asyncio
async def test_valid_reply_populates_channels_with_receipt_time_and_source():
    p, devs, _ = make([[reply(1.6666667e7, 12.5, 2.5e9, 1)]])
    out = await p.read(5.0)
    assert out[CH_RATE].value == pytest.approx(1.0, rel=1e-6) and out[CH_VOLUME].value == pytest.approx(2.5)
    assert out[CH_STATE].value == 1.0 and out[CH_ELAPSED].value == 12.5 and out[CH_RECEIVED].value == 1_700_000_000.5
    assert all(s.quality == Quality.OK and s.received_unix_s == 1_700_000_000.5 for s in out.values())
    assert out[CH_RATE].source == "live-phd-ultra-4400:COM5@115200:status"
    assert p.connected and set(out) <= set(CHANNELS)


@pytest.mark.asyncio
async def test_only_the_fixed_status_query_is_ever_written():
    p, devs, clk = make([[reply(0, 0, 0, 0)] * 3])
    for _ in range(3):
        await p.read(1.0); clk.t += 1
    assert devs[0].written == [b"status\r"] * 3


@pytest.mark.asyncio
async def test_timeout_marks_stale_then_backs_off_then_recovers():
    p, devs, clk = make([[reply(1e7, 1, 1e9, 1), b""], [b""], [reply(1e7, 9, 9e9, 1)]], backoff_initial_s=2.0)
    assert (await p.read(0.0))[CH_RATE].quality == Quality.OK
    clk.t += 1
    out = await p.read(1.0)                                   # timeout -> stale, last value retained, flagged
    assert out[CH_RATE].quality == Quality.STALE and not p.connected and "TimeoutError" in p.last_error
    n = len(devs); clk.t += 0.5
    await p.read(1.5)
    assert len(devs) == n and len(devs[0].written) == 2                         # inside backoff window: no new query
    clk.t += 5
    out = await p.read(6.0)                                   # port reopened after the timeout, silent again -> longer backoff
    assert out[CH_RATE].quality == Quality.STALE and p._failures == 2 and p._next_attempt - clk.t == pytest.approx(4.0)


@pytest.mark.asyncio
async def test_malformed_reply_reports_stale_not_a_guess():
    p, _, _ = make([[reply("x", 1, 1, 1)]])
    out = await p.read(0.0)
    assert all(s.value is None and s.quality == Quality.MISSING for s in out.values())
    assert "malformed" in p.last_error


@pytest.mark.asyncio
async def test_partial_reply_is_not_accepted():
    p, _, _ = make([[b"1e7 4 5e9 1\r\n"]])                    # no prompt -> incomplete
    out = await p.read(0.0)
    assert out[CH_RATE].value is None and "partial" in p.last_error


@pytest.mark.asyncio
async def test_disconnect_then_reconnect_reopens_the_port():
    p, devs, clk = make([[reply(1e7, 1, 1e9, 1), OSError("device unplugged")], [reply(-1e7, 2, 0, 1)]], backoff_initial_s=1.0)
    await p.read(0.0); clk.t += 1
    out = await p.read(1.0)
    assert out[CH_RATE].quality == Quality.STALE and devs[0].closed and not p.connected
    clk.t += 2
    out = await p.read(3.0)                                    # reopened -> fresh reading, direction preserved
    assert len(devs) == 2 and out[CH_RATE].quality == Quality.OK and out[CH_STATE].value == 2.0 and p.connected


@pytest.mark.asyncio
async def test_port_that_cannot_open_is_unavailable_not_an_exception():
    p, _, _ = make([])
    out = await p.read(0.0)
    assert not p.connected and all(s.value is None for s in out.values()) and "OSError" in p.last_error


@pytest.mark.asyncio
async def test_status_detail_flags_unverified_layout():
    p, _, _ = make([[reply(0, 0, 0, 0)]])
    assert "UNVERIFIED" in p.status(0.0).detail


# ---- configuration ----------------------------------------------------------------------------------------
def test_config_only_in_live_with_explicit_port_and_baud():
    assert resolve_pump_config({"MH100_LIVE_PHD_PORT": "COM5", "MH100_LIVE_PHD_BAUD": "115200"}, live=False) is None
    assert resolve_pump_config({}, live=True) is None
    assert resolve_pump_config({"MH100_LIVE_PHD_PORT": "COM5", "MH100_LIVE_PHD_BAUD": "115200"}, live=True) == PumpConfig("serial", "COM5", 115200)
    with pytest.raises(PumpConfigError):
        resolve_pump_config({"MH100_LIVE_PHD_PORT": "COM5"}, live=True)           # baud must be explicit
    with pytest.raises(PumpConfigError):
        resolve_pump_config({"MH100_LIVE_PHD_PORT": "COM5", "MH100_LIVE_PHD_BAUD": "9600",
                             "MH100_LIVE_PHD_LABVIEW_OWNS_PORT": "1"}, live=True)  # never a second session
    assert resolve_pump_config({"MH100_LIVE_PHD_LABVIEW_OWNS_PORT": "1"}, live=True) == PumpConfig("labview-export")


@pytest.mark.asyncio
async def test_labview_export_path_reads_pump_columns_without_opening_a_port(tmp_path):
    from mh100_app.adapters.live import LiveLabviewCsvBridge
    from mh100_app.adapters.phd_ultra import PUMP_CHANNELS
    f = tmp_path / "daq.csv"
    f.write_text(f"t_s,p_up_bar,{CH_RATE},{CH_STATE}\n1.0,50,0.75,1\n")
    b = LiveLabviewCsvBridge(f, extra_channels=PUMP_CHANNELS)
    await b.connect()
    out = await b.read(1.0)
    assert out[CH_RATE].value == 0.75 and out[CH_STATE].value == 1.0 and out[CH_VOLUME].value is None


@pytest.mark.asyncio
async def test_pump_readings_reach_the_run_record(tmp_path):
    from mh100_app.models import Mode
    from mh100_app.telemetry import TelemetryBus
    from mh100_app.adapters.live import LiveRaman, LiveCamera
    p, _, _ = make([[reply(1.6666667e7, 12.5, 2.5e9, 1)] * 20])
    frames = []
    bus = TelemetryBus(p, LiveCamera(), LiveRaman(watch_dir=None), mode=Mode.LIVE, sample_interval_s=0.01)
    bus.record_sink = lambda eid, fd: frames.append(fd)
    bus.recording, bus.experiment_id = True, "exp-x"
    await bus.start()
    import asyncio; await asyncio.sleep(0.2); await bus.stop()
    assert frames, "no frames were handed to the record sink"
    v = frames[-1]["values"] if isinstance(frames[-1], dict) else frames[-1].model_dump()["values"]
    assert v[CH_RATE]["value"] == pytest.approx(1.0, rel=1e-6) and v[CH_RATE]["received_unix_s"] == 1_700_000_000.5
    assert v[CH_RATE]["source"].startswith("live-phd-ultra-4400")


def test_run_package_pump_csv_carries_receipt_time_and_source(tmp_path, monkeypatch):
    import json
    from mh100_app import portal_api
    class St:
        def _exp_dir(self, eid): return tmp_path
    monkeypatch.setattr(portal_api, "_st", lambda: St())
    def s(ch, v, q="ok"):
        return {"channel": ch, "value": v, "quality": q, "source": "live-phd-ultra-4400:COM5@115200:status", "received_unix_s": 1700000000.5}
    frame = {"t_s": 3.0, "sampled_wall_unix_s": 1700000000.6, "values": {CH_RATE: s(CH_RATE, 1.0), CH_VOLUME: s(CH_VOLUME, 2.5),
             CH_STATE: s(CH_STATE, 2.0), CH_ELAPSED: s(CH_ELAPSED, 12.5)}}
    (tmp_path / "telemetry_samples.jsonl").write_text(json.dumps(frame) + "\n" + json.dumps({"t_s": 4.0, "values": {}}) + "\n")
    out = portal_api._pump_readings_csv("x").decode().splitlines()
    assert out[0].startswith("t_s,frame_wall_unix_s,host_receipt_unix_s,pump_reported_water_rate_ul_min")
    assert out[1] == "3.0,1700000000.6,1700000000.5,1.0,2.5,2.0,withdrawing,12.5,ok,live-phd-ultra-4400:COM5@115200:status"
    assert len(out) == 2
    (tmp_path / "telemetry_samples.jsonl").write_text(json.dumps({"t_s": 4.0, "values": {}}) + "\n")
    assert portal_api._pump_readings_csv("x") is None
