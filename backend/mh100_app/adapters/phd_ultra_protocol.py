"""Harvard Apparatus PHD ULTRA 4400 -- read-only `status` query: encode, validate, parse, convert.

Reply layout from the user's guide (5419-002, STATUS) and an idle reply captured from the pump on 2026-12-08
(`4166666666 0 0 i..TI.`):

    \n[<address>:]<rate_fl_s> <time_ms> <volume_fl> <flags>\r\n<prompt>

  * rate_fl_s  femtolitres per second. The pump reports the set rate even while idle.
  * time_ms    pumping time in milliseconds
  * volume_fl  femtolitres moved in the current direction
  * flags      six characters: [0] direction i/w, upper case while the motor runs; [1] limit switch i/w/.;
               [2] S if stalled; [3] trigger input T/.; [4] direction port i/w; [5] T if the target was reached
  * prompt     idle ':', infusing '>', withdrawing '<', stalled '*', target reached 'T*'

Rate and volume are published signed (+ infuse, - withdraw) and the rate is 0 while the motor is idle.
Anything that does not match exactly is rejected with `ProtocolError`: the adapter then reports the readings
STALE/missing instead of a guessed number.

The only command this module can encode is `status`. There is deliberately no way to build run/stop/set
commands here: the web app does not control the pump.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import IntEnum

STATUS_COMMAND = b"status\r"
PROMPTS = (":", ">", "<", "*", "T*")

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
    flags: str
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
    """A reply is complete only once a prompt line terminates it (partial replies keep reading)."""
    lines = buf.decode("ascii", errors="ignore").rstrip().split("\n")
    return lines[-1].strip() in PROMPTS


_BODY = re.compile(r"^(?:\d+:)?(\d+) (\d+) (\d+) ([iIwW][iIwW.][S.][T.][iIwW][T.])$")


def decode_status(raw: bytes) -> PumpStatus:
    if len(raw) > MAX_REPLY_BYTES:
        raise ProtocolError("reply too long")
    if not raw.isascii():
        raise ProtocolError("non-ASCII reply")
    if not reply_complete(raw):
        raise ProtocolError("partial reply (no terminating prompt)")
    lines = [ln.strip() for ln in raw.decode("ascii").splitlines() if ln.strip()]
    prompt, data = lines[-1], lines[:-1]
    if len(data) != 1:
        raise ProtocolError(f"expected one data line, got {len(data)}")
    m = _BODY.match(data[0])
    if not m:
        raise ProtocolError(f"unrecognised status line: {data[0]!r}")
    rate, millis, volume = (int(m.group(i)) for i in (1, 2, 3))
    flags = m.group(4)
    running = flags[0] in "IW"
    sign = 1 if flags[0] in "iI" else -1
    if flags[2] == "S" or prompt == "*":
        state = PumpState.STALLED
    elif running:
        state = PumpState.INFUSING if sign > 0 else PumpState.WITHDRAWING
    else:
        state = PumpState.IDLE
    return PumpStatus(float(sign * rate) if running else 0.0, millis / 1000.0,
                      float(sign * volume) if volume else 0.0, flags, state)
