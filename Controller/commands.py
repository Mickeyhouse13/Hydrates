"""What became of each command sent to an instrument. No Tk here, so it can be tested on its own.

pending       queued or being sent; the instrument has not answered yet
acknowledged  the instrument accepted it (the driver call returned without error). Final when the instrument has no
              readback for that setting; otherwise the command waits for the readback
verified      a reading taken after the acknowledgement shows the requested value
failed        the instrument refused it, the driver raised, it was dropped from the queue, or the link closed first
timed_out     no answer within ACK_TIMEOUT_S, or no matching readback within VERIFY_TIMEOUT_S of the acknowledgement
"""
from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

PENDING, ACKNOWLEDGED, VERIFIED, FAILED, TIMED_OUT = "pending", "acknowledged", "verified", "failed", "timed_out"
FINAL = {VERIFIED, FAILED, TIMED_OUT}
ACK_TIMEOUT_S = 15.0       # longer than a driver's own reply timeout, so a slow reply fails as an error first
VERIFY_TIMEOUT_S = 10.0    # several poll cycles (one a second)
_ids = itertools.count(1)


@dataclass
class Command:
    label: str
    check: Callable[[dict], bool] | None = None   # True once a reading shows the requested value
    expect: str = ""                               # what the readback should show, for the operator
    id: int = field(default_factory=lambda: next(_ids))
    state: str = PENDING
    detail: str = ""
    sent_at: float = 0.0
    acked_at: float | None = None
    sent_clock: str = ""

    @property
    def final(self) -> bool:
        return self.state in FINAL or (self.state == ACKNOWLEDGED and self.check is None)

    def text(self) -> str:
        head = {PENDING: "pending", ACKNOWLEDGED: "acknowledged", VERIFIED: "verified by readback",
                FAILED: "FAILED", TIMED_OUT: "TIMED OUT"}[self.state]
        return f"{self.sent_clock}  {self.label}: {head}" + (f" ({self.detail})" if self.detail else "")


class Tracker:
    """The commands of one instrument, newest first."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, keep: int = 20,
                 ack_timeout_s: float = ACK_TIMEOUT_S, verify_timeout_s: float = VERIFY_TIMEOUT_S):
        self.clock, self.keep = clock, keep
        self.ack_timeout_s, self.verify_timeout_s = ack_timeout_s, verify_timeout_s
        self.commands: list[Command] = []

    def sent(self, label: str, check: Callable[[dict], bool] | None = None, expect: str = "") -> Command:
        cmd = Command(label, check, expect, sent_at=self.clock(), sent_clock=f"{datetime.now():%H:%M:%S}")
        self.commands.insert(0, cmd)
        del self.commands[self.keep:]
        return cmd

    def _find(self, cid: int) -> Command | None:
        return next((c for c in self.commands if c.id == cid), None)

    def acknowledged(self, cid: int) -> None:
        c = self._find(cid)
        if c is None or c.state != PENDING:
            return
        c.state, c.acked_at = ACKNOWLEDGED, self.clock()
        c.detail = "no readback for this command" if c.check is None else f"waiting for readback: {c.expect}".rstrip(": ")

    def failed(self, cid: int, error: str) -> None:
        c = self._find(cid)
        if c is not None and not c.final:
            c.state, c.detail = FAILED, error

    def reading(self, data: dict) -> None:
        """A reading taken after the acknowledgements already handled (the worker reads after it runs commands)."""
        for c in self.commands:
            if c.state == ACKNOWLEDGED and c.check is not None:
                try:
                    ok = bool(c.check(data))
                except (KeyError, TypeError, ValueError):
                    ok = False
                if ok:
                    c.state, c.detail = VERIFIED, c.expect

    def disconnected(self) -> None:
        for c in self.commands:
            if c.state == PENDING:
                c.state, c.detail = FAILED, "the connection closed before the instrument answered"
            elif c.state == ACKNOWLEDGED and c.check is not None:
                c.state, c.detail = FAILED, "the connection closed before the readback confirmed it"

    def tick(self, last: dict | None = None) -> None:
        now = self.clock()
        for c in self.commands:
            if c.state == PENDING and now - c.sent_at > self.ack_timeout_s:
                c.state, c.detail = TIMED_OUT, f"no answer from the instrument within {self.ack_timeout_s:g} s"
            elif (c.state == ACKNOWLEDGED and c.check is not None and c.acked_at is not None
                  and now - c.acked_at > self.verify_timeout_s):
                c.state = TIMED_OUT
                c.detail = f"accepted, but the readback did not show {c.expect or 'the new value'} within {self.verify_timeout_s:g} s"

    def recent(self, n: int = 4) -> list[Command]:
        return self.commands[:n]


def near(key: str, value: float, tol: float) -> Callable[[dict], bool]:
    """Readback check: a numeric reading within tol of the requested value."""
    return lambda data: data.get(key) is not None and abs(float(data[key]) - value) <= tol


def numeric(key: str, value: float, rel: float = 1e-3) -> Callable[[dict], bool]:
    """Readback check for a setting the instrument reports as text with a unit ("0.5 ml/min", "14.567 mm", "100%"):
    the number must match; the unit is not compared, because instruments spell it differently."""
    def check(data: dict) -> bool:
        text = str(data.get(key) or "").strip().replace("%", " ")
        try:
            got = float(text.split()[0])
        except (IndexError, ValueError):
            return False
        return abs(got - value) <= max(abs(value) * rel, 1e-9)
    return check


def equals(key: str, value) -> Callable[[dict], bool]:
    return lambda data: data.get(key) == value


def starts(key: str, prefix: str) -> Callable[[dict], bool]:
    """Readback check for a setting the instrument reports as text, such as a pump's "0.5 ml/min"."""
    return lambda data: str(data.get(key) or "").replace(" ", "").lower().startswith(prefix.replace(" ", "").lower())
