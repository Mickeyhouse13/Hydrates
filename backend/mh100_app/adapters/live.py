"""LIVE adapters: configurable interfaces to real instruments. NOTHING here is verified against hardware. Each adapter reports
'disconnected' until a driver is implemented and a connection succeeds, and 'unsupported' where no protocol is documented.

Two of the four adapters below remain genuine NotImplemented stubs because their communication PROTOCOLS
are undocumented anywhere findable: the sensor bus (no DAQ hardware has even been selected yet) and the
camera (model unidentified -- GenICam/UVC are candidates, not confirmed).

The other two are real, tested drivers against publicly documented formats/protocols -- NEITHER has ever
been run against actual hardware, but neither is a blind stub either:

- LiveRaman (2026-11-17): LabSpec 6's .txt export format is documented (docs/integration_architecture.md
  Sec.1, tab-separated wavenumber/intensity) -- enough to implement and unit-test a real parser against
  synthetic files matching that format. The .spc (Thermo Galactic binary) export path is not implemented.
- LiveTETemperatureController (2026-11-17): the repo had marked this controller's protocol "Modbus RTU vs
  TE Technology proprietary -- UNKNOWN". It is neither: TE Technology publishes the TC-720's actual ASCII
  hex/checksum packet protocol in its own Instruction Manual Appendix B (see `tc720_protocol.py`, verified
  byte-for-byte against the manual's own worked examples). `tec_current_a` stays unmapped -- no verified
  current-in-amps command exists in that manual.
"""
from __future__ import annotations

from pathlib import Path

from ..models import InstrumentStatus, Kind, RamanSpectrum, Sample
from . import tc720_protocol as _tc720
from .base import CameraAdapter, RamanAdapter, SensorAdapter, missing_sample


class LiveStatusMixin:
    protocol: str = "undocumented"
    unsupported: bool = True

    def status(self, now_s, stale_after_s=5.0):
        st = super().status(now_s, stale_after_s)
        if self.unsupported and not self._connected:
            st = InstrumentStatus(**{**st.model_dump(), "state": "unsupported",
                                     "detail": f"no verified driver; protocol: {self.protocol}. LIVE values are never substituted."})
        return st


class LiveSerialSensors(LiveStatusMixin, SensorAdapter):
    """Placeholder for a serial/USB DAQ (PT100 bridge, transducers, MFC read-back). Protocol undocumented in the repo."""
    id, name = "live-sensors", "Sensor acquisition (LIVE, driver not implemented)"
    channels = ("p_up_bar", "p_down_bar", "dp_mbar", "t_rail_c", "t_rail_setpoint_c", "q_ch4_sccm", "q_h2o_ul_min", "purge_slpm")
    protocol = "undocumented (DAQ not selected)"

    def __init__(self, port: str | None = None):
        super().__init__()
        self.port = port

    async def connect(self):
        self._connected = False          # a real driver would open self.port and verify an identification response

    async def read(self, t):
        return {c: missing_sample(t, c, self.id) for c in self.channels}


class LiveTETemperatureController(SensorAdapter):
    """TE Technology TC-720 controller, observed on COM9 (software observation; docs/tec_integration_decision.md
    item 4). Added 2026-11-17: the repo had marked this controller's protocol "Modbus RTU vs TE Technology
    proprietary -- UNKNOWN", but TE Technology publishes the TC-720's actual protocol in Appendix B of its
    own Instruction Manual -- a documented ASCII hex/checksum packet format over a USB virtual COM port
    (the controller's onboard FTDI chip), not Modbus at all. `tc720_protocol.py` implements that documented
    protocol and is verified byte-for-byte against the manual's own worked examples
    (backend/tests/test_tc720_protocol.py). This adapter uses it to build and parse real packets -- but has
    never been run against the real controller: `pyserial` (optional dependency) is required to actually
    open the port, and if it is not installed, or no real port responds, this stays honestly disconnected.

    `tec_current_a` is deliberately left unmapped: the manual's only power-related read (MANUAL OUTPUT PWM
    COUNT) reports a -100%..+100% power-output count, not a current in amps, and converting one to the
    other needs the supply voltage and TEC resistance, which are not verified here -- guessing that
    conversion would be worse than reporting it missing.

    The repo's prior "address 99" observation does not fit this protocol's packet structure (there is no
    address/node field; it is a direct point-to-point USB connection) and is left as an open, unexplained
    observation here -- not invented away."""
    id, name = "live-te-controller", "TE Technology TC-720 controller (LIVE, documented protocol implemented, never run against real hardware)"
    channels = ("t_rail_c", "t_rail_setpoint_c", "tec_current_a")
    protocol = "TC-720 Appendix B ASCII hex/checksum packets over USB-FTDI virtual COM port (TE Technology's own manual); NOT Modbus"
    baud_rate = 230400

    def __init__(self, port: str = "COM9", address: int = 99):
        super().__init__()
        self.port, self.address = port, address   # `address` carried forward as an observation only; unused by the documented protocol
        self._serial = None

    async def connect(self):
        try:
            import serial  # pyserial; optional dependency, not required for SIMULATION/REPLAY modes
        except ImportError:
            self._connected = False
            return
        try:
            self._serial = serial.Serial(self.port, baudrate=self.baud_rate, parity=serial.PARITY_NONE,
                                          stopbits=serial.STOPBITS_ONE, timeout=1.0)
            self._connected = True
        except Exception:
            self._connected = False
            self._serial = None

    async def disconnect(self):
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception:
                pass
            self._serial = None
        self._connected = False

    def status(self, now_s, stale_after_s=5.0):
        st = super().status(now_s, stale_after_s)
        return InstrumentStatus(**{**st.model_dump(), "detail": (
            "packet encode/decode implemented against TE Technology's own published TC-720 protocol "
            "(Appendix B), verified byte-for-byte against the manual's worked examples -- NEVER run "
            "against the real controller. tec_current_a is not mapped (no verified current-in-amps "
            "command exists in the manual).")})

    def _query(self, command_code: str):
        """Send a query packet and parse the response. Returns None (never raises) on any I/O or protocol
        failure, so a transient serial glitch reports 'missing' for that sample rather than crashing the
        whole read."""
        if self._serial is None:
            return None
        try:
            self._serial.write(_tc720.encode_query(command_code).encode("ascii"))
            raw = self._serial.read_until(_tc720.ACK.encode("ascii"))
            resp = _tc720.decode_response(raw.decode("ascii"))
            if not resp.checksum_ok:
                return None
            return resp.scaled()
        except Exception:
            return None

    async def read(self, t):
        if not self._connected:
            return {c: missing_sample(t, c, self.id) for c in self.channels}
        out = {}
        t_actual = self._query(_tc720.COMMANDS["actual_temp_c"]["read"])
        out["t_rail_c"] = (Sample(t_s=t, channel="t_rail_c", value=t_actual, kind=Kind.MEASURED, source=self.id)
                           if t_actual is not None else missing_sample(t, "t_rail_c", self.id))
        t_set = self._query(_tc720.COMMANDS["set_temp_c"]["readback"])
        out["t_rail_setpoint_c"] = (Sample(t_s=t, channel="t_rail_setpoint_c", value=t_set, kind=Kind.MEASURED, source=self.id)
                                     if t_set is not None else missing_sample(t, "t_rail_setpoint_c", self.id))
        # no verified current-in-amps command (see class docstring) -- always reported missing, never guessed
        out["tec_current_a"] = missing_sample(t, "tec_current_a", self.id)
        if t_actual is not None or t_set is not None:
            self.last_update_s = t
        return out


class LiveCamera(LiveStatusMixin, CameraAdapter):
    id, name = "live-camera", "Microscope camera (LIVE, model unknown)"
    protocol = "undocumented (camera not identified; GenICam/UVC candidates)"

    async def connect(self):
        self._connected = False

    async def frame(self, t):
        return None


class LiveRaman(RamanAdapter):
    """Watches a folder for LabSpec 6 .txt exports (docs/integration_architecture.md Sec.1) and parses the
    documented tab-separated wavenumber/intensity format into a RamanSpectrum. This is a real, testable
    parser/file-watcher -- NOT a NotImplemented stub like the other LIVE adapters in this module -- but it
    has never been run against a real LabSpec 6 export, only against synthetic .txt files matching the
    documented format (backend/tests/test_live_raman_adapter.py). `.spc` exports are not supported: no
    parsing library decision has been made for that binary format, so files with that extension are
    ignored by the default `pattern`."""
    id, name = "live-raman", "Raman (LabSpec export watch folder, LIVE, parser implemented but unvalidated against real hardware)"
    protocol = "file export from LabSpec 6 (.txt, tab-separated wavenumber/intensity, docs/integration_architecture.md Sec.1); .spc not implemented"

    def __init__(self, watch_dir: str | Path | None = None, pattern: str = "*.txt"):
        super().__init__()
        self.watch_dir = Path(watch_dir) if watch_dir else None
        self.pattern = pattern

    async def connect(self):
        self._connected = self.watch_dir is not None and self.watch_dir.is_dir()

    def status(self, now_s, stale_after_s=5.0):
        st = super().status(now_s, stale_after_s)
        return InstrumentStatus(**{**st.model_dump(), "detail": (
            "file parser implemented against the DOCUMENTED .txt export format "
            "(docs/integration_architecture.md Sec.1) -- never run against a real LabSpec 6 export; "
            "validated only against synthetic .txt files in the matching unit test. .spc exports are "
            "not supported.")})

    def _latest_file(self) -> Path | None:
        if not self._connected or self.watch_dir is None:
            return None
        files = sorted(self.watch_dir.glob(self.pattern), key=lambda p: p.stat().st_mtime)
        return files[-1] if files else None

    @staticmethod
    def _parse_txt(path: Path) -> tuple[list[float], list[float]]:
        """Parse LabSpec 6's documented export: one tab-separated (or whitespace-separated)
        wavenumber/intensity pair per line. LabSpec's exact header text is not documented in this repo, so
        non-numeric lines (headers, blank lines, comments) are skipped rather than raising."""
        x: list[float] = []
        y: list[float] = []
        for line in path.read_text().splitlines():
            parts = line.strip().split("\t")
            if len(parts) != 2:
                parts = line.strip().split()
            if len(parts) != 2:
                continue
            try:
                xi, yi = float(parts[0]), float(parts[1])
            except ValueError:
                continue
            x.append(xi)
            y.append(yi)
        return x, y

    async def spectrum(self, t):
        p = self._latest_file()
        if p is None:
            return None
        x, y = self._parse_txt(p)
        if not x:
            return None
        self.last_update_s = t
        return RamanSpectrum(t_s=p.stat().st_mtime, x_cm1=x, y=y, kind=Kind.MEASURED, source=self.id)


class LiveCompositeSensors(SensorAdapter):
    """Merges multiple LIVE sensor adapters into the single `SensorAdapter` TelemetryBus expects
    (telemetry.py's `_loop` calls exactly one `self.sensors.read(t)`). Added 2026-11-17 alongside
    LiveTETemperatureController becoming a real driver: `LiveSerialSensors`' channel list
    (p_up_bar/p_down_bar/dp_mbar/t_rail_c/t_rail_setpoint_c/q_ch4_sccm/q_h2o_ul_min/purge_slpm) overlaps
    the TE controller's (t_rail_c/t_rail_setpoint_c/tec_current_a) -- this composite lets the now-real
    TC-720 driver's values for those two shared channels take priority, while the still-genuinely-stubbed
    DAQ channels (no hardware selected yet) keep reporting honestly missing from LiveSerialSensors."""
    id, name = "live-sensors-composite", "Composite LIVE sensor bus (TE controller + placeholder DAQ)"

    def __init__(self, members: tuple):
        super().__init__()
        self.members = members
        self.channels = tuple(dict.fromkeys(c for m in self.members for c in m.channels))   # de-duplicated, order-preserving

    async def connect(self):
        for m in self.members:
            await m.connect()
        self._connected = any(m.connected for m in self.members)

    async def read(self, t):
        out: dict[str, Sample] = {}
        for m in self.members:   # later members' values win on overlapping channels
            out.update(await m.read(t))
        return out
