"""Read-only reader for the desktop controller's CSV feeds (Controller/feed.py).

The desktop controller owns the three serial ports and writes temperature.csv, pump.csv and flow.csv. The web
app never opens those ports when MH100_LIVE_CONTROLLER_FEED is set. Temperature goes through the existing TE log
reader (so the run record keeps every row); pump and flow report the newest complete row.

A reading older than `stale_after_s` by its own timestamp is STALE, so a closed controller never looks live.
"""
from __future__ import annotations

import csv
import math
import time
from pathlib import Path
from typing import Callable, Mapping

from ..lab_bridge import ENV, bridge_folder, instrument_descriptions  # noqa: F401
from ..models import InstrumentStatus, Quality, Kind, Sample
from .base import SensorAdapter, missing_sample
from .bronkhorst import BRONKHORST_CHANNELS
from .phd_ultra import CH_RECEIVED, PUMP_CHANNELS
from .te_log import CH_CONTROL, CH_SETPOINT, LiveTELogReader, TeLogConfig, parse_timestamp

CONFLICTS = ("MH100_LIVE_PHD_PORT", "MH100_LIVE_BRONKHORST_PORT", "MH100_LIVE_TE_CONTROLLER_PORT",
             "MH100_LIVE_TE_LOG_PATH")
STALE_AFTER_S = 10.0
TAIL_BYTES = 4096
TE_STATE_CHANNELS = ("te_output_on", "te_output_power_pct", "te_alarm_count")
CH_RATE_SET = "pump_infuse_rate_set_ul_min"


class ControllerFeedConfigError(ValueError):
    pass


class LiveControllerFeed(SensorAdapter):
    kind = "sensor"

    def __init__(self, path: str | Path, channels: tuple, *, stale_after_s: float = STALE_AFTER_S,
                 wall: Callable[[], float] = time.time):
        super().__init__()
        self.path = Path(path)
        self.channels = channels
        self.id = f"live-controller-{self.path.stem}"
        self.name = f"Desktop controller feed ({self.path.name}, read-only)"
        self.source = f"controller-feed:{self.path.name}"
        self.stale_after_s, self._wall = stale_after_s, wall
        self._row: dict | None = None
        self._received = 0.0
        self.last_error: str | None = None

    async def connect(self):
        self._connected = self.path.is_file()

    def _latest(self) -> dict:
        with open(self.path, "rb") as handle:
            header = handle.readline()
            data_start = handle.tell()
            handle.seek(0, 2)
            base = max(data_start, handle.tell() - TAIL_BYTES)
            handle.seek(base)
            tail = handle.read()
        # Only newline-terminated rows count; a half-written last line is ignored.
        lines = tail.split(b"\n")[:-1]
        if not lines:
            raise ValueError("no complete data row yet")
        names, cells = (next(csv.reader([raw.decode("utf-8").strip()])) for raw in (header, lines[-1]))
        if len(names) != len(cells):
            raise ValueError("row does not match the header")
        return dict(zip(names, cells))

    async def read(self, t_s):
        try:
            row = self._latest()
            self.last_error = None
        except (OSError, ValueError, StopIteration) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            row = None
        if row is not None and row != self._row:
            self._row, self._received = row, self._wall()
            self.last_update_s = t_s
        samples = self._samples(t_s)
        self._connected = row is not None and any(s.quality == Quality.OK for s in samples.values())
        return samples

    def _samples(self, t_s) -> dict[str, Sample]:
        out = {ch: missing_sample(t_s, ch, self.source) for ch in self.channels}
        if self._row is None:
            return out
        stamp = parse_timestamp(self._row.get("time", ""), None, None)
        if stamp is None:
            self.last_error = "row has no timestamp with a time zone"
            return out
        fresh = self.last_error is None and self._wall() - stamp <= self.stale_after_s
        for ch in self.channels:
            try:
                value = stamp if ch == CH_RECEIVED else float(self._row.get(ch, ""))
            except ValueError:
                continue
            if math.isfinite(value):
                out[ch] = Sample(t_s=t_s, channel=ch, value=value, kind=Kind.MEASURED,
                                 quality=Quality.OK if fresh else Quality.STALE, source=self.source,
                                 received_unix_s=self._received, source_unix_s=stamp)
        return out

    def status(self, now_s, stale_after_s=5.0):
        st = super().status(now_s, stale_after_s)
        detail = "read-only file feed; the desktop controller owns the serial port"
        if self.last_error:
            detail += f"; last error: {self.last_error}"
        return InstrumentStatus(**{**st.model_dump(), "detail": detail})


class ControllerTemperatureFeed(LiveTELogReader):
    """The TE log reader on the controller's temperature feed, described as what it is."""

    def __init__(self, cfg: TeLogConfig, **kwargs):
        super().__init__(cfg, **kwargs)
        self.name = f"Desktop controller feed ({self.path.name}, read-only)"

    def status(self, now_s, stale_after_s=5.0):
        st = super().status(now_s, stale_after_s)
        detail = "read-only file feed; the desktop controller owns the serial port"
        if self.last_error:
            detail += f"; last error: {self.last_error}"
        return InstrumentStatus(**{**st.model_dump(), "detail": detail})


def controller_feed_members(env: Mapping[str, str], checkpoint_dir: str) -> list | None:
    """The three feed readers when MH100_LIVE_CONTROLLER_FEED names the controller's feed folder, else None."""
    folder = (env.get(ENV) or "").strip()
    if not folder:
        return None
    clashes = [name for name in CONFLICTS if (env.get(name) or "").strip()]
    if clashes:
        raise ControllerFeedConfigError(
            f"{ENV} means the desktop controller owns the instruments; unset " + ", ".join(clashes))
    root = Path(folder)
    Path(checkpoint_dir).mkdir(parents=True, exist_ok=True)
    temperature = TeLogConfig(str(root / "temperature.csv"), "time", CH_CONTROL, CH_SETPOINT,
                              stale_after_s=STALE_AFTER_S,
                              checkpoint_path=str(Path(checkpoint_dir) / "te_log_checkpoint.json"))
    return [ControllerTemperatureFeed(temperature),
            LiveControllerFeed(root / "temperature.csv", TE_STATE_CHANNELS),
            LiveControllerFeed(root / "pump.csv", (*PUMP_CHANNELS, CH_RATE_SET)),
            LiveControllerFeed(root / "flow.csv", BRONKHORST_CHANNELS)]


# What the bridge delivers, per instrument. Units come from the channel registry.
FEED_CHANNELS = {
    "temperature": (CH_CONTROL, CH_SETPOINT, *TE_STATE_CHANNELS),
    "pump": (*PUMP_CHANNELS, CH_RATE_SET),
    "flow": BRONKHORST_CHANNELS,
}
