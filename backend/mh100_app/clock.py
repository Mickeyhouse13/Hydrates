"""The run clock: one Windows-host clock for every instrument.

time.perf_counter() is QueryPerformanceCounter on Windows: monotonic, never adjusted, and the same counter in every
process on the PC (checked on the lab PC: the Lab Controller's Python 3.15 and this app's Python 3.12 read the same
value). time.monotonic() is NOT used for timing: on Python 3.12 it is GetTickCount64, with 15.6 ms steps.

Each sample can carry four times:
- UTC (sampled_wall_unix_s / source_unix_s), for people and for other computers;
- run-elapsed seconds, from this counter: (acquired or received counter) - the run's started_qpc_s;
- the instrument's own acquisition time (device_time_ms), when it reports one, and its mapping onto this counter;
- the Lab Controller's receipt time on this counter (received_qpc_s).
"""
from __future__ import annotations

import time

DELAYED_AFTER_S = 2.0   # a reading reaching this app later than this after acquisition is marked delayed
GAP_MIN_S = 3.0         # a gap is longer than max(3 x median interval, GAP_MIN_S): the rule portal_api._coverage uses


def qpc_s() -> float:
    return time.perf_counter()


def gap_threshold_s(intervals: list[float]) -> float:
    if not intervals:
        return GAP_MIN_S
    ordered = sorted(intervals)
    return max(3 * ordered[len(ordered) // 2], GAP_MIN_S)


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]
