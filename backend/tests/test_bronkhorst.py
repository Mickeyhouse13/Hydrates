"""Bronkhorst ML120 read-only adapter: protocol vectors from manual 9.17.027 + fake serial. No hardware."""
from __future__ import annotations

import pathlib
import struct
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from mh100_app.adapters import bronkhorst_protocol as P
from mh100_app.adapters.bronkhorst import (CH_FLOW, CH_TEMP, BronkhorstConfigError, LiveBronkhorst,
                                           resolve_bronkhorst_config)
from mh100_app.channels import CHANNELS
from mh100_app.models import Quality


def frame(data: bytes) -> bytes:
    return b":" + f"{len(data):02X}".encode() + data.hex().upper().encode() + b"\r\n"


def fl(proc, spec, v): return frame(bytes([3, 2, proc, spec]) + struct.pack(">f", v))
def st(proc, spec, s): b = s.encode(); return frame(bytes([3, 2, proc, spec, len(b)]) + b)


def test_manual_request_vectors():
    assert P.encode_read(P.FMEASURE) == b":06800421402140\r\n"
    assert P.encode_read(P.TEMPERATURE) == b":06800421472147\r\n"
    assert P.encode_read(P.CAPACITY_UNIT) == b":078004017F017F07\r\n"
    assert P.encode_read(P.SERIAL) == b":0780047163716300\r\n"
    assert P.encode_read(P.FLUID_NAME) == b":078004017101710A\r\n"


def test_manual_answer_vector():
    assert P.decode_reply(b":0803022140453B8000\r\n", P.FMEASURE) == 3000.0


def test_no_write_encoder_and_allowlist():
    assert not any(n.startswith(("encode_write", "encode_set")) for n in dir(P))
    with pytest.raises(P.ProtocolError):
        P.encode_read(P.Param("setpoint", 1, 1, P.T_INT))


@pytest.mark.parametrize("raw", [b"", b"garbage\r\n", b":0101\r\n", b":0803022140453B80\r\n", b":zz\r\n",
                                  frame(bytes([3, 2, 33, 7]) + struct.pack(">f", 1.0)),
                                  frame(bytes([3, 2, 33, 0]) + struct.pack(">f", float("nan")))])
def test_bad_replies_rejected(raw):
    with pytest.raises(P.ProtocolError):
        P.decode_reply(raw, P.FMEASURE)


def test_unit_conversion():
    assert P.to_g_per_h(5, "g/h") == 5 and P.to_g_per_h(1, "mg/min") == pytest.approx(0.06)
    assert P.to_g_per_h(1, "ln/min") is None


class Fake:
    def __init__(self, unit="g/h", flow=2.5, temp=21.0, fail=None):
        self.unit, self.flow, self.temp, self.fail = unit, flow, temp, fail
        self.written, self.buf, self.closed = [], b"", False

    def reset_input_buffer(self): self.buf = b""

    def write(self, data):
        self.written.append(data)
        if self.fail:
            raise OSError(self.fail)
        table = {P.encode_read(P.CAPACITY_UNIT): st(1, 0x7F, self.unit), P.encode_read(P.FLUID_NAME): st(1, 0x71, "H2O"),
                 P.encode_read(P.SERIAL): st(113, 0x63, "M123"), P.encode_read(P.MODEL): st(113, 0x62, "ML120"),
                 P.encode_read(P.FMEASURE): fl(33, 0x40, self.flow), P.encode_read(P.TEMPERATURE): fl(33, 0x47, self.temp)}
        self.buf = table.get(data, b"")

    def read(self, n): out, self.buf = self.buf[:n], self.buf[n:]; return out
    def close(self): self.closed = True


class Clock:
    t = 100.0
    def __call__(self): return self.t


def make(dev, **kw):
    clk = Clock()
    a = LiveBronkhorst("COM4", serial_factory=lambda port, baudrate, timeout: dev, clock=clk, wall=lambda: 1.7e9, **kw)
    return a, clk


@pytest.mark.asyncio
async def test_reads_publish_g_per_h_and_only_allowed_requests():
    dev = Fake()
    a, _ = make(dev)
    s = await a.read(1.0)
    assert s[CH_FLOW].value == 2.5 and s[CH_FLOW].quality == Quality.OK and s[CH_TEMP].value == 21.0
    allowed = {P.encode_read(p) for p in P.ALLOWED}
    assert set(dev.written) <= allowed
    assert a.identity["serial"] == "M123" and "ML120" in a.status(1.0).detail


@pytest.mark.asyncio
async def test_unrecognised_unit_publishes_no_flow():
    a, _ = make(Fake(unit="ln/min"))
    s = await a.read(1.0)
    assert s[CH_FLOW].value is None or s[CH_FLOW].quality != Quality.OK
    assert "NOT published" in a.status(1.0).detail


@pytest.mark.asyncio
async def test_failure_backoff_then_stale():
    dev = Fake()
    a, clk = make(dev)
    await a.read(1.0)
    dev.fail = "gone"
    clk.t += 10
    s = await a.read(2.0)
    assert s[CH_FLOW].quality == Quality.STALE and "gone" in a.status(2.0).detail


def test_config():
    assert resolve_bronkhorst_config({"MH100_LIVE_BRONKHORST_PORT": "COM4"}, live=False) is None
    assert resolve_bronkhorst_config({}, live=True) is None
    c = resolve_bronkhorst_config({"MH100_LIVE_BRONKHORST_PORT": "COM4"}, live=True)
    assert (c.port, c.baud) == ("COM4", 38400)
    with pytest.raises(BronkhorstConfigError):
        resolve_bronkhorst_config({"MH100_LIVE_BRONKHORST_PORT": "COM4", "MH100_LIVE_BRONKHORST_BAUD": "x"}, live=True)


def test_channels_registered():
    assert CHANNELS["bronkhorst_water_mass_flow"].unit == "g/h" and "bronkhorst_temperature_c" in CHANNELS


@pytest.mark.parametrize("raw,param,text", [
    (b":1980027162004D4C3132305630302D4141442D43432D302D5300\r\n", P.MODEL, "ML120V00-AAD-CC-0-S"),
    (b":1080027163004D31383231323938354100\r\n", P.SERIAL, "M18212985A")])
def test_null_terminated_strings_captured_from_the_meter(raw, param, text):
    assert P.decode_reply(raw, param) == text
