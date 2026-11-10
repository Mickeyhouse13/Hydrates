"""Synchronized acquisition log: video frames, Raman spectra, temperature, pressure, flow on one time base.

Time base: a single monotonic clock (seconds since experiment start). Camera frames should carry hardware timestamps (exposure start);
host-side timestamps carry USB/driver jitter, which is estimated and reported. Offsets between instruments are measured with a shared
event (TTL pulse / LED flash / pressure step) and applied explicitly, never silently.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Stream:
    name: str
    t_s: np.ndarray
    values: np.ndarray
    unit: str = ""
    clock: str = "host"           # "camera-hardware" | "instrument" | "host"
    offset_s: float = 0.0         # applied correction (measured, documented)

    def t_corrected(self):
        return np.asarray(self.t_s, float) + self.offset_s


def frame_interval_stats(t_s):
    """Median interval, jitter (std of intervals), dropped-frame count (interval > 1.5 x median)."""
    d = np.diff(np.asarray(t_s, float))
    med = float(np.median(d))
    return {"median_dt_s": med, "fps": 1.0 / med, "jitter_s": float(np.std(d)), "dropped": int((d > 1.5 * med).sum()),
            "max_gap_s": float(d.max())}


def clock_drift_ppm(t_ref, t_other):
    """Linear clock drift of 'other' versus a reference from matched event times (ppm)."""
    p = np.polyfit(np.asarray(t_ref, float), np.asarray(t_other, float) - np.asarray(t_ref, float), 1)
    return float(p[0] * 1e6)


def estimate_offset(t, a, b, max_lag_s=5.0, dt=None):
    """Lag [s] to ADD to stream b so it aligns with stream a (e.g. a pressure step seen by two instruments): cross-correlation on a common grid."""
    dt = dt or float(np.median(np.diff(t)))
    ta = np.arange(t.min(), t.max(), dt)
    ia = np.interp(ta, t, a)
    ib = np.interp(ta, t, b)
    ia, ib = ia - ia.mean(), ib - ib.mean()
    lags = np.arange(-int(max_lag_s / dt), int(max_lag_s / dt) + 1)
    cc = [np.dot(ia[max(0, -l):len(ia) - max(0, l)], ib[max(0, l):len(ib) - max(0, -l)]) for l in lags]
    k = int(np.argmax(cc))
    if 0 < k < len(cc) - 1:
        y0, y1, y2 = cc[k - 1], cc[k], cc[k + 1]
        den = y0 - 2 * y1 + y2
        sub = 0.5 * (y0 - y2) / den if den else 0.0
    else:
        sub = 0.0
    return -(lags[k] + sub) * dt


def merge_on_frames(frame_t, streams, how="linear"):
    """Resample every stream onto the video frame times. Values outside a stream's span are NaN (no extrapolation)."""
    out = {}
    for s in streams:
        t = s.t_corrected()
        v = np.asarray(s.values, float)
        if how == "nearest":
            idx = np.clip(np.searchsorted(t, frame_t), 1, len(t) - 1)
            idx = np.where(np.abs(frame_t - t[idx - 1]) <= np.abs(frame_t - t[idx]), idx - 1, idx)
            r = v[idx]
        else:
            r = np.interp(frame_t, t, v)
        r = np.where((frame_t < t.min()) | (frame_t > t.max()), np.nan, r)
        out[s.name] = r
    return out


def event_record(kind, t_s, **kw):
    """One structured event line (jsonl): nucleation detected, Raman spectrum start/end, setpoint change, purge change."""
    return json.dumps({"t_s": float(t_s), "event": kind, **kw})


METADATA_TEMPLATE = {
    "experiment_id": None, "start_utc": None, "operator": None,
    "calibration": {"um_per_px": None, "um_per_px_sigma": None, "method": "stage micrometer", "date": None},
    "hardware": {"microscope": None, "camera": None, "relay_optics": None, "illumination": None, "objective": None, "raman_system": None},
    "streams": {"video": {"timestamp_source": None, "fps": None, "exposure_ms": None},
                "raman": {"acquisition_time_s": None, "grating": None, "excitation_nm": None},
                "temperature": {"sensors": [], "calibration": None}, "pressure": {"upstream": None, "downstream": None},
                "flow": {"methane": None, "water": None, "purge": None}},
    "uncertainty_notes": [],
}
