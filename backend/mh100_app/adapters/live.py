"""LIVE adapters: configurable interfaces to real instruments. NOTHING here is verified against hardware. Each adapter reports
'disconnected' until a driver is implemented and a connection succeeds, and 'unsupported' where no protocol is documented.

Documented so far (docs/phase7 §8, observed software only): LabSpec (Horiba) Raman software with a 532/633/785 nm laser selection and a
Synapse detector; a TE Technology temperature controller on COM9, address 99 (serial). No camera model, pump protocol or pressure
transducer interface is documented. Drivers are therefore stubs with explicit NotImplemented behaviour.
"""
from __future__ import annotations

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


class LiveRaman(LiveStatusMixin, RamanAdapter):
    id, name = "live-raman", "Raman (LabSpec export watch folder, LIVE, unverified)"
    protocol = "file export from LabSpec (folder watch); not verified"

    def __init__(self, watch_dir: str | None = None):
        super().__init__()
        self.watch_dir = watch_dir

    async def connect(self):
        self._connected = False

    async def spectrum(self, t):
        return None
