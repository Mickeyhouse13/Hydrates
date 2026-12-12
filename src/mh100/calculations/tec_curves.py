"""Same Sky CP50141 / CP35147 / CP20151: performance from the MANUFACTURER CURVES (extracted from the official datasheet PDFs, config/tec_curves/*.csv).

Data: heat pumped Q [W] and input voltage V [V] versus dT = Th - Tc [K] at several constant currents, for Th = 27 and 50 degC. Every CSV row is a vertex of the manufacturer's own
plotted polyline (see tools/extract_tec_curves.py); values between vertices are linear interpolation along the drawn line.

Three uses, kept separate:
  1. DIRECT curve reading (`q_direct`, `v_direct`, `qmax_curve`): only where the point lies between drawn curves (current >= the lowest drawn current).
  2. A three-parameter physical model (alpha, R, K) FITTED TO THE CURVES (`fit`), used where the operating current is BELOW the lowest drawn curve (the design cases sit at 0.2-0.3 Imax).
     The fit residuals against the manufacturer data are reported, never hidden; the model is Q = alpha I Tc - I^2 R/2 - K dT, V = alpha dT + I R.
  3. Parameters at the real hot-side temperature by linear interpolation/extrapolation between the 27 and 50 degC fits (extrapolation below 27 degC is flagged).
"""
from __future__ import annotations

import csv
import math
import pathlib
from dataclasses import dataclass

import numpy as np
from mh100._lazy import lazy_attr

least_squares = lazy_attr("scipy.optimize", "least_squares")

DIR = pathlib.Path(__file__).resolve().parents[3] / "config" / "tec_curves"
MODULES = ("CP50141", "CP35147", "CP20151")

# Ratings (manufacturer table, page 1) and mechanical data (page 2) of the Same Sky datasheets rev 09/12/2024
RATINGS = {
    "CP50141": {"imax": 5.0, "vmax": 2.1, "qmax": {27: 5.5, 50: 6.1}, "dtmax": {27: 68.0, 50: 75.0}, "r_ac_ohm": 0.31, "size_mm": (15.0, 15.0, 4.0), "tol_mm": (0.3, 0.3, 0.1), "lead_awg": 20},
    "CP35147": {"imax": 3.5, "vmax": 2.1, "qmax": {27: 3.9, 50: 4.3}, "dtmax": {27: 68.0, 50: 75.0}, "r_ac_ohm": 0.44, "size_mm": (15.0, 15.0, 4.7), "tol_mm": (0.3, 0.3, 0.1), "lead_awg": 20},
    "CP20151": {"imax": 2.0, "vmax": 3.8, "qmax": {27: 3.7, 50: 4.0}, "dtmax": {27: 66.0, 50: 72.0}, "r_ac_ohm": 1.6, "size_mm": (15.0, 15.0, 5.02), "tol_mm": (0.3, 0.3, 0.1), "lead_awg": 22},
}
COMPRESSION_MPA = 1.0        # 'assembly compression 1 MPa' -- SOURCED from the Same Sky CP50141 datasheet SPECIFICATIONS table (single value, no tolerance band; same figure across the CP50/CP39H/CP90H family)


def compression_force_n(module: str) -> float:
    s = RATINGS[module]["size_mm"]
    return COMPRESSION_MPA * s[0] * s[1]               # MPa x mm^2 = N


def load_curves(module: str):
    """{Th: {'Q': {I: [(dT, Q)]}, 'V': {I: [(dT, V)]}}}  plus the per-row metadata of the first row."""
    out, meta = {}, None
    with open(DIR / f"{module}_curves.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            meta = meta or r
            th, qty, cur = int(r["Th_C"]), r["quantity"][0], float(r["current_A"])
            out.setdefault(th, {"Q": {}, "V": {}})[qty].setdefault(cur, []).append((float(r["dT_K"]), float(r["value"])))
    for th in out:
        for qty in ("Q", "V"):
            for cur in out[th][qty]:
                out[th][qty][cur].sort()
    return out, meta


def _lagrange3(pts, x):
    """Quadratic Lagrange interpolation through the (up to) three tabulated points nearest to x. (Q is quadratic in I physically; scipy.interpolate is not used because it
    is blocked by the Application Control policy on this machine.)"""
    near = sorted(pts, key=lambda p: abs(p[0] - x))[:3]
    if len(near) == 1:
        return near[0][1]
    if len(near) == 2:
        (x0, y0), (x1, y1) = near
        return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    tot = 0.0
    for i, (xi, yi) in enumerate(near):
        w = 1.0
        for j, (xj, _) in enumerate(near):
            if j != i:
                w *= (x - xj) / (xi - xj)
        tot += yi * w
    return tot


@dataclass(frozen=True)
class FitParams:
    alpha: float
    r_ohm: float
    k_w_per_k: float
    th_c: float
    rms_q: float
    max_q: float
    rms_v: float
    max_v: float
    extrapolated: bool = False


class Module:
    def __init__(self, name: str):
        self.name = name
        self.rating = RATINGS[name]
        self.curves, self.meta = load_curves(name)
        self._fit_cache: dict[int, FitParams] = {}

    @property
    def currents(self):
        return sorted(self.curves[27]["Q"])

    # ---- direct reading -------------------------------------------------------------------
    @staticmethod
    def _poly(pts, dt):
        xs, ys = zip(*pts)
        if dt < xs[0] - 1e-9 or dt > xs[-1] + 1e-9:
            return None
        return float(np.interp(dt, xs, ys))

    def _direct(self, th, qty, cur, dt):
        tab = self.curves[th][qty]
        cs = sorted(tab)
        if cur < cs[0] - 1e-9 or cur > cs[-1] + 1e-9:
            return None                                   # below the lowest / above the highest drawn current: not read from the curves
        vals = {c: self._poly(tab[c], dt) for c in cs}
        lo = max(c for c in cs if c <= cur + 1e-9)
        hi = min(c for c in cs if c >= cur - 1e-9)
        if vals[lo] is None or vals[hi] is None:
            return None                                   # a bracketing curve does not reach this dT
        pts = sorted((c, v) for c, v in vals.items() if v is not None)
        return _lagrange3(pts, cur)

    def q_direct(self, th, cur, dt):
        return self._direct(th, "Q", cur, dt)

    def v_direct(self, th, cur, dt):
        return self._direct(th, "V", cur, dt)

    def qmax_curve(self, th, dt):
        """Heat pumped on the manufacturer's Imax curve at this dT (None beyond its end)."""
        return self._poly(self.curves[th]["Q"][max(self.curves[th]["Q"])], dt)

    # ---- fit to the curves --------------------------------------------------------------------
    def fit(self, th: int) -> FitParams:
        if th in self._fit_cache:
            return self._fit_cache[th]
        thk = th + 273.15
        pq = [(c, dt, q) for c, pts in self.curves[th]["Q"].items() for dt, q in pts if q > -1e-6]
        pv = [(c, dt, v) for c, pts in self.curves[th]["V"].items() for dt, v in pts]

        def resid(p):
            a, r, k = p
            rq = [(a * c * (thk - dt) - c * c * r / 2 - k * dt - q) / (0.03 + 0.01 * abs(q)) for c, dt, q in pq]
            rv = [(a * dt + c * r - v) / 0.01 for c, dt, v in pv]
            return rq + rv

        x0 = [self.rating["vmax"] / thk, self.rating["vmax"] / self.rating["imax"] * 0.8, self.rating["qmax"][27] / 70.0]
        sol = least_squares(resid, x0)
        a, r, k = sol.x
        eq = [a * c * (thk - dt) - c * c * r / 2 - k * dt - q for c, dt, q in pq]
        ev = [a * dt + c * r - v for c, dt, v in pv]
        fp = FitParams(a, r, k, th, float(np.sqrt(np.mean(np.square(eq)))), float(np.max(np.abs(eq))), float(np.sqrt(np.mean(np.square(ev)))), float(np.max(np.abs(ev))))
        self._fit_cache[th] = fp
        return fp

    def params_at(self, th_c: float) -> FitParams:
        f27, f50 = self.fit(27), self.fit(50)
        w = (th_c - 27.0) / 23.0
        lin = lambda x27, x50: x27 + (x50 - x27) * w
        return FitParams(lin(f27.alpha, f50.alpha), lin(f27.r_ohm, f50.r_ohm), lin(f27.k_w_per_k, f50.k_w_per_k), th_c, max(f27.rms_q, f50.rms_q), max(f27.max_q, f50.max_q),
                         max(f27.rms_v, f50.rms_v), max(f27.max_v, f50.max_v), extrapolated=not (27.0 <= th_c <= 50.0))

    # ---- data-driven model: quadratic in I at the operating dT, taken from the drawn curves -----------------------------
    def _icoef(self, th, qty, dt):
        """Quadratic-in-current fit of the drawn curves AT THIS dT (no assumption about alpha, R, K); needs >= 3 curves that reach dT. Returns (coef, max_resid, n_curves)."""
        tab = self.curves[th][qty]
        xs, ys = [], []
        for c in sorted(tab):
            v = self._poly(tab[c], dt)
            if v is not None:
                xs.append(c)
                ys.append(v)
        if len(xs) < 3:
            return None
        coef = np.polyfit(xs, ys, 2)
        res = float(np.max(np.abs(np.polyval(coef, xs) - np.array(ys))))
        return coef, res, len(xs)

    def q_model(self, i, dt, th_c):
        """Heat pumped Q(I, dT, Th): quadratic in I through the drawn curves at this dT for Th = 27 and 50 degC, then linear in Th (extrapolated below 27 degC)."""
        c27, c50 = self._icoef(27, "Q", dt), self._icoef(50, "Q", dt)
        if c27 is None or c50 is None:
            return None
        q27, q50 = float(np.polyval(c27[0], i)), float(np.polyval(c50[0], i))
        return q27 + (q50 - q27) * (th_c - 27.0) / 23.0

    def v_model(self, i, dt, th_c):
        c27, c50 = self._icoef(27, "V", dt), self._icoef(50, "V", dt)
        if c27 is None or c50 is None:
            return None
        v27, v50 = float(np.polyval(c27[0], i)), float(np.polyval(c50[0], i))
        return v27 + (v50 - v27) * (th_c - 27.0) / 23.0

    def solve_current_data(self, q_w, dt, th_c):
        """Smallest current in (0, Imax] with q_model(I) = q_w by bisection (None if Imax cannot deliver it). Returns (I, extrapolated_below_lowest_drawn_curve)."""
        imax = self.rating["imax"]
        f = lambda i: self.q_model(i, dt, th_c)
        top = f(imax)
        if top is None or top < q_w:
            return None
        lo, hi = 1e-3, imax
        # q_model is increasing in I over the drawn range; locate the first crossing
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            if f(mid) < q_w:
                lo = mid
            else:
                hi = mid
        i = 0.5 * (lo + hi)
        return i, i < self.currents[0] - 1e-9

    def extrapolation_spread(self, th, dt, i):
        """|Q from the 5-curve quadratic - Q from a quadratic through the 3 lowest curves| at (i, dt): a measure of how much the below-lowest-curve extrapolation depends on the data used."""
        tab = self.curves[th]["Q"]
        xs, ys = [], []
        for c in sorted(tab):
            v = self._poly(tab[c], dt)
            if v is not None:
                xs.append(c)
                ys.append(v)
        if len(xs) < 4:
            return None
        full = float(np.polyval(np.polyfit(xs, ys, 2), i))
        low3 = float(np.polyval(np.polyfit(xs[:3], ys[:3], 2), i))
        return abs(full - low3)

    # ---- model quantities at an arbitrary Th ------------------------------------------------------
    def qc(self, i, tc_k, th_k):
        p = self.params_at(th_k - 273.15)
        return p.alpha * i * tc_k - i * i * p.r_ohm / 2 - p.k_w_per_k * (th_k - tc_k)

    def voltage(self, i, tc_k, th_k):
        p = self.params_at(th_k - 273.15)
        return p.alpha * (th_k - tc_k) + i * p.r_ohm

    def qmax_model(self, tc_k, th_k):
        """Capacity at the rated Imax from the curve-fit model."""
        return self.qc(self.rating["imax"], tc_k, th_k)

    def solve_current(self, q_w, tc_k, th_k):
        p = self.params_at(th_k - 273.15)
        a_tc = p.alpha * tc_k
        disc = a_tc**2 - 2 * p.r_ohm * (q_w + p.k_w_per_k * (th_k - tc_k))
        if disc < 0:
            return None
        i = (a_tc - math.sqrt(disc)) / p.r_ohm
        return i if i <= self.rating["imax"] else None

    def control_sensitivity(self, i, tc_k, th_k, g_load_w_per_k):
        """dTc/dI at fixed hot-side temperature with the load following the rail temperature: -(dQ/dI)/(alpha I + K + G_load)  [K/A]."""
        p = self.params_at(th_k - 273.15)
        dq_di = p.alpha * tc_k - i * p.r_ohm
        return -dq_di / (p.alpha * i + p.k_w_per_k + g_load_w_per_k)

