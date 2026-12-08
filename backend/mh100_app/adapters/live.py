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
- LiveTETemperatureController (2026-11-17, revised same day): the repo had marked this controller's
  protocol "Modbus RTU vs TE Technology proprietary -- UNKNOWN". It is neither Modbus nor unknown, but it
  is also NOT settled to one single protocol: TE Technology publishes two real candidate protocols for two
  different controller families it sells (`tc720_protocol.py` for the TC-720's USB packets; a second
  `te_rs485_protocol.py` for the TC-24-25 family's RS-485 packets, added once this repo's own "observed
  address 99" note turned out to exactly match that family's documented jumper-set setup address -- a match
  the TC-720's addressless USB protocol cannot offer). Both are real, tested implementations of real
  manufacturer-documented protocols; which one the physical unit in the lab actually speaks is settled by
  a one-glance physical check (nameplate, or USB-B vs RS-485 terminal on the rear panel), not by a lab
  measurement -- see either protocol module's docstring. This adapter defaults to the TC-720 family and
  accepts `protocol_family="rs485"` to switch, rather than silently assuming one is correct. `tec_current_a`
  stays unmapped either way -- no verified current-in-amps command exists in either manual.
"""
from __future__ import annotations

from pathlib import Path
import csv
import math
import time
from collections import deque

from ..models import InstrumentStatus, Kind, Quality, RamanSpectrum, Sample
from . import tc720_protocol as _tc720
from . import te_rs485_protocol as _rs485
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




class LiveLabviewCsvBridge(LiveSerialSensors):
    """Read-only, opt-in LabVIEW CSV export bridge; no DAQ, pump or valve commands.

    The export MUST use the canonical MH-100 channel IDs in its header and
    include a t_s column. This is a contract implementation against files,
    not evidence the installed NI/LabVIEW system exports them. Each sample
    retains MEASURED kind only when the operator points this at a real source.
    Tests use a synthetic file fixture, never hardware.
    """
    id = "live-labview-csv"
    name = "LabVIEW CSV read-only bridge (real source unvalidated)"
    protocol = "poll LabVIEW file; canonical MH-100 channel column names; no hardware commands"
    channels = LiveSerialSensors.channels + ("t_hot_c", "t_coolant_in_c", "enclosure_dewpoint_c")

    def __init__(self, path: str | Path, stale_file_after_s: float = 5.0, extra_channels: tuple[str, ...] = ()):
        super().__init__()
        # Extra canonical channels this export may also carry (e.g. the PHD ULTRA pump channels when LabVIEW
        # owns the pump's COM port); the class-level tuple is not mutated.
        self.channels = tuple(dict.fromkeys(type(self).channels + tuple(extra_channels)))
        self.path = Path(path)
        self.stale_file_after_s = stale_file_after_s
        self._header: list[str] = []

    async def connect(self):
        try:
            with self.path.open("r", encoding="utf-8-sig", newline="") as f:
                columns = next(csv.reader(f), [])
            self._header = columns
            self._connected = ("t_s" in columns and
                               any(ch in columns for ch in self.channels) and
                               len(columns) == len(set(columns)))
        except (OSError, csv.Error):
            self._connected = False

    def status(self, now_s, stale_after_s=5.0):
        st = super().status(now_s, stale_after_s)
        return InstrumentStatus(**{**st.model_dump(), "detail": (
            f"Read-only CSV bridge at {self.path.name}; the existence of a file does "
            "NOT verify NI acquisition, sensor calibration, provenance or hardware safety. "
            "Values older than the configured file-freshness limit are STALE. "
            f"Configured format columns: {','.join(self._header)}.")})

    async def read(self, t):
        if not self._connected:
            await self.connect()
        out = {ch: missing_sample(t, ch, self.id) for ch in self.channels}
        if not self._connected:
            return out
        try:
            if self.path.stat().st_size > 100 * 1024 * 1024:
                # Avoid unbounded sequential scans on uncontrolled acquisition files.
                return out
            age_s = max(0.0, time.time() - self.path.stat().st_mtime)
            # Tail a bounded amount of data; tolerate an in-progress partial last line.
            with self.path.open("r", encoding="utf-8-sig", newline="") as stream:
                header = next(csv.reader(stream), [])
                if header != self._header:
                    self._connected = False
                    return out
                tail = deque(stream, maxlen=5)
            candidate = None
            for line in reversed(tail):
                parsed = next(csv.reader([line]), [])
                if len(parsed) != len(self._header):
                    continue
                row = dict(zip(self._header, parsed))
                try:
                    source_t = float(row["t_s"])
                    if not math.isfinite(source_t) or source_t < 0:
                        continue
                except (TypeError, ValueError, KeyError):
                    continue
                candidate = row
                break
            if candidate is None:
                return out
            quality = Quality.STALE if age_s > self.stale_file_after_s else Quality.OK
            for channel in self.channels:
                raw = candidate.get(channel)
                if raw is None or not raw.strip():
                    continue
                try:
                    value = float(raw)
                    if not math.isfinite(value):
                        continue
                except (TypeError, ValueError):
                    continue
                out[channel] = Sample(t_s=t, channel=channel, value=value,
                                      kind=Kind.MEASURED, quality=quality, source=self.id)
            if quality == Quality.OK:
                self.last_update_s = t
        except (OSError, csv.Error):
            self._connected = False
        return out

class LiveTETemperatureController(SensorAdapter):
    """TE Technology temperature controller, observed on COM9, address 99 (software observation;
    docs/tec_integration_decision.md item 4). Added 2026-11-17, revised the same day: the repo had marked
    this controller's protocol "Modbus RTU vs TE Technology proprietary -- UNKNOWN". It is neither, but it
    is also not settled to a single family -- TWO real, manufacturer-documented protocols are implemented
    as candidates:

    - `protocol_family="tc720"` (default): the TC-720's USB packet protocol (Appendix B of its own
      Instruction Manual) -- `tc720_protocol.py`, verified byte-for-byte against that manual's worked
      examples. Point-to-point, no address field.
    - `protocol_family="rs485"`: the TC-24-25 family's RS-485 packet protocol (Appendix F of its own
      Operation Manual) -- `te_rs485_protocol.py`, likewise verified byte-for-byte. Multi-drop, addressed
      (the `address` constructor argument is actually used by the wire protocol here, unlike for "tc720"
      below); this family's manual documents "99" as a specific jumper-set setup address, which is a
      better fit for this repo's own "observed address 99" note than the TC-720's addressless protocol is.

    Neither family is picked by this adapter on its own -- which one the physical unit in the lab actually
    speaks is a one-glance physical check (nameplate, or USB-B vs RS-485 screw terminal on the rear panel),
    not something this code can determine, so the caller must say which with `protocol_family`. Both
    implementations have never been run against the real controller: `pyserial` (optional dependency) is
    required to actually open the port, and if it is not installed, or no real port responds, this stays
    honestly disconnected either way.

    `tec_current_a` is deliberately left unmapped for both families: neither manual documents a verified
    current-in-amps read (the TC-720's only power-related read is a -100%..+100% PWM duty-cycle count, not
    a current; the TC-24-25 family's full command table has not been transcribed into this repo at all) --
    guessing that conversion would be worse than reporting it missing."""
    id, name = "live-te-controller", "TE Technology temperature controller (LIVE, two candidate protocols implemented, never run against real hardware)"
    channels = ("t_rail_c", "t_rail_setpoint_c", "tec_current_a")
    BAUD_RATE_BY_FAMILY = {"tc720": 230400, "rs485": 9600}

    def __init__(self, port: str = "COM9", address: int = 99, protocol_family: str = "tc720"):
        super().__init__()
        if protocol_family not in self.BAUD_RATE_BY_FAMILY:
            raise ValueError(f"unknown protocol_family {protocol_family!r}; expected 'tc720' or 'rs485'")
        self.port, self.address, self.protocol_family = port, address, protocol_family
        self.baud_rate = self.BAUD_RATE_BY_FAMILY[protocol_family]
        self._serial = None

    @property
    def protocol(self) -> str:
        if self.protocol_family == "tc720":
            return "TC-720 Appendix B ASCII hex/checksum packets over USB-FTDI virtual COM port (TE Technology's own manual); NOT Modbus"
        return "TC-24-25-family Appendix F ASCII hex/checksum RS-485 packets, addressed (TE Technology's own manual); NOT Modbus"

    async def connect(self):
        try:
            import serial  # pyserial; optional dependency, not required for SIMULATION/REPLAY modes
        except ImportError:
            self._connected = False
            return
        try:
            self._serial = serial.Serial(self.port, baudrate=self.baud_rate, parity=serial.PARITY_NONE,
                                          stopbits=serial.STOPBITS_ONE, timeout=1.0)
        except Exception:
            self._connected = False
            self._serial = None
            return
        # Identification handshake (audit fix, 2026-11-17): opening the serial port only proves a COM
        # port exists at that name/baud -- it says nothing about whether a TE Technology controller
        # speaking this protocol_family is actually on the other end. A different device, a dead port,
        # or the wrong protocol_family would all open the port fine and then never answer a real query.
        # Only report connected once a checksum-valid response actually comes back; this._query() does
        # not check self._connected, so it is safe to call before it is set.
        commands = _tc720.COMMANDS if self.protocol_family == "tc720" else _rs485.COMMANDS
        identified = self._query(commands["actual_temp_c"]["read"]) is not None
        self._connected = identified
        if not identified:
            try:
                self._serial.close()
            except Exception:
                pass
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
            f"packet encode/decode implemented against TE Technology's own published {self.protocol_family} "
            "protocol, verified byte-for-byte against the manual's worked examples -- NEVER run against "
            "the real controller, and NOT confirmed to be the right family for this unit (see class "
            "docstring: a one-glance physical check, not a lab measurement, settles that). tec_current_a "
            "is not mapped (no verified current-in-amps command exists in either manual).")})

    def _query(self, command_code: str):
        """Send a query packet and parse the response. Returns None (never raises) on any I/O or protocol
        failure, so a transient serial glitch reports 'missing' for that sample rather than crashing the
        whole read."""
        if self._serial is None:
            return None
        try:
            if self.protocol_family == "tc720":
                self._serial.write(_tc720.encode_query(command_code).encode("ascii"))
                raw = self._serial.read_until(_tc720.ACK.encode("ascii"))
                resp = _tc720.decode_response(raw.decode("ascii"))
            else:
                self._serial.write(_rs485.encode_query(f"{self.address:02x}", command_code).encode("ascii"))
                raw = self._serial.read_until(_rs485.ACK.encode("ascii"))
                resp = _rs485.decode_response(raw.decode("ascii"))
            if not resp.checksum_ok:
                return None
            return resp.scaled()
        except Exception:
            return None

    async def read(self, t):
        if not self._connected:
            return {c: missing_sample(t, c, self.id) for c in self.channels}
        commands = _tc720.COMMANDS if self.protocol_family == "tc720" else _rs485.COMMANDS
        actual_read = commands["actual_temp_c"]["read"]
        set_read = commands["set_temp_c"]["readback"] if self.protocol_family == "tc720" else commands["set_temp_c"]["read"]
        out = {}
        t_actual = self._query(actual_read)
        out["t_rail_c"] = (Sample(t_s=t, channel="t_rail_c", value=t_actual, kind=Kind.MEASURED, source=self.id)
                           if t_actual is not None else missing_sample(t, "t_rail_c", self.id))
        t_set = self._query(set_read)
        out["t_rail_setpoint_c"] = (Sample(t_s=t, channel="t_rail_setpoint_c", value=t_set, kind=Kind.MEASURED, source=self.id)
                                     if t_set is not None else missing_sample(t, "t_rail_setpoint_c", self.id))
        # no verified current-in-amps command for either family (see class docstring) -- always reported missing, never guessed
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




class LiveImageDirectoryCamera(CameraAdapter):
    """Read-only LabSpec image-export folder. No camera API, shutter or laser control.

    A time-tagged image file can supply a frame but not proof that hardware is
    calibrated, synchronized, or even connected to a real microscope.
    Camera pixel calibration stays None until explicitly documented.
    """
    id, name = "live-labspec-images", "LabSpec image export directory (LIVE, hardware unvalidated)"
    protocol = "read-only exported PNG/TIF/JPG files (not hardware camera driver)"
    fps = 1.0
    EXTENSIONS = (".png", ".tif", ".tiff", ".jpg", ".jpeg")

    def __init__(self, directory: str | Path, um_per_px: float | None = None,
                 sigma_um_per_px: float | None = None, max_age_s: float = 10.0):
        super().__init__()
        self.directory = Path(directory)
        if ((um_per_px is None) != (sigma_um_per_px is None)
                or (um_per_px is not None and (um_per_px <= 0 or sigma_um_per_px <= 0))):
            raise ValueError("Both positive um/px and its uncertainty must be explicitly supplied together")
        self.um_per_px = um_per_px
        self.um_per_px_sigma = sigma_um_per_px
        self.max_age_s = max_age_s

    async def connect(self):
        self._connected = self.directory.is_dir()

    def status(self, now_s, stale_after_s=5.0):
        st = super().status(now_s, stale_after_s)
        return InstrumentStatus(**{**st.model_dump(), "detail": (
            "Read-only exported image files; real HORIBA camera integration NOT verified. "
            "No camera frames or µm/px values are invented. Frame timestamps are HOST READ "
            f"times, not LabSpec exposure triggers. Pixel calibration: {self.um_per_px}, "
            f"uncertainty: {self.um_per_px_sigma}.")})

    async def frame(self, t):
        if not self._connected:
            await self.connect()
        if not self._connected:
            return None
        try:
            files = [p for p in self.directory.iterdir()
                     if p.is_file() and p.suffix.lower() in self.EXTENSIONS]
            if not files:
                return None
            latest = max(files, key=lambda p: p.stat().st_mtime)
            modified = latest.stat().st_mtime
            age_s = max(0.0, time.time() - modified)
            # Avoid decoding partial writes; don't recycle a stale still image as LIVE.
            if not 0.2 <= age_s <= self.max_age_s:
                return None
            from PIL import Image
            import numpy as np
            with Image.open(latest) as source:
                gray = np.asarray(source.convert("L"), dtype=np.uint8).copy()
            if gray.ndim != 2 or gray.size == 0:
                return None
            self.last_update_s = t
            return gray, {
                "t_s": t, "kind": "measured", "source": self.id,
                "file": latest.name, "file_mtime_unix_s": modified,
                "timestamp_source": "host_read_time_not_lab_hardware_trigger",
                "um_per_px": self.um_per_px,
                "um_per_px_sigma": self.um_per_px_sigma,
            }
        except (OSError, ValueError):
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

    def __init__(self, watch_dir: str | Path | None = None, pattern: str = "*.txt",
                 max_file_age_s: float = 120.0):
        super().__init__()
        self.watch_dir = Path(watch_dir) if watch_dir else None
        self.pattern = pattern
        self.max_file_age_s = max_file_age_s
        self._last_file_mtime: float | None = None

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
            if not (math.isfinite(xi) and math.isfinite(yi)):
                continue
            x.append(xi)
            y.append(yi)
        return x, y

    async def spectrum(self, t):
        p = self._latest_file()
        if p is None:
            return None
        try:
            mtime = p.stat().st_mtime
            if not 0 <= time.time() - mtime <= self.max_file_age_s:
                return None
            x, y = self._parse_txt(p)
        except (OSError, ValueError):
            return None
        if len(x) < 2:
            return None
        if mtime != self._last_file_mtime:
            self.last_update_s = t
            self._last_file_mtime = mtime
        # t_s is relative host observation time, not Unix file mtime or laser exposure time.
        return RamanSpectrum(t_s=t, x_cm1=x, y=y, kind=Kind.MEASURED,
                             source=self.id, source_file_mtime_unix_s=mtime,
                             timestamp_source="host_poll_relative_and_file_mtime_not_hardware_trigger")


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
