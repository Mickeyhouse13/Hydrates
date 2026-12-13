"""Read-only reader for the desktop controller's CSV feeds (Controller/feed.py).

The desktop controller owns the three serial ports and writes temperature.csv, pump.csv and flow.csv. The web
app never opens those ports when MH100_LIVE_CONTROLLER_FEED is set. Each feed reports its newest complete row; a blank
cell (e.g. the control temperature during an open-sensor alarm) is a missing reading, not the previous value.

A reading older than `stale_after_s` by its own timestamp is STALE, so a closed controller never looks live.

Timing (mh100_app/clock.py): each row's read_seq numbers the reading, so a row seen again on the next tick is marked
`repeat` and is never counted as a new reading. host_qpc_s is when the Lab Controller received it; the stage purge
controller also reports its own acquisition time (acq_qpc_s), which then is the sample's time basis.
"""
from __future__ import annotations

import csv
import math
import time
from pathlib import Path
from typing import Callable, Mapping

from .. import clock
from ..channels import CHANNELS
from ..lab_bridge import ENV, bridge_folder, instrument_descriptions  # noqa: F401
from ..models import InstrumentStatus, Quality, Kind, Sample
from .base import SensorAdapter, missing_sample
from .bronkhorst import BRONKHORST_CHANNELS
from .phd_ultra import CH_RECEIVED, PUMP_CHANNELS
from .te_log import CH_CONTROL, CH_SETPOINT, parse_timestamp

CONFLICTS = ("MH100_LIVE_PHD_PORT", "MH100_LIVE_BRONKHORST_PORT", "MH100_LIVE_TE_CONTROLLER_PORT",
             "MH100_LIVE_TE_LOG_PATH")
STALE_AFTER_S = 10.0
TAIL_BYTES = 4096
TE_STATE_CHANNELS = ("te_output_on", "te_output_power_pct", "te_alarm_count", "capillary_wall_c")
CH_RATE_SET = "pump_infuse_rate_set_ul_min"
PURGE_CHANNELS = ("stage_block_surface_c", "stage_surface_2_c", "stage_surface_3_c", "enclosure_air_c",
                  "enclosure_rh_pct", "enclosure_dewpoint_c", "enclosure_frostpoint_c", "room_air_c", "room_rh_pct",
                  "room_dewpoint_c", "stage_min_margin_k", "stage_margin_unc_k", "stage_margin_probe", "purge_slpm",
                  "purge_valve_cmd", "purge_flow_confirmed", "purge_mode_code", "purge_phase_code", "purge_fault_mask",
                  "purge_fault_count", "purge_dry", "purge_host_lost")


INTERLOCK_CHANNELS = ("interlock_armed", "interlock_tripped", "interlock_alarm_count")


def _number(row: dict, key: str) -> float | None:
    try:
        value = float(row.get(key, ""))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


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
        self._last_key: tuple | None = None  # (read_seq, host_qpc_s) of the previous tick's row
        self._qpc = clock.qpc_s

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
        timing = self._timing(stamp)
        for ch in self.channels:
            try:
                value = stamp if ch == CH_RECEIVED else float(self._row.get(ch, ""))
            except ValueError:
                continue
            if math.isfinite(value):
                definition = CHANNELS.get(ch)
                out[ch] = Sample(t_s=t_s, channel=ch, value=value, kind=Kind.MEASURED,
                                 quality=Quality.OK if fresh else Quality.STALE, source=self.source,
                                 received_unix_s=self._received, unit=definition.unit if definition else None,
                                 **timing)
        return out

    def _timing(self, stamp: float) -> dict:
        """When this reading was taken and received, and whether an earlier tick already had it."""
        row = self._row or {}
        seq = _number(row, "read_seq")
        received, acquired = _number(row, "host_qpc_s"), _number(row, "acq_qpc_s")
        device_ms = _number(row, "device_ms")
        # The same number AND receipt time: a restarted Lab Controller counts from 1 again, so the number alone could
        # match an earlier, different reading.
        key = (seq, received)
        repeat = None if seq is None else key == self._last_key
        self._last_key = key
        basis = "device_acquisition" if acquired is not None else "host_receipt"
        # the acquisition on the wall clock: the receipt time less the time between acquisition and receipt
        source_unix = stamp - (received - acquired) if acquired is not None and received is not None else stamp
        latency = delayed = None
        if repeat is False:
            taken = acquired if acquired is not None else received
            if taken is not None:
                latency = max(0.0, self._qpc() - taken)
                delayed = latency > clock.DELAYED_AFTER_S
        return {"source_unix_s": source_unix, "timestamp_basis": basis, "received_qpc_s": received,
                "acquired_qpc_s": acquired, "device_time_ms": None if device_ms is None else int(device_ms),
                "clock_unc_ms": _number(row, "clock_unc_ms"), "read_seq": None if seq is None else int(seq),
                "repeat": repeat, "latency_s": latency, "delayed": delayed}

    def status(self, now_s, stale_after_s=5.0):
        st = super().status(now_s, stale_after_s)
        detail = "read-only file feed; the desktop controller owns the serial port"
        if self.last_error:
            detail += f"; last error: {self.last_error}"
        return InstrumentStatus(**{**st.model_dump(), "detail": detail})


def controller_feed_members(env: Mapping[str, str]) -> list | None:
    """The feed readers when MH100_LIVE_CONTROLLER_FEED names the controller's feed folder, else None."""
    folder = (env.get(ENV) or "").strip()
    if not folder:
        return None
    clashes = [name for name in CONFLICTS if (env.get(name) or "").strip()]
    if clashes:
        raise ControllerFeedConfigError(
            f"{ENV} means the desktop controller owns the instruments; unset " + ", ".join(clashes))
    root = Path(folder)
    return [LiveControllerFeed(root / f"{name}.csv", channels) for name, channels in FEED_CHANNELS.items()]


# What the bridge delivers, per instrument. Units come from the channel registry.
FEED_CHANNELS = {
    "temperature": (CH_CONTROL, CH_SETPOINT, *TE_STATE_CHANNELS),
    "pump": (*PUMP_CHANNELS, CH_RATE_SET),
    "flow": BRONKHORST_CHANNELS,
    "purge": PURGE_CHANNELS,
    "interlock": INTERLOCK_CHANNELS,   # the Lab Controller's software interlock, reported like an instrument
}
