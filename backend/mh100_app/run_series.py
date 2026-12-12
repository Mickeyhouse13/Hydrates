"""A run's recorded channels as time series, for analyses that need more than the rail temperature and pressure.

Reads the frames the run recorded (telemetry_samples.jsonl) with the same rules as the Portal's telemetry: only frames of the
run's bound source revision, inside its recorded window. Each channel keeps only readings whose quality is ok and that are not a
repeat of a reading an earlier frame already carried, so one instrument reading is never counted twice."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import portal_api as pa


@dataclass
class Series:
    """t_s: seconds since run start (host wall clock); values in the channel's unit."""
    t_s: np.ndarray
    v: np.ndarray


@dataclass
class RunSeries:
    run_id: str | None
    source_mode: str | None
    available: bool
    reason: str | None = None
    channels: dict[str, Series] = field(default_factory=dict)
    kinds: dict[str, str] = field(default_factory=dict)       # measured / simulated per channel

    def get(self, *names: str) -> tuple[str, Series] | tuple[None, None]:
        """The first of `names` that has readings."""
        for n in names:
            s = self.channels.get(n)
            if s is not None and len(s.t_s):
                return n, s
        return None, None


def load(key: str) -> RunSeries:
    exp, ctx = pa._resolve(key)
    if exp is None:
        return RunSeries(None, None, False, f"No run or experiment {key}.")
    run_id = ctx["run_id"] if ctx else None
    mode = ctx["source_mode"] if ctx else exp.mode.value
    path = pa._st()._exp_dir(exp.id) / "telemetry_samples.jsonl"
    if not path.is_file():
        return RunSeries(run_id, mode, False, "This run recorded no samples.")
    rev = ctx["source_revision"] if ctx else None
    start_ms = pa._parse_ms(ctx.get("started_utc")) if ctx else None
    end_ms = pa._parse_ms(ctx.get("ended_utc")) if ctx else None
    t0 = None
    cols: dict[str, tuple[list, list]] = {}
    kinds: dict[str, str] = {}
    for f in pa._read_jsonl(path):
        if ctx is not None and f.get("config_revision") != rev:
            continue
        wall = f.get("sampled_wall_unix_s")
        ms = wall * 1000 if isinstance(wall, (int, float)) else None
        if start_ms is not None and (ms is None or ms < start_ms - 1) or end_ms is not None and (ms is None or ms > end_ms + 1):
            continue
        if ms is not None and start_ms is not None:
            t = (ms - start_ms) / 1000
        else:
            t = f.get("t_s")
            if not isinstance(t, (int, float)):
                continue
            t0 = t if t0 is None else t0
            t -= t0
        for ch, s in (f.get("values") or {}).items():
            if not isinstance(s, dict) or s.get("repeat") or s.get("quality") not in (None, "ok"):
                continue
            v = s.get("value")
            if isinstance(v, (int, float)) and np.isfinite(v):
                ts, vs = cols.setdefault(ch, ([], []))
                ts.append(float(t))
                vs.append(float(v))
                kinds.setdefault(ch, s.get("kind") or "measured")
    channels = {}
    for ch, (ts, vs) in cols.items():
        t, v = np.asarray(ts), np.asarray(vs)
        order = np.argsort(t, kind="stable")
        channels[ch] = Series(t[order], v[order])
    return RunSeries(run_id, mode, bool(channels), None if channels else "No usable readings in this run's window.", channels, kinds)


def on_grid(base: Series, other: Series) -> np.ndarray:
    """`other` at the times of `base` (linear interpolation; NaN outside other's span or across gaps longer than 5 s)."""
    if len(other.t_s) < 2:
        return np.full(len(base.t_s), np.nan)
    v = np.interp(base.t_s, other.t_s, other.v, left=np.nan, right=np.nan)
    i = np.clip(np.searchsorted(other.t_s, base.t_s), 1, len(other.t_s) - 1)
    gap = other.t_s[i] - other.t_s[i - 1]
    v[gap > 5.0] = np.nan
    return v
