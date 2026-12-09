"""Raman peak tracking: measured band positions, heights, areas and ratios for every spectrum of a run, against temperature.

What is measured (each only when the spectrum covers its window):
  O-H stretch (water, ice, hydrate lattice)   2900-3800 cm-1. The H-bonded ratio I(3150)/I(3400): liquid water is broad with
                                              its maximum near 3400; ice Ih (and hydrate lattice water) adds a strong, sharper
                                              band near 3150, so the ratio jumps when ice or hydrate forms. Both intensities are
                                              taken above a flat background: the lower of 2960-3010 and 3750-3800 (whichever the
                                              spectrum covers). The position of the strongest point in 3050-3250 is reported too.
  CO2 Fermi dyad                              lower band 1260-1300, upper band 1365-1400. Gas CO2 sits near 1285 / 1388 cm-1;
                                              dissolved and enclathrated CO2 both sit near 1275 / 1381, so position alone does
                                              not separate hydrate from dissolved CO2. Reported: both positions and the split.
  CH4 C-H stretch                             2890-2930. Reuses mh100.imaging.raman (Chen, Pinho & Hartman 2017): only the
                                              2904 large-cavity band discriminates hydrate from gas (2915 vs 2916 is 1 cm-1).

Method, per band: straight baseline through the mean of the first and last 10 % of the window, peak = highest baseline-
subtracted point refined by a parabola through its neighbours, area = trapezoid of the positive signal, width = full width
at half maximum, noise = scatter of the baseline points. A band counts as found at signal-to-noise >= 5 and when at least
three points stand above half its height (one or two points is a cosmic-ray spike: LabSpec's spike filter may be off). Measurements,
not identifications: the reference positions are approximate literature values; check them against your own references.
"""
from __future__ import annotations

import json
import math
import pathlib
from datetime import datetime, timezone

import numpy as np
from fastapi import APIRouter

from . import portal_api as pa

router = APIRouter(prefix="/api/raman-peaks")

SNR_FOUND = 5.0
TEMPERATURE_MATCH_S = 30.0          # a spectrum takes the temperature sample nearest its acquisition, if within this
OH_WINDOW = (2900.0, 3800.0)
OH_BONDED = (3125.0, 3175.0)        # ice / hydrate lattice O-H
OH_FREE = (3375.0, 3425.0)          # liquid water maximum
OH_BACKGROUNDS = ((2960.0, 3010.0), (3750.0, 3800.0))   # just below (clear of CH4 at 2917) and above the O-H band
CO2_LOWER = (1260.0, 1300.0)
CO2_UPPER = (1365.0, 1400.0)
CH4_WINDOW = (2890.0, 2930.0)

REFERENCES = {
    "oh": {"ice_or_hydrate_cm1": 3150, "liquid_water_cm1": 3400,
           "note": "Ice Ih and hydrate lattice water give a strong band near 3150 cm-1; liquid water peaks near 3400 cm-1."},
    "co2": {"gas_cm1": [1285, 1388], "dissolved_or_hydrate_cm1": [1275, 1381],
            "note": "Approximate positions. Dissolved and enclathrated CO2 overlap; position alone does not separate them."},
    "ch4": {"hydrate_large_cage_cm1": 2904, "hydrate_small_cage_cm1": 2915, "gas_cm1": 2916,
            "note": "Chen, Pinho & Hartman 2017. Only the 2904 large-cage band discriminates hydrate from gas."},
}


def _r(v, digits=3):
    return None if v is None or not math.isfinite(v) else round(float(v), digits)


def _window(x: np.ndarray, y: np.ndarray, lo: float, hi: float):
    m = (x >= lo) & (x <= hi)
    return x[m], y[m]


EDGE_MARGIN_CM1 = 5.0    # LabSpec's "3000-3800" range can end a fraction short of 3800


def covers(x: np.ndarray, lo: float, hi: float) -> bool:
    return x.size > 0 and x.min() <= lo + EDGE_MARGIN_CM1 and x.max() >= hi - EDGE_MARGIN_CM1


def measure_band(x: np.ndarray, y: np.ndarray, lo: float, hi: float) -> dict | None:
    """One band in [lo, hi]: baseline-subtracted peak position, height, area, FWHM and signal-to-noise. None if too few points."""
    wx, wy = _window(x, y, lo, hi)
    if wx.size < 7:
        return None
    k = max(2, wx.size // 10)
    xl, yl, xr, yr = wx[:k].mean(), wy[:k].mean(), wx[-k:].mean(), wy[-k:].mean()
    base = yl + (yr - yl) * (wx - xl) / ((xr - xl) or 1.0)
    s = wy - base
    edges = np.concatenate([s[:k], s[-k:]])
    noise = float(np.std(edges - edges.mean())) if edges.size > 2 else 0.0
    i = int(np.argmax(s))
    pos, height = float(wx[i]), float(s[i])
    if 0 < i < wx.size - 1:                       # parabola through the top three points
        x0, x1, x2 = wx[i - 1:i + 2]
        y0, y1, y2 = s[i - 1:i + 2]
        denom = (x0 - x1) * (x0 - x2) * (x1 - x2)
        if denom:
            a = (x2 * (y1 - y0) + x1 * (y0 - y2) + x0 * (y2 - y1)) / denom
            b = (x2 * x2 * (y0 - y1) + x1 * x1 * (y2 - y0) + x0 * x0 * (y1 - y2)) / denom
            if a < 0:
                pos = float(-b / (2 * a))
                height = float(y1 - a * (x1 - pos) ** 2) if abs(pos - x1) < abs(x2 - x0) else height
                pos = pos if x0 <= pos <= x2 else float(wx[i])
    area = float(np.trapezoid(np.clip(s, 0, None), wx))
    half = height / 2
    left, right = i, i
    while left > 0 and s[left] > half:
        left -= 1
    while right < s.size - 1 and s[right] > half:
        right += 1
    fwhm = None
    if s[left] <= half < s[left + 1] and s[right] <= half < s[right - 1]:
        xa = wx[left] + (half - s[left]) * (wx[left + 1] - wx[left]) / (s[left + 1] - s[left])
        xb = wx[right] + (half - s[right]) * (wx[right - 1] - wx[right]) / (s[right - 1] - s[right])
        fwhm = float(xb - xa)
    snr = height / noise if noise > 0 else (math.inf if height > 0 else 0.0)
    above_half = int(np.count_nonzero(s[max(left, 0):right + 1] > half))
    spike = above_half < 3          # a real band spans several points; one or two points is a cosmic ray (or noise)
    return {"position_cm1": _r(pos), "height": _r(height), "area": _r(area), "fwhm_cm1": _r(fwhm), "snr": _r(min(snr, 1e6), 1),
            "found": bool(snr >= SNR_FOUND and height > 0 and not spike), "spike": spike, "window_cm1": [lo, hi]}


def _mean_in(x, y, lo, hi):
    wx, wy = _window(x, y, lo, hi)
    return float(wy.mean()) if wy.size else None


def measure_oh(x: np.ndarray, y: np.ndarray) -> dict:
    if not covers(x, OH_BONDED[0], OH_FREE[1]):
        return {"measured": False, "reason": "spectrum does not cover 3125-3425 cm-1"}
    # flat background under the band: the lower of the band-free regions below and above it that the spectrum covers
    # (fluorescence or a window band can lift one side well above the water band, so the lower one is used)
    anchors = [(f"mean {lo:.0f}-{hi:.0f} cm-1", _mean_in(x, y, lo, hi)) for lo, hi in OH_BACKGROUNDS if covers(x, lo, hi)]
    anchors = [a for a in anchors if a[1] is not None]
    if anchors:
        basis, base = min(anchors, key=lambda a: a[1])
    else:
        _, wy = _window(x, y, *OH_WINDOW)
        base, basis = float(np.percentile(wy, 2)), "lowest 2 % of 2900-3800 cm-1"
    bonded, free = _mean_in(x, y, *OH_BONDED), _mean_in(x, y, *OH_FREE)
    if bonded is None or free is None:
        return {"measured": False, "reason": "too few points near 3150 or 3400 cm-1"}
    b, f = bonded - base, free - base
    ratio = b / f if f > 0 else None
    peak = measure_band(x, y, 3050.0, 3250.0)
    return {"measured": True, "bonded_ratio": _r(ratio), "i_3150": _r(b), "i_3400": _r(f), "background": basis,
            "bonded_peak_cm1": peak["position_cm1"] if peak else None, "bonded_peak_snr": peak["snr"] if peak else None}


def measure_co2(x: np.ndarray, y: np.ndarray) -> dict:
    if not covers(x, CO2_LOWER[0], CO2_UPPER[1]):
        return {"measured": False, "reason": "spectrum does not cover 1260-1400 cm-1"}
    lo, up = measure_band(x, y, *CO2_LOWER), measure_band(x, y, *CO2_UPPER)
    if lo is None or up is None:
        return {"measured": False, "reason": "too few points in the CO2 windows"}
    found = lo["found"] and up["found"]
    split = up["position_cm1"] - lo["position_cm1"] if found else None
    return {"measured": True, "found": found, "lower": lo, "upper": up, "split_cm1": _r(split),
            "area_ratio_upper_lower": _r(up["area"] / lo["area"]) if found and lo["area"] else None}


def measure_ch4(x: np.ndarray, y: np.ndarray) -> dict:
    if not covers(x, *CH4_WINDOW):
        return {"measured": False, "reason": "spectrum does not cover 2890-2930 cm-1"}
    band = measure_band(x, y, *CH4_WINDOW)
    out = {"measured": True, "band": band}
    if band and band["found"]:
        try:
            from .physics import classify_raman
            c = classify_raman(x, y)
            out.update({"classification": c["label"], "large_cavity_snr": _r(c["large_cavity_snr"], 1), "fitted_peaks": c["peaks"]})
        except Exception as e:           # the fit can fail on odd spectra; the band measurement still stands
            out["classification_error"] = str(e)
    return out


def measure(x, y) -> dict:
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    order = np.argsort(x)
    x, y = x[order], y[order]
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    return {"x_range_cm1": [_r(x.min(), 2), _r(x.max(), 2)] if x.size else None,
            "oh": measure_oh(x, y), "co2": measure_co2(x, y), "ch4": measure_ch4(x, y)}


# -- a run's spectra ----------------------------------------------------------------------------------------------

_cache: dict[tuple[str, float, int], dict] = {}


def _read_spectrum(path: pathlib.Path) -> tuple[list[float], list[float]]:
    xs, ys = [], []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.replace("\t", ",").split(",")
        if len(parts) < 2:
            continue
        try:
            xv, yv = float(parts[0]), float(parts[1])
        except ValueError:
            continue
        xs.append(xv)
        ys.append(yv)
    return xs, ys


def _measure_file(path: pathlib.Path) -> dict:
    st = path.stat()
    key = (str(path), st.st_mtime, st.st_size)
    if key not in _cache:
        if len(_cache) > 5000:
            _cache.clear()
        x, y = _read_spectrum(path)
        _cache[key] = measure(x, y) if len(x) >= 7 else {"error": "fewer than 7 data points"}
    return _cache[key]


def _temperature_series(exp, ctx) -> tuple[list[tuple[float, float]], str | None, str | None]:
    """(unix time, °C) samples of the run, which temperature it is, and why there is none."""
    t = pa._telemetry(exp, ctx)
    if not t.get("available"):
        return [], None, t.get("reason")
    start_ms = pa._parse_ms((ctx or {}).get("started_utc"))
    lab = t.get("source_mode") == "LAB_CONTROLLER"
    out = []
    for s in t["samples"]:
        if lab:
            v = ((s.get("channels") or {}).get("te_control_temp_c") or {}).get("value")
        else:
            v = s.get("rail_temperature_c")
        when = None
        if s.get("source_timestamp_utc"):
            ms = pa._parse_ms(s["source_timestamp_utc"])
            when = ms / 1000 if ms else None
        elif start_ms is not None and s.get("t_run_s") is not None:
            when = start_ms / 1000 + s["t_run_s"]
        if isinstance(v, (int, float)) and when is not None:
            out.append((when, float(v)))
    label = "Copper cold-block temperature (TE MP-2444)" if lab else "Rail temperature"
    reason = None if out else "The run's samples carry no temperature with an absolute time."
    return sorted(out), label, reason


def _nearest(series: list[tuple[float, float]], when: float | None) -> tuple[float | None, float | None]:
    if when is None or not series:
        return None, None
    times = [s[0] for s in series]
    i = int(np.searchsorted(times, when))
    best = min((j for j in (i - 1, i) if 0 <= j < len(series)), key=lambda j: abs(series[j][0] - when))
    dt = series[best][0] - when
    return (series[best][1], dt) if abs(dt) <= TEMPERATURE_MATCH_S else (None, dt)


def _sidecar(path: pathlib.Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _scan_of(meta: dict) -> dict | None:
    """The scan a spectrum belongs to, or None. Records saved before LS6 support have no scan_id: their original file groups them."""
    scan = (meta.get("labspec") or {}).get("scan")
    if not scan or not scan.get("index"):
        return None
    return {"position": scan.get("position"), "index": scan.get("index"), "count": scan.get("count"),
            "position_unit": scan.get("position_unit"), "axis": scan.get("axis"),
            "scan_id": scan.get("scan_id") or meta.get("original_file")}


def _site_of(meta: dict) -> str | None:
    """Where LabSpec says a spectrum was taken: the Site folder auto-save wrote it to (Data folder \\ Project \\ Sample \\
    Site), i.e. the folder holding the file. None for spectra not imported from LabSpec's folder."""
    f = (meta.get("labspec") or {}).get("file")
    if not f:
        return None
    parent = pathlib.PureWindowsPath(f).parent if "\\" in f else pathlib.PurePosixPath(f).parent
    return parent.name or None


def _images_by_spectrum(root: pathlib.Path) -> dict[str, str]:
    """Spectrum evidence id -> the camera image saved with it."""
    out: dict[str, str] = {}
    d = root / "images"
    if d.is_dir():
        for side in d.glob("*.json"):
            meta = _sidecar(side)
            if meta.get("linked_spectrum") and meta.get("image_file"):
                out.setdefault(meta["linked_spectrum"], meta["image_file"])
    return out


def run_tracking(key: str, include_series: bool = False) -> dict | None:
    exp, ctx = pa._resolve(key)
    if exp is None:
        return None
    root = pa._st()._exp_dir(exp.id)
    temps, t_label, t_reason = _temperature_series(exp, ctx)
    start_ms = pa._parse_ms((ctx or {}).get("started_utc"))
    images = _images_by_spectrum(root)
    rows = []
    for item in pa._evidence(exp.id):
        if item["kind"] != "raman" or not str(item["file"]).endswith(".csv"):
            continue
        path = root / item["file"]
        if not path.is_file():
            continue
        acquired_ms = pa._parse_ms(item.get("acquired_utc"))
        when = acquired_ms / 1000 if acquired_ms else None
        temp, dt = _nearest(temps, when)
        meta = _sidecar(path.with_suffix(".json"))
        rows.append({"evidence_id": item["id"], "acquired_utc": item.get("acquired_utc"), "acquired_unix_s": when,
                     "acquisition_timestamp_source": item.get("acquisition_timestamp_source"),
                     # a scan's points share one time only when the file did not say when each was taken (TXT exports)
                     "time_per_point": item.get("acquisition_timestamp_source") not in (None, "labspec_file_written", "operator_entered"),
                     "t_run_s": _r(when - start_ms / 1000, 1) if when is not None and start_ms is not None else None,
                     "scan": _scan_of(meta), "site": _site_of(meta), "stage_um": (meta.get("labspec") or {}).get("stage_um"),
                     "settings": (meta.get("instrument_metadata") or {}).get("settings"),
                     "image": images.get(item["id"]),
                     "temperature_c": _r(temp, 3), "temperature_dt_s": _r(dt, 1),
                     "peaks": _measure_file(path)})
    rows.sort(key=lambda r: (r["acquired_unix_s"] is None, r["acquired_unix_s"] or 0, (r["scan"] or {}).get("index") or 0))
    return {"run_id": (ctx or {}).get("run_id"), "experiment_id": exp.id, "started_utc": (ctx or {}).get("started_utc"),
            "temperature": {"label": t_label, "available": bool(temps), "reason": t_reason, "match_window_s": TEMPERATURE_MATCH_S},
            **({"temperature_series": temps} if include_series else {}),
            "rows": rows, "references": REFERENCES, "snr_found": SNR_FOUND,
            "generated_utc": datetime.now(timezone.utc).isoformat()}


@router.get("/runs/{key}")
async def tracking(key: str):
    out = run_tracking(key)
    if out is None:
        return pa._not_found(key)
    return out


MAX_GRID = 1500             # Raman-shift columns sent for a heatmap


def run_scans(key: str, lo: float | None = None, hi: float | None = None) -> dict | None:
    """Every scan of a run (LabSpec depth or line scans) as one matrix: position (rows) against Raman shift (columns).
    Each spectrum is put on a common shift grid over [lo, hi]: by linear interpolation when it has at most MAX_GRID
    points there, else by averaging the points that fall in each of MAX_GRID equal columns, so no narrow band is skipped."""
    exp, ctx = pa._resolve(key)
    if exp is None:
        return None
    root = pa._st()._exp_dir(exp.id)
    images = _images_by_spectrum(root)
    groups: dict[str, list[tuple[dict, pathlib.Path, dict]]] = {}
    for item in pa._evidence(exp.id):
        if item["kind"] != "raman" or not str(item["file"]).endswith(".csv"):
            continue
        path = root / item["file"]
        meta = _sidecar(path.with_suffix(".json"))
        scan = _scan_of(meta)
        if scan and path.is_file():
            groups.setdefault(str(scan["scan_id"]), []).append((item, path, {**scan, "meta": meta}))
    scans = []
    for sid, members in groups.items():
        members.sort(key=lambda m: m[2]["index"])
        spectra = [_read_spectrum(p) for _, p, _ in members]
        x_lo = max(min(s[0]) for s in spectra if s[0])
        x_hi = min(max(s[0]) for s in spectra if s[0])
        a, b = max(x_lo, lo if lo is not None else x_lo), min(x_hi, hi if hi is not None else x_hi)
        if not b > a:
            continue
        n_native = max(sum(1 for v in s[0] if a <= v <= b) for s in spectra)
        binned = n_native > MAX_GRID
        if binned:
            edges = np.linspace(a, b, MAX_GRID + 1)
            grid = (edges[:-1] + edges[1:]) / 2
        else:
            grid = np.linspace(a, b, max(2, n_native))
        z = []
        for xs, ys in spectra:
            order = np.argsort(xs)
            xs_, ys_ = np.asarray(xs, float)[order], np.asarray(ys, float)[order]
            row = np.interp(grid, xs_, ys_)
            if binned:
                inside = (xs_ >= a) & (xs_ <= b)
                col = np.minimum(np.searchsorted(edges, xs_[inside], side="right") - 1, MAX_GRID - 1)
                cnt = np.bincount(col, minlength=MAX_GRID)
                tot = np.bincount(col, weights=ys_[inside], minlength=MAX_GRID)
                row = np.where(cnt > 0, tot / np.maximum(cnt, 1), row)       # a column with no point keeps the interpolation
            z.append(row)
        z = np.asarray(z)
        first = members[0][2]
        lab = first["meta"].get("labspec") or {}
        times = [pa._parse_ms(it.get("acquired_utc")) for it, _, _ in members]
        scans.append({
            "scan_id": sid, "name": pathlib.Path(lab.get("file") or "").name or sid, "format": lab.get("format") or "TXT",
            "axis": first.get("axis"), "position_unit": first.get("position_unit"), "count": len(members),
            "complete": len(members) == (first.get("count") or len(members)),
            "positions": [m[2]["position"] for m in members], "evidence_ids": [it["id"] for it, _, _ in members],
            "acquired_utc": [it.get("acquired_utc") for it, _, _ in members],
            "time_per_point": members[0][0].get("acquisition_timestamp_source") not in (None, "labspec_file_written"),
            "started_unix_s": min(t for t in times if t) / 1000 if any(times) else None,
            "image": next((images[it["id"]] for it, _, _ in members if it["id"] in images), None),
            "x": [_r(v, 2) for v in grid], "z": [[_r(v, 2) for v in row] for row in z],
            "binned": {"native_points": n_native, "columns": MAX_GRID} if binned else None,
            "z_min": _r(float(z.min()), 2), "z_max": _r(float(z.max()), 2),
        })
    scans.sort(key=lambda s: (s["started_unix_s"] is None, s["started_unix_s"] or 0))
    return {"run_id": (ctx or {}).get("run_id"), "experiment_id": exp.id, "scans": scans,
            "window_cm1": [lo, hi], "generated_utc": datetime.now(timezone.utc).isoformat()}


@router.get("/runs/{key}/scans")
async def scans(key: str, lo: float | None = None, hi: float | None = None):
    out = run_scans(key, lo, hi)          # on the event-loop thread: the run database must not be used from another thread
    if out is None:
        return pa._not_found(key)
    return out
