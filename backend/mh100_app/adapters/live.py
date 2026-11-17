"""LIVE adapters: configurable interfaces to real instruments. NOTHING here is verified against hardware. Each adapter reports
'disconnected' until a driver is implemented and a connection succeeds, and 'unsupported' where no protocol is documented.

Documented so far (docs/phase7 §8, observed software only): LabSpec (Horiba) Raman software with a 532/633/785 nm laser selection and a
Synapse detector; a TE Technology temperature controller on COM9, address 99 (serial). No camera model, pump protocol or pressure
transducer interface is documented. Most drivers below are therefore stubs with explicit NotImplemented behaviour.

Exception: LiveRaman (2026-11-17). Unlike the sensor bus, TE controller, and camera -- whose underlying
communication PROTOCOLS are genuinely undocumented in this repo -- the Raman path's file FORMAT is
documented (docs/integration_architecture.md Sec.1: LabSpec 6 exports .txt, tab-separated
wavenumber/intensity, to a watched folder). That is enough to implement and unit-test a real parser
against synthetic files matching the documented format, so LiveRaman is no longer a NotImplemented stub.
It still carries an explicit, unremovable caveat: it has never been run against an actual LabSpec 6
export, and the .spc (Thermo Galactic binary) export path is not implemented at all.
"""
from __future__ import annotations

from pathlib import Path

from ..models import InstrumentStatus, Kind, RamanSpectrum, Sample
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


class LiveTETemperatureController(LiveStatusMixin, SensorAdapter):
    """TE Technology controller observed on COM9, address 99 (software observation only; protocol not verified)."""
    id, name = "live-te-controller", "TE Technology controller (LIVE, observed COM9/addr 99, unverified)"
    channels = ("t_rail_c", "t_rail_setpoint_c", "tec_current_a")
    protocol = "TE Tech serial (observed COM9, address 99); command set not verified"

    def __init__(self, port: str = "COM9", address: int = 99):
        super().__init__()
        self.port, self.address = port, address

    async def connect(self):
        self._connected = False

    async def read(self, t):
        return {c: missing_sample(t, c, self.id) for c in self.channels}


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
