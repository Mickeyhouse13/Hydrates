"""Instrument adapter interfaces. A LIVE adapter must implement these against real hardware; until then the LIVE registry reports
'unsupported' or 'disconnected' and never fabricates values."""
from __future__ import annotations

import abc
import time

import numpy as np

from ..models import InstrumentStatus, Kind, Quality, RamanSpectrum, Sample


class Adapter(abc.ABC):
    id: str = "adapter"
    name: str = "adapter"
    kind: str = "sensor"
    data_kind: Kind = Kind.MEASURED

    def __init__(self):
        self.last_update_s: float | None = None
        self._connected = False

    @abc.abstractmethod
    async def connect(self) -> None: ...

    async def disconnect(self) -> None:
        self._connected = False

    @property
    def connected(self) -> bool:
        return self._connected

    def status(self, now_s: float, stale_after_s: float = 5.0) -> InstrumentStatus:
        stale = self.last_update_s is not None and (now_s - self.last_update_s) > stale_after_s
        state = "connected" if self._connected else "disconnected"
        return InstrumentStatus(id=self.id, name=self.name, kind=self.kind, state=state, last_update_s=self.last_update_s, stale=stale)


class SensorAdapter(Adapter):
    """Returns Samples for one or more channels at a time t_s."""
    channels: tuple[str, ...] = ()

    @abc.abstractmethod
    async def read(self, t_s: float) -> dict[str, Sample]: ...


class CameraAdapter(Adapter):
    kind = "camera"
    fps: float = 10.0
    um_per_px: float | None = None
    um_per_px_sigma: float | None = None

    @abc.abstractmethod
    async def frame(self, t_s: float) -> tuple[np.ndarray, dict] | None:
        """Return (grayscale uint8 HxW frame, meta) or None if no frame is available."""


class RamanAdapter(Adapter):
    kind = "raman"

    @abc.abstractmethod
    async def spectrum(self, t_s: float) -> RamanSpectrum | None: ...


def missing_sample(t_s: float, channel: str, source: str, kind: Kind = Kind.MEASURED, quality: Quality = Quality.MISSING) -> Sample:
    return Sample(t_s=t_s, channel=channel, value=None, kind=kind, quality=quality, source=source)


def now_s() -> float:
    return time.monotonic()
