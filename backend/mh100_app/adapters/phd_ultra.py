"""Read-only Harvard PHD ULTRA 4400 syringe-pump monitor (LIVE mode only).

Polls the fixed `status` query (phd_ultra_protocol.STATUS_COMMAND) and nothing else; one request in flight at
a time; the pump is operated from its front panel. The published channels are the PUMP-REPORTED values and
are kept separate from `q_h2o_ul_min` (flow read-back / independent measurement through the capillary).

Two ways to get the readings (config is explicit, see `resolve_pump_config`):
  * serial: this adapter opens MH100_LIVE_PHD_PORT at MH100_LIVE_PHD_BAUD (both required, no defaults);
  * labview-export: LabVIEW owns the COM port, so this process never opens it; the same channels are read
    from LabVIEW's CSV export by the existing LiveLabviewCsvBridge (see main._make_bus).
Reply layout is UNVERIFIED -- see phd_ultra_protocol.py.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Callable, Mapping

from ..models import InstrumentStatus, Kind, Quality, Sample
from . import phd_ultra_protocol as P
from .base import SensorAdapter, missing_sample

CH_RATE = "pump_rate_h2o_ul_min"
CH_VOLUME = "pump_volume_ul"
CH_STATE = "pump_state_code"
CH_ELAPSED = "pump_elapsed_s"
CH_RECEIVED = "pump_received_unix_s"
PUMP_CHANNELS = (CH_RATE, CH_VOLUME, CH_STATE, CH_ELAPSED, CH_RECEIVED)


class PumpConfigError(ValueError):
    pass


@dataclass(frozen=True)
class PumpConfig:
    source: str                 # "serial" | "labview-export"
    port: str | None = None
    baud: int | None = None


def resolve_pump_config(env: Mapping[str, str], live: bool) -> PumpConfig | None:
    """None = pump monitoring disabled. Enabled only in LIVE mode with an explicit source."""
    port = (env.get("MH100_LIVE_PHD_PORT") or "").strip()
    baud = (env.get("MH100_LIVE_PHD_BAUD") or "").strip()
    lv = (env.get("MH100_LIVE_PHD_LABVIEW_OWNS_PORT") or "").strip().lower() in ("1", "true", "yes")
    if not live or not (port or lv):
        return None
    if lv:
        if port:
            raise PumpConfigError("MH100_LIVE_PHD_PORT and MH100_LIVE_PHD_LABVIEW_OWNS_PORT are mutually exclusive: "
                                  "a second serial session on a port LabVIEW owns is never opened")
        return PumpConfig("labview-export")
    if not baud.isdigit() or int(baud) <= 0:
        raise PumpConfigError("MH100_LIVE_PHD_BAUD must be set explicitly to a positive integer when MH100_LIVE_PHD_PORT is set")
    return PumpConfig("serial", port, int(baud))


class LivePhdUltraPump(SensorAdapter):
    id = "live-phd-ultra-4400"
    kind = "sensor"
    channels = PUMP_CHANNELS

    def __init__(self, port: str, baud: int, *, serial_factory: Callable | None = None, timeout_s: float = 1.0,
                 stale_after_s: float = 5.0, backoff_initial_s: float = 1.0, backoff_max_s: float = 30.0,
                 clock: Callable[[], float] = time.monotonic, wall: Callable[[], float] = time.time):
        super().__init__()
        self.port, self.baud = port, baud
        self.name = f"Harvard PHD ULTRA 4400 (read-only status, {port} @ {baud})"
        self.source = f"{self.id}:{port}@{baud}:status"
        self._factory, self.timeout_s, self.stale_after_s = serial_factory, timeout_s, stale_after_s
        self.backoff_initial_s, self.backoff_max_s = backoff_initial_s, backoff_max_s
        self._clock, self._wall = clock, wall
        self._ser = None
        self._lock = asyncio.Lock()
        self._failures = 0
        self._next_attempt = 0.0
        self._last_ok: tuple[P.PumpStatus, float, float] | None = None   # status, wall receipt, monotonic receipt
        self.last_error: str | None = None
        self.last_raw: bytes | None = None
        self.commands_sent: int = 0

    async def connect(self):
        self._connected = False   # the first successful `status` reply sets it

    async def disconnect(self):
        self._close()
        self._connected = False

    def _close(self):
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    # --- blocking serial exchange; run in a worker thread, never raises ---------------------------------------
    def _exchange(self) -> P.PumpStatus | None:
        try:
            if self._ser is None:
                factory = self._factory
                if factory is None:
                    import serial  # optional dependency
                    factory = serial.Serial
                self._ser = factory(self.port, baudrate=self.baud, timeout=0.1)
            ser = self._ser
            try:
                ser.reset_input_buffer()
            except Exception:
                pass
            ser.write(P.encode_status())
            self.commands_sent += 1
            buf, deadline = b"", self._clock() + self.timeout_s
            while self._clock() < deadline and len(buf) <= P.MAX_REPLY_BYTES:
                chunk = ser.read(64)
                if chunk:
                    buf += chunk
                    if P.reply_complete(buf):
                        break
                elif self._factory is not None:
                    break   # injected (fake) devices answer synchronously: an empty read means no more data
            self.last_raw = buf
            if not buf:
                raise TimeoutError("no reply")
            return P.decode_status(buf)
        except P.ProtocolError as exc:
            self.last_error = f"malformed reply: {exc}"
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            self._close()   # reopen on the next attempt (covers unplug/replug)
        return None

    async def read(self, t_s):
        now = self._clock()
        if not self._lock.locked() and now >= self._next_attempt:
            async with self._lock:
                st = await asyncio.to_thread(self._exchange)
                if st is not None:
                    self._last_ok = (st, self._wall(), self._clock())
                    self._failures, self._next_attempt, self.last_error = 0, 0.0, None
                    self._connected = True
                    self.last_update_s = t_s
                else:
                    self._failures += 1
                    self._next_attempt = self._clock() + min(self.backoff_initial_s * 2 ** (self._failures - 1), self.backoff_max_s)
                    self._connected = False
        return self._samples(t_s)

    def _samples(self, t_s) -> dict[str, Sample]:
        if self._last_ok is None:
            return {ch: missing_sample(t_s, ch, self.source) for ch in self.channels}
        st, wall, mono = self._last_ok
        fresh = self._failures == 0 and (self._clock() - mono) <= self.stale_after_s
        q = Quality.OK if fresh else Quality.STALE
        vals = {CH_RATE: st.rate_ul_min, CH_VOLUME: st.volume_ul, CH_STATE: float(int(st.state)),
                CH_ELAPSED: st.elapsed_s, CH_RECEIVED: wall}
        return {ch: Sample(t_s=t_s, channel=ch, value=v, kind=Kind.MEASURED, quality=q, source=self.source,
                           received_unix_s=wall) for ch, v in vals.items()}

    def status(self, now_s, stale_after_s=5.0):
        st = super().status(now_s, stale_after_s)
        retry = "" if self._failures == 0 else f"; {self._failures} consecutive failures, retrying with backoff"
        detail = ("read-only: only the fixed `status` query is ever sent; reply layout UNVERIFIED against the real pump "
                  "(see docs/commissioning/PHD_ULTRA_BENCH_CHECK.md)" + retry +
                  (f"; last error: {self.last_error}" if self.last_error else ""))
        return InstrumentStatus(**{**st.model_dump(), "detail": detail})
