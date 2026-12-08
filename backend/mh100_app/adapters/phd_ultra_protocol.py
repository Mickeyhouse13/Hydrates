"""Harvard Apparatus PHD ULTRA 4400 -- read-only `status` query: encode, validate, parse, convert.

!! UNVERIFIED REPLY LAYOUT !!
Harvard's PHD ULTRA serial command reference could not be retrieved when this module was written (the
session's network blocked support.harvardapparatus.com and the mirrored user's guide). The reply layout
below is therefore an ASSUMPTION, isolated in this one module so it can be corrected in one place once a
real `status` reply has been captured from the pump (docs/commissioning/PHD_ULTRA_BENCH_CHECK.md, step 2):

    [<address>:]<rate_fl_s> <elapsed_s> <volume_fl> <flags>\r\n<prompt>

  * rate_fl_s  signed decimal, femtolitres per second; sign is the pump direction (+ infuse, - withdraw)
  * elapsed_s  non-negative decimal, elapsed pumping time in seconds
  * volume_fl  signed decimal, femtolitres delivered (kept signed, direction preserved)
  * flags      non-negative integer bit mask (ASSUMED_FLAG_* below)
  * prompt     one of ASSUMED_PROMPTS; its arrival marks the reply as complete

Anything that does not match exactly is rejected with `ProtocolError`: the adapter then reports the readings
STALE/missing instead of a guessed number. The unit conversions (fL/s -> uL/min, fL -> uL) are exact and do
not depend on the layout assumption.

The only command this module can encode is `status`. There is deliberately no way to build run/stop/set
commands here: the operator controls the pump from its front panel.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import IntEnum

STATUS_COMMAND = b"status\r"
ASSUMED_PROMPTS = (":", ">", "<", "*")          # ASSUMED, see module docstring
ASSUMED_FLAG_RUNNING = 0x01                     # ASSUMED
ASSUMED_FLAG_STALLED = 0x02                     # ASSUMED
ASSUMED_FLAG_TARGET_REACHED = 0x04              # ASSUMED

FL_PER_UL = 1e9                                 # 1 uL = 1e-6 L = 1e9 fL
S_PER_MIN = 60.0
MAX_REPLY_BYTES = 256


class ProtocolError(ValueError):
    """Reply was partial, malformed, or physically implausible."""


class PumpState(IntEnum):
    """Numeric codes published on the pump_state_code channel (Sample.value is a float)."""
    IDLE = 0
    INFUSING = 1
    WITHDRAWING = 2
    STALLED = 3


STATE_LABELS = {PumpState.IDLE: "idle", PumpState.INFUSING: "infusing",
                PumpState.WITHDRAWING: "withdrawing", PumpState.STALLED: "stalled"}


@dataclass(frozen=True)
class PumpStatus:
    rate_fl_s: float
    elapsed_s: float
    volume_fl: float
    flags: int
    state: PumpState

    @property
    def rate_ul_min(self) -> float:
        return fl_per_s_to_ul_per_min(self.rate_fl_s)

    @property
    def volume_ul(self) -> float:
        return fl_to_ul(self.volume_fl)


def fl_per_s_to_ul_per_min(rate_fl_s: float) -> float:
    return rate_fl_s * S_PER_MIN / FL_PER_UL


def fl_to_ul(volume_fl: float) -> float:
    return volume_fl / FL_PER_UL


def encode_status() -> bytes:
    return STATUS_COMMAND


def reply_complete(buf: bytes) -> bool:
    """A reply is complete only once a prompt character terminates it (partial replies keep reading)."""
    text = buf.decode("ascii", errors="ignore").rstrip()
    return bool(text) and text[-1] in ASSUMED_PROMPTS


_NUM = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
_BODY = re.compile(rf"^(?:\d+:)?({_NUM})\s+({_NUM})\s+({_NUM})\s+(\d+)$")


def derive_state(rate_fl_s: float, flags: int) -> PumpState:
    if flags & ASSUMED_FLAG_STALLED:
        return PumpState.STALLED
    if flags & ASSUMED_FLAG_RUNNING:
        if rate_fl_s > 0:
            return PumpState.INFUSING
        if rate_fl_s < 0:
            return PumpState.WITHDRAWING
    return PumpState.IDLE


def decode_status(raw: bytes) -> PumpStatus:
    if len(raw) > MAX_REPLY_BYTES:
        raise ProtocolError("reply too long")
    if not reply_complete(raw):
        raise ProtocolError("partial reply (no terminating prompt)")
    text = raw.decode("ascii", errors="strict") if raw.isascii() else None
    if text is None:
        raise ProtocolError("non-ASCII reply")
    text = text.strip()
    text = text[:-1].strip()                       # drop the prompt
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) != 1:
        raise ProtocolError(f"expected one data line, got {len(lines)}")
    m = _BODY.match(lines[0])
    if not m:
        raise ProtocolError(f"unrecognised status line: {lines[0]!r}")
    rate, elapsed, volume = (float(m.group(i)) for i in (1, 2, 3))
    flags = int(m.group(4))
    if not all(math.isfinite(v) for v in (rate, elapsed, volume)) or elapsed < 0:
        raise ProtocolError("non-finite or negative elapsed value")
    return PumpStatus(rate, elapsed, volume, flags, derive_state(rate, flags))
