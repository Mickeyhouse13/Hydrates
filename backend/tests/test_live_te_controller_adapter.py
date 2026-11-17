"""Tests for LiveTETemperatureController (backend/mh100_app/adapters/live.py), added 2026-11-17. The
packet protocol itself is tested exhaustively in test_tc720_protocol.py against the manufacturer's own
worked examples; these tests cover the adapter's behaviour around it -- honest disconnection, mapping a
fake serial transport's responses into real Samples, and never fabricating tec_current_a.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "backend"))

from mh100_app.adapters import tc720_protocol as P
from mh100_app.adapters import te_rs485_protocol as PR
from mh100_app.adapters.live import LiveTETemperatureController


@pytest.mark.asyncio
async def test_disconnected_when_pyserial_is_not_installed_or_port_unavailable():
    """Same honest default as every other LIVE adapter: without a real serial connection, 'disconnected',
    never a fabricated value. This repo's own environment has no pyserial installed, so connect() against
    a nonexistent port must fail closed, not raise."""
    c = LiveTETemperatureController(port="COM_DOES_NOT_EXIST_9999")
    await c.connect()
    assert c.connected is False
    out = await c.read(0.0)
    assert all(s.value is None for s in out.values())


@pytest.mark.asyncio
async def test_tec_current_a_is_always_reported_missing_even_when_connected():
    """No verified current-in-amps command exists in the TC-720 manual (see live.py docstring) -- this
    must never be guessed at, connected or not."""
    c = LiveTETemperatureController()
    c._connected = True   # simulate a connection without needing a real serial port

    class _FakeSerial:
        def write(self, data):
            pass

        def read_until(self, terminator):
            # always answer the "actual temperature" query with the manual's own 2.50 C example
            return b"*00fa27^"

    c._serial = _FakeSerial()
    out = await c.read(10.0)
    assert out["tec_current_a"].value is None


@pytest.mark.asyncio
async def test_read_parses_a_real_protocol_response_into_a_sample():
    """Uses the manual's own worked 'actual temperature = 2.50 C' example as the fake transport's canned
    response, proving the adapter's _query() really runs the documented packet protocol end to end."""
    c = LiveTETemperatureController()
    c._connected = True
    responses = {
        P.COMMANDS["actual_temp_c"]["read"]: b"*00fa27^",          # 2.50 C (manual example)
        P.COMMANDS["set_temp_c"]["readback"]: b"*03e800^",         # reuses the manual's 10.00 C example
    }

    class _FakeSerial:
        def __init__(self):
            self.last_command = None

        def write(self, data):
            self.last_command = data.decode("ascii")[1:3]   # the CC field

        def read_until(self, terminator):
            return responses[self.last_command]

    c._serial = _FakeSerial()
    out = await c.read(5.0)
    assert out["t_rail_c"].value == 2.50
    assert out["t_rail_setpoint_c"].value == 10.00
    assert c.last_update_s == 5.0


@pytest.mark.asyncio
async def test_bad_checksum_response_is_reported_missing_not_a_wrong_value():
    c = LiveTETemperatureController()
    c._connected = True

    class _FakeSerial:
        def write(self, data):
            pass

        def read_until(self, terminator):
            return b"*00fa00^"   # wrong checksum (should be 27)

    c._serial = _FakeSerial()
    out = await c.read(0.0)
    assert out["t_rail_c"].value is None


def test_status_detail_states_it_has_never_run_against_real_hardware():
    c = LiveTETemperatureController()
    st = c.status(now_s=0.0)
    assert "NEVER run against the real controller" in st.detail
    assert "tec_current_a is not mapped" in st.detail
    assert "NOT confirmed to be the right family" in st.detail


def test_defaults_to_tc720_protocol_family():
    c = LiveTETemperatureController()
    assert c.protocol_family == "tc720"
    assert c.baud_rate == 230400
    assert "TC-720" in c.protocol


def test_rejects_an_unknown_protocol_family():
    with pytest.raises(ValueError):
        LiveTETemperatureController(protocol_family="modbus")


class _FakeSerialModule:
    """Stands in for the `serial` package so connect() can be exercised without a real port. Audit fix,
    2026-11-17: connect() used to report connected=True right after serial.Serial(...) opened, with no
    check that a real TE Technology controller was actually on the other end -- a wrong device, a dead
    port, or the wrong protocol_family would all open fine and then never answer. These tests drive that
    through connect() itself (not by setting c._connected directly, like the tests above)."""
    PARITY_NONE = "N"
    STOPBITS_ONE = 1

    def __init__(self, responder):
        self.responder = responder
        self.closed = False

        module = self

        class _Serial:
            def __init__(self, port, baudrate, parity, stopbits, timeout):
                pass

            def write(self, data):
                module.last_command = data.decode("ascii")[1:3]

            def read_until(self, terminator):
                return module.responder(module.last_command)

            def close(self):
                module.closed = True

        self.Serial = _Serial


@pytest.mark.asyncio
async def test_connect_requires_a_real_identification_response_not_just_an_open_port(monkeypatch):
    """The port opens fine but nothing ever answers (e.g. the wrong protocol_family, or no controller
    at all on the other end) -- connect() must NOT report connected, and must close the port it opened."""
    c = LiveTETemperatureController()
    fake_module = _FakeSerialModule(responder=lambda cc: b"")   # no real response, ever
    monkeypatch.setitem(sys.modules, "serial", fake_module)
    await c.connect()
    assert c.connected is False
    assert c._serial is None
    assert fake_module.closed is True


@pytest.mark.asyncio
async def test_connect_reports_connected_once_identification_succeeds(monkeypatch):
    """Mirror image: the port opens AND a checksum-valid identification response comes back -> connected."""
    c = LiveTETemperatureController()
    responses = {P.COMMANDS["actual_temp_c"]["read"]: b"*00fa27^"}   # manual's 2.50 C worked example
    fake_module = _FakeSerialModule(responder=lambda cc: responses[cc])
    monkeypatch.setitem(sys.modules, "serial", fake_module)
    await c.connect()
    assert c.connected is True
    assert fake_module.closed is False


@pytest.mark.asyncio
async def test_rs485_family_parses_a_real_protocol_response_into_a_sample():
    """Same end-to-end proof as test_read_parses_a_real_protocol_response_into_a_sample, but for the
    TC-24-25-family RS-485 candidate protocol -- uses the manual's own worked INPUT1 example (address 01)."""
    c = LiveTETemperatureController(address=1, protocol_family="rs485")
    assert c.baud_rate == 9600
    c._connected = True
    responses = {
        PR.COMMANDS["actual_temp_c"]["read"]: b"*000003e8c0^",   # 100.0 (manual's own worked example)
        PR.COMMANDS["set_temp_c"]["read"]: b"*000003e8c0^",      # reuse the same canned value for simplicity
    }

    class _FakeSerial:
        def __init__(self):
            self.last_command = None

        def write(self, data):
            # packet is *AACCDDDDDDDDSS(etx); CC is chars [3:5]
            self.last_command = data.decode("ascii")[3:5]

        def read_until(self, terminator):
            return responses[self.last_command]

    c._serial = _FakeSerial()
    out = await c.read(5.0)
    assert out["t_rail_c"].value == 100.0
    assert out["tec_current_a"].value is None
