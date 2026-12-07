"""Hydrate front propagation from saved images (Step 6): position along the capillary axis against elapsed time, and a rate fit.

Pure computation on operator front marks that Step 5 stored (pixel coordinates in a frame, the frame's acquisition time and its
verified pixel scale, if any). Nothing here reads an instrument or an image: a rate is only as good as the marks.

A PHYSICAL rate (µm/s) needs ALL of: the operator's statement that the frames share one spatial reference, a verified pixel scale
on every fitted frame (the same scale and reference), and an acquisition timestamp on every fitted frame. Anything less still gives
positions in pixels, reviewable, and says what is missing. The fit reuses the existing straight-line OLS in mh100.imaging.analysis.
"""
from __future__ import annotations

import csv
import io
import math
from datetime import datetime, timezone

from mh100.imaging import analysis as ia


class AnalysisError(Exception):
    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def _finite(v, name: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise AnalysisError("invalid_analysis", f"{name} must be a number.") from None
    if not math.isfinite(f):
        raise AnalysisError("invalid_analysis", f"{name} must be finite.")
    return f


def clean_axis(raw, width: int, height: int) -> dict:
    """The capillary axis in image pixels: an origin and a second point along it. Default: the image x axis from the left edge."""
    if raw in (None, {}):
        return {"defined_by": "image_x_default", "origin": {"x_px": 0.0, "y_px": 0.0}, "direction": {"x_px": 1.0, "y_px": 0.0}, "unit": [1.0, 0.0]}
    if not isinstance(raw, dict) or not isinstance(raw.get("origin"), dict) or not isinstance(raw.get("through"), dict):
        raise AnalysisError("invalid_axis", "axis needs origin and through points ({x_px, y_px}).")
    ox, oy = _finite(raw["origin"].get("x_px"), "axis.origin.x_px"), _finite(raw["origin"].get("y_px"), "axis.origin.y_px")
    tx, ty = _finite(raw["through"].get("x_px"), "axis.through.x_px"), _finite(raw["through"].get("y_px"), "axis.through.y_px")
    for v, lim in ((ox, width), (tx, width), (oy, height), (ty, height)):
        if not 0 <= v <= lim:
            raise AnalysisError("invalid_axis", "Axis points must lie inside the frame.")
    n = math.hypot(tx - ox, ty - oy)
    if n < 5:
        raise AnalysisError("invalid_axis", "The two axis points are too close together to define a direction (at least 5 px apart).")
    return {"defined_by": "operator_points", "origin": {"x_px": ox, "y_px": oy}, "direction": {"x_px": tx, "y_px": ty}, "unit": [(tx - ox) / n, (ty - oy) / n]}


def compute(marks: list[dict], onset: dict | None, axis_raw, interval_raw, shared_reference: bool) -> dict:
    """marks: [{observation_id, evidence_id, file, x_px, y_px, width_px, height_px, acquired_unix_s|None, acquired_utc|None, calibration|None}]"""
    if len(marks) < 2:
        raise AnalysisError("too_few_marks", "Choose at least two front marks (three or more to fit a rate).")
    w, h = marks[0]["width_px"], marks[0]["height_px"]
    if any((m["width_px"], m["height_px"]) != (w, h) for m in marks):
        raise AnalysisError("frame_size_mismatch", "The chosen frames have different pixel sizes, so they cannot share one spatial reference.")
    if len({m["evidence_id"] for m in marks}) != len(marks):
        raise AnalysisError("duplicate_frame", "Choose at most one front mark per frame.")
    axis = clean_axis(axis_raw, w, h)
    ux, uy = axis["unit"]
    ox, oy = axis["origin"]["x_px"], axis["origin"]["y_px"]

    # time zero: the candidate onset frame when it has an acquisition time, otherwise the earliest included frame
    stamped = [m["acquired_unix_s"] for m in marks if m["acquired_unix_s"] is not None]
    if onset is not None and onset.get("acquired_unix_s") is not None:
        t0, zero = onset["acquired_unix_s"], {"source": "candidate_onset", "observation_id": onset["observation_id"], "evidence_id": onset["evidence_id"],
                                              "acquired_utc": onset["acquired_utc"]}
    elif stamped:
        first = min((m for m in marks if m["acquired_unix_s"] is not None), key=lambda m: m["acquired_unix_s"])
        t0, zero = first["acquired_unix_s"], {"source": "first_included_frame", "observation_id": first["observation_id"], "evidence_id": first["evidence_id"],
                                              "acquired_utc": first["acquired_utc"]}
    else:
        t0, zero = None, {"source": "none", "reason": "no included frame has an acquisition timestamp"}

    pts = []
    for m in sorted(marks, key=lambda m: (m["acquired_unix_s"] is None, m["acquired_unix_s"] or 0.0, m["observation_id"])):
        s_px = (m["x_px"] - ox) * ux + (m["y_px"] - oy) * uy
        usable = m["acquired_unix_s"] is not None
        pts.append({"observation_id": m["observation_id"], "evidence_id": m["evidence_id"], "frame_file": m["file"], "acquired_utc": m["acquired_utc"],
                    "t_s": (m["acquired_unix_s"] - t0) if usable and t0 is not None else None, "x_px": m["x_px"], "y_px": m["y_px"],
                    "position_px": s_px, "position_um": None, "usable_time": usable, "in_fit": False, "residual_px": None, "residual_um": None,
                    "exclusion_reason": None if usable else "no acquisition timestamp", "calibration": m["calibration"]})

    iv = interval_raw or {}
    timed = [p for p in pts if p["usable_time"]]
    lo = _finite(iv["t_from_s"], "interval.t_from_s") if iv.get("t_from_s") is not None else (min(p["t_s"] for p in timed) if timed else None)
    hi = _finite(iv["t_to_s"], "interval.t_to_s") if iv.get("t_to_s") is not None else (max(p["t_s"] for p in timed) if timed else None)
    if lo is not None and hi is not None and hi <= lo:
        raise AnalysisError("invalid_interval", "The interval must run forward in time (t_to_s greater than t_from_s).")
    for p in pts:
        if p["usable_time"] and not (lo - 1e-9 <= p["t_s"] <= hi + 1e-9):
            p["exclusion_reason"] = "outside the selected interval"
        elif p["usable_time"]:
            p["in_fit"] = True

    fit_pts = [p for p in pts if p["in_fit"]]
    result: dict = {"axis": {k: v for k, v in axis.items() if k != "unit"}, "time_zero": zero, "interval": {"t_from_s": lo, "t_to_s": hi},
                    "points": pts, "shared_reference_declared": bool(shared_reference), "fit": None, "physical": None}
    if len(fit_pts) < 3 or len({round(p["t_s"], 9) for p in fit_pts}) < 2:
        result["fit"] = {"available": False, "reason": f"A fit needs at least 3 points with at least 2 distinct times inside the interval; {len(fit_pts)} are."}
        result["physical"] = {"available": False, "reasons": [result["fit"]["reason"]]}
        return result

    t = [p["t_s"] for p in fit_pts]
    x = [p["position_px"] for p in fit_pts]
    f = ia.fit_velocity(t, x)
    n = len(t)
    tm, xm = sum(t) / n, sum(x) / n
    sxx = sum((a - tm) ** 2 for a in t)
    slope = f["v_um_s"]                                    # (the existing helper's name; here the unit is px/s)
    intercept = xm - slope * tm
    for p in fit_pts:
        p["residual_px"] = p["position_px"] - (intercept + slope * p["t_s"])
    ss_res = sum(p["residual_px"] ** 2 for p in fit_pts)
    ss_tot = sum((v - xm) ** 2 for v in x)
    result["fit"] = {"available": True, "n": n, "v_px_s": slope, "sigma_fit_px_s": f["sigma_v_um_s"], "theil_sen_px_s": f["theil_sen_um_s"],
                     "intercept_px": intercept, "resid_rms_px": math.sqrt(ss_res / n), "r2": (1 - ss_res / ss_tot) if ss_tot > 0 else None,
                     "dof": n - 2, "t_mean_s": tm, "sxx_s2": sxx, "method": "ordinary least squares, mh100.imaging.analysis.fit_velocity",
                     "uncertainty_note": "sigma_fit is the 1-sigma slope uncertainty from the scatter of the marks about the line"}

    reasons = []
    if not shared_reference:
        reasons.append("The operator has not declared that these frames share one spatial reference (same field of view and axis origin).")
    cals = [p["calibration"] for p in fit_pts]
    if any(c is None for c in cals):
        reasons.append("A fitted frame has no verified pixel scale (µm per pixel, uncertainty and calibration reference).")
    else:
        keys = {(c["um_per_px"], c["um_per_px_sigma"], c["reference"]) for c in cals}
        if len(keys) > 1:
            reasons.append("The fitted frames carry different pixel scales or calibration references.")
    if reasons:
        result["physical"] = {"available": False, "reasons": reasons}
        return result
    c = cals[0]
    um, sig_um = c["um_per_px"], c["um_per_px_sigma"]
    v_um = slope * um
    sig_fit = f["sigma_v_um_s"] * um
    sig_cal = abs(v_um) * sig_um / um                       # the scale's own uncertainty, carried into the rate
    for p in pts:
        p["position_um"] = p["position_px"] * um
    for p in fit_pts:
        p["residual_um"] = p["residual_px"] * um
    from scipy import stats
    tcrit = float(stats.t.ppf(0.975, n - 2))
    total = math.hypot(sig_fit, sig_cal)
    result["physical"] = {"available": True, "v_um_s": v_um, "sigma_fit_um_s": sig_fit, "sigma_cal_um_s": sig_cal, "sigma_total_um_s": total,
                          "ci95_halfwidth_um_s": tcrit * total, "ci95_note": "Student t (n-2 degrees of freedom) times the combined 1-sigma",
                          "um_per_px": um, "um_per_px_sigma": sig_um, "calibration_reference": c["reference"], "direction": "along the axis away from its origin" if v_um >= 0 else "toward the axis origin"}
    return result


POINT_COLUMNS = ["analysis_id", "run_id", "experiment_id", "observation_id", "frame_id", "frame_file", "acquired_utc", "t_s", "position_px",
                 "position_um", "in_fit", "residual_px", "residual_um", "exclusion_reason"]


def points_csv(analysis: dict) -> bytes:
    p = analysis["payload"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(POINT_COLUMNS)
    for pt in p["result"]["points"]:
        w.writerow([analysis["id"], analysis["run_id"] or "", analysis["experiment_id"], pt["observation_id"], pt["evidence_id"], pt["frame_file"],
                    pt["acquired_utc"] or "", "" if pt["t_s"] is None else repr(pt["t_s"]), repr(pt["position_px"]),
                    "" if pt["position_um"] is None else repr(pt["position_um"]), "yes" if pt["in_fit"] else "no",
                    "" if pt["residual_px"] is None else repr(pt["residual_px"]), "" if pt["residual_um"] is None else repr(pt["residual_um"]),
                    pt["exclusion_reason"] or ""])
    return buf.getvalue().encode("utf-8")


def summary(analysis: dict) -> dict:
    p = analysis["payload"]
    r = p["result"]
    return {"id": analysis["id"], "run_id": analysis["run_id"], "experiment_id": analysis["experiment_id"], "created_utc": analysis["created_utc"],
            "actor": analysis["actor"], "interval": r["interval"], "axis": r["axis"], "time_zero": r["time_zero"],
            "shared_reference_declared": r["shared_reference_declared"], "fit": r["fit"], "physical": r["physical"],
            "source_frame_ids": [pt["evidence_id"] for pt in r["points"]], "source_observation_ids": [pt["observation_id"] for pt in r["points"]],
            "fit_frame_ids": [pt["evidence_id"] for pt in r["points"] if pt["in_fit"]], "note": p["inputs"].get("note"),
            "computed_utc": p["computed_utc"], "software": p["software"]}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
