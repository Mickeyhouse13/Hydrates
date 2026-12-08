"""Read-only Bronkhorst ML120 / mini CORI-FLOW monitor (LIVE mode only), RS232 ProPar-ASCII.

Only read requests from bronkhorst_protocol.ALLOWED are ever sent (no encoder for writes exists). The flow is
published in g/h after the instrument's own capacity-unit string has been read and recognised; an unrecognised
unit publishes nothing (never a guessed unit). Kept separate from the Harvard pump-reported rate.
Port is explicit (MH100_LIVE_BRONKHORST_PORT); baud defaults to 38400, the fixed ML120 RS232 rate.
Real-instrument reading is UNVERIFIED until checked on the bench.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Callable, Mapping

from ..models import InstrumentStatus, Kind, Quality, Sample
from . import bronkhorst_protocol as P
from .base import SensorAdapter, missing_sample

CH_FLOW = "bronkhorst_water_mass_flow"
CH_TEMP = "bronkhorst_temperature_c"
BRONKHORST_CHANNELS = (CH_FLOW, CH_TEMP)
DEFAULT_BAUD = 38400


class BronkhorstConfigError(ValueError):
    pass


@dataclass(frozen=True)
class BronkhorstConfig:
    port: str
    baud: int


def resolve_bronkhorst_config(env: Mapping[str, str], live: bool) -> BronkhorstConfig | None:
    port = (env.get("MH100_LIVE_BRONKHORST_PORT") or "").strip()
    if not live or not port:
        return None
    baud = (env.get("MH100_LIVE_BRONKHORST_BAUD") or str(DEFAULT_BAUD)).strip()
    if not baud.isdigit() or int(baud) <= 0:
        raise BronkhorstConfigError("MH100_LIVE_BRONKHORST_BAUD must be a positive integer")
    return BronkhorstConfig(port, int(baud))


class LiveBronkhorst(SensorAdapter):
    id = "live-bronkhorst-ml120"
    kind = "sensor"
    channels = BRONKHORST_CHANNELS

    def __init__(self, port: str, baud: int = DEFAULT_BAUD, *, serial_factory: Callable | None = None,
                 timeout_s: float = 1.0, stale_after_s: float = 5.0, backoff_initial_s: float = 1.0,
                 backoff_max_s: float = 30.0, clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], float] = time.time):
        super().__init__()
        self.port, self.baud = port, baud
        self.name = f"Bronkhorst ML120 (read-only, {port} @ {baud})"
        self.source = f"{self.id}:{port}@{baud}:fmeasure"
        self._factory, self.timeout_s, self.stale_after_s = serial_factory, timeout_s, stale_after_s
        self.backoff_initial_s, self.backoff_max_s = backoff_initial_s, backoff_max_s
        self._clock, self._wall = clock, wall
        self._ser = None
        self._lock = asyncio.Lock()
        self._failures = 0
        self._next_attempt = 0.0
        self.identity: dict[str, str] = {}     # unit, fluid, serial, model (read once per connection)
        self._last_ok: tuple[float, float | None, float, float, str] | None = None   # flow raw, temp, wall, mono, unit
        self.last_error: str | None = None
        self.commands_sent = 0

    async def connect(self):
        self._connected = False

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
        self.identity = {}

    def _ask(self, p: P.Param):
        ser = self._ser
        try:
            ser.reset_input_buffer()
        except Exception:
            pass
        ser.write(P.encode_read(p))
        self.commands_sent += 1
        buf, deadline = b"", self._clock() + self.timeout_s
        while self._clock() < deadline and len(buf) <= P.MAX_REPLY_BYTES:
            chunk = ser.read(64)
            if chunk:
                buf += chunk
                if P.reply_complete(buf):
                    break
            elif self._factory is not None:
                break
        if not buf:
            raise TimeoutError(f"no reply to {p.name}")
        return P.decode_reply(buf, p)

    def _exchange(self):
        try:
            if self._ser is None:
                factory = self._factory
                if factory is None:
                    import serial
                    factory = serial.Serial
                self._ser = factory(self.port, baudrate=self.baud, timeout=0.1)
            if not self.identity:
                for key, p in (("unit", P.CAPACITY_UNIT), ("fluid", P.FLUID_NAME), ("serial", P.SERIAL), ("model", P.MODEL)):
                    self.identity[key] = self._ask(p)
            flow = self._ask(P.FMEASURE)
            try:
                temp = self._ask(P.TEMPERATURE)
            except (P.ProtocolError, TimeoutError):
                temp = None   # temperature is optional; flow alone is still a valid reading
            return flow, temp
        except P.ProtocolError as exc:
            self.last_error = f"malformed reply: {exc}"
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            self._close()
        return None

    async def read(self, t_s):
        if not self._lock.locked() and self._clock() >= self._next_attempt:
            async with self._lock:
                got = await asyncio.to_thread(self._exchange)
                if got is not None:
                    self._last_ok = (got[0], got[1], self._wall(), self._clock(), self.identity.get("unit", ""))
                    self._failures, self._next_attempt, self.last_error = 0, 0.0, None
                    self._connected = True
                    self.last_update_s = t_s
                else:
                    self._failures += 1
                    self._next_attempt = self._clock() + min(self.backoff_initial_s * 2 ** (self._failures - 1), self.backoff_max_s)
                    self._connected = False
        return self._samples(t_s)

    def _samples(self, t_s) -> dict[str, Sample]:
        out = {ch: missing_sample(t_s, ch, self.source) for ch in self.channels}
        if self._last_ok is None:
            return out
        flow, temp, wall, mono, unit = self._last_ok
        q = Quality.OK if self._failures == 0 and (self._clock() - mono) <= self.stale_after_s else Quality.STALE

        def mk(ch, v):
            return Sample(t_s=t_s, channel=ch, value=v, kind=Kind.MEASURED, quality=q, source=self.source, received_unix_s=wall)
        g = P.to_g_per_h(flow, unit)
        if g is not None:
            out[CH_FLOW] = mk(CH_FLOW, g)
        if temp is not None:
            out[CH_TEMP] = mk(CH_TEMP, temp)
        return out

    def status(self, now_s, stale_after_s=5.0):
        st = super().status(now_s, stale_after_s)
        ident = ", ".join(f"{k}={v}" for k, v in self.identity.items())
        unit_note = ""
        if self.identity and P.to_g_per_h(1.0, self.identity.get("unit", "")) is None:
            unit_note = f"; capacity unit {self.identity.get('unit')!r} not recognised as mass flow: flow NOT published"
        retry = "" if self._failures == 0 else f"; {self._failures} consecutive failures, retrying with backoff"
        detail = ("read-only ProPar reads only; reading UNVERIFIED against the real instrument" +
                  (f"; {ident}" if ident else "") + unit_note + retry +
                  (f"; last error: {self.last_error}" if self.last_error else ""))
        return InstrumentStatus(**{**st.model_dump(), "detail": detail})
