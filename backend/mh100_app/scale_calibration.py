"""Pixel scale (µm per pixel) from a calibration image of a target with a known feature pitch (pure; no files, no instrument).

The operator marks N >= 3 consecutive features of the target (graticule or stage-micrometer ticks) in the calibration image, in order.
Feature k lies k * pitch from feature 0. Positions are projected on the line through the marks and fitted with
    s_k = s_0 + b * k       (b = pixels per pitch, ordinary least squares)
so µm/px = pitch / b. The uncertainty combines the scatter of the marks about the line (slope standard error) with the target's own
stated pitch uncertainty, in quadrature, as relative terms:
    sigma(µm/px) = (µm/px) * hypot(sigma_b / b, sigma_pitch / pitch)
It is a scale along the marked line only; it says nothing about the perpendicular direction or lens distortion, and the output says so.
The result is what Run Analysis accepts as a verified pixel scale: µm/px, its uncertainty and a calibration reference."""
from __future__ import annotations

import math

MIN_MARKS = 3


class CalibrationError(ValueError):
    pass


def _finite(v, name: str, positive: bool = False, nonneg: bool = False) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise CalibrationError(f"{name} must be a number.") from None
    if not math.isfinite(f) or (positive and f <= 0) or (nonneg and f < 0):
        raise CalibrationError(f"{name} must be a finite {'positive ' if positive else 'non-negative ' if nonneg else ''}number.")
    return f


def calibrate(points_px, pitch_um, pitch_sigma_um, reference: str | None = None) -> dict:
    pitch = _finite(pitch_um, "pitch_um", positive=True)
    sig_pitch = _finite(pitch_sigma_um, "pitch_sigma_um", nonneg=True)
    if not isinstance(points_px, (list, tuple)) or len(points_px) < MIN_MARKS:
        raise CalibrationError(f"Mark at least {MIN_MARKS} consecutive target features, in order.")
    pts = []
    for p in points_px:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise CalibrationError("Each mark is a pair [x_px, y_px].")
        pts.append((_finite(p[0], "x_px"), _finite(p[1], "y_px")))
    n = len(pts)
    # principal direction from the first to the last mark; positions projected on it
    dx, dy = pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]
    norm = math.hypot(dx, dy)
    if norm == 0:
        raise CalibrationError("The first and last marks coincide.")
    ux, uy = dx / norm, dy / norm
    s = [(x - pts[0][0]) * ux + (y - pts[0][1]) * uy for x, y in pts]
    off = max(abs(-(x - pts[0][0]) * uy + (y - pts[0][1]) * ux) for x, y in pts)      # largest perpendicular offset from the line
    if any(b2 <= a2 for a2, b2 in zip(s, s[1:])):
        raise CalibrationError("The marks are not in increasing order along the target; mark consecutive features one after another.")
    k = list(range(n))
    km, sm = sum(k) / n, sum(s) / n
    skk = sum((a - km) ** 2 for a in k)
    b = sum((a - km) * (v - sm) for a, v in zip(k, s)) / skk
    if b <= 0:
        raise CalibrationError("The marks are not in increasing order along the target.")
    a0 = sm - b * km
    res = [v - (a0 + b * a) for a, v in zip(k, s)]
    dof = n - 2
    s_b = math.sqrt(sum(r * r for r in res) / dof / skk)
    um_px = pitch / b
    rel_b, rel_p = s_b / b, sig_pitch / pitch
    sigma = um_px * math.hypot(rel_b, rel_p)
    ref = (reference or "").strip()
    return {"um_per_px": um_px, "um_per_px_sigma": sigma, "calibration_reference": ref or None, "n_marks": n, "pitch_um": pitch,
            "pitch_sigma_um": sig_pitch, "px_per_pitch": b, "sigma_px_per_pitch": s_b, "sigma_from_marks_um_per_px": um_px * rel_b,
            "sigma_from_target_um_per_px": um_px * rel_p, "residuals_px": res, "max_perpendicular_offset_px": off,
            "span_px": s[-1] - s[0], "span_um": (n - 1) * pitch,
            "usable_as_verified_scale": bool(ref),
            "note": "Scale along the marked line only. It does not check the perpendicular direction or lens distortion; a verified scale also "
                    "needs a calibration reference (target name, date and objective) before Run Analysis will treat it as verified."}
