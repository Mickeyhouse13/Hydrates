"""Thermoelectric-module model from RATED PARAMETERS (Imax, Vmax, Qmax, dTmax at a stated hot-side temperature) and a candidate matrix.

LIMITATION (do not hide): manufacturer performance CURVES were not extracted (the datasheet PDFs hold them as graphics). The standard linear
model below is fitted to the rated points and reproduces them only approximately (see `rating_check`); selection must be confirmed against the
manufacturer curves / calculators at the real operating point. Candidates marked UNVERIFIED come from search snippets, not the manufacturer page.

Model (per module): alpha = Vmax/Th_r ; R = (Th_r - dTmax)/Th_r * Vmax/Imax ; K = (Th_r - dTmax)/(2 Th_r dTmax) * Vmax Imax   [Th_r in K]
  Qc = alpha I Tc - I^2 R/2 - K dT ;  V = alpha dT + I R ;  P = V I ;  Qh = Qc + P.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Module:
    name: str
    th_rating_c: float
    imax_a: float
    vmax_v: float
    qmax_w: float
    dtmax_k: float
    size_mm: tuple          # L, W, H
    sealed: bool | None
    status: str
    source: str

    @property
    def th_r(self):
        return self.th_rating_c + 273.15

    @property
    def alpha(self):
        return self.vmax_v / self.th_r

    @property
    def r_ohm(self):
        return (self.th_r - self.dtmax_k) / self.th_r * self.vmax_v / self.imax_a

    @property
    def k_w_per_k(self):
        return (self.th_r - self.dtmax_k) / (2 * self.th_r * self.dtmax_k) * self.vmax_v * self.imax_a

    def qc(self, i, tc_k, th_k):
        return self.alpha * i * tc_k - i * i * self.r_ohm / 2 - self.k_w_per_k * (th_k - tc_k)

    def voltage(self, i, tc_k, th_k):
        return self.alpha * (th_k - tc_k) + i * self.r_ohm

    def rating_check(self):
        """Model Qmax at dT=0, Th = rating vs the datasheet Qmax (relative error)."""
        q = self.qc(self.imax_a, self.th_r, self.th_r)
        return q, (q - self.qmax_w) / self.qmax_w


MANUFACTURER_PAGE = "manufacturer product page retrieved 2026-11-10 (ratings only; curves are in the PDF datasheet and were not extracted)"
SNIPPET = "UNVERIFIED: search-result snippet only; manufacturer datasheet not retrieved"

CANDIDATES = [
    Module("Same Sky CP040-3032", 27, 4.0, 17.2, 40.3, 70, (30, 30, 3.2), True, "ratings per manufacturer page", MANUFACTURER_PAGE),
    Module("Same Sky CP049-3042-A", 27, 4.9, 9.3, 28.6, 74, (30, 30, 4.2), False, "ratings per manufacturer page", MANUFACTURER_PAGE),
    Module("Laird ZT4,12,F1,3030,TB", 25, 3.9, 16.4, 35.0, 74, (30, 30, 3.6), None, "UNVERIFIED", SNIPPET + " (Qmax value as quoted by the snippet)"),
    Module("P&N TES1-127030", 25, 3.0, 15.4, 25.7, 67, (30, 30, None), None, "UNVERIFIED", SNIPPET + " (height not stated)"),
]


def area_scaled(m: Module, f: float) -> Module:
    """HYPOTHETICAL module of the same couple count/thickness with pellet area scaled by f (Imax, Qmax scale with f; Vmax, dTmax unchanged:
    R ~ 1/f, K ~ f). NOT a catalogue part: it shows how the module size should be chosen before searching catalogues."""
    side = math.sqrt(f)
    size = tuple(None if v is None else round(v * (side if i < 2 else 1.0), 2) for i, v in enumerate(m.size_mm))
    return Module(f"{m.name} area x{f:g} (HYPOTHETICAL)", m.th_rating_c, m.imax_a * f, m.vmax_v, m.qmax_w * f, m.dtmax_k, size, m.sealed,
                  "HYPOTHETICAL scaling, not a product", m.source)


def solve_current(m: Module, q_per_module_w, tc_k, th_k):
    """Smallest current delivering q at (Tc, Th); None if the module cannot (exceeds its Qc-max current or Imax)."""
    a_tc = m.alpha * tc_k
    disc = a_tc**2 - 2 * m.r_ohm * (q_per_module_w + m.k_w_per_k * (th_k - tc_k))
    if disc < 0:
        return None
    i = (a_tc - math.sqrt(disc)) / m.r_ohm
    return i if i <= m.imax_a else None


def operating_point(m: Module, n_modules, q_cold_w, t_rail_k, t_coolant_k, r_if_cold=0.10, r_plate_to_coolant=0.25, r_if_hot=0.10):
    """Electrically series, thermally parallel array. Cold face = rail - Q R_if_cold; hot face = coolant + Qh (R_if_hot + R_plate)  [R in K/W, ASSUMED]."""
    tc = t_rail_k - q_cold_w * r_if_cold
    th = t_coolant_k + q_cold_w * (r_if_hot + r_plate_to_coolant)
    for _ in range(30):
        i = solve_current(m, q_cold_w / n_modules, tc, th)
        if i is None:
            return {"feasible": False, "Tc_K": tc, "Th_K": th}
        qh = q_cold_w + n_modules * m.voltage(i, tc, th) * i
        th_new = t_coolant_k + qh * (r_if_hot + r_plate_to_coolant)
        if abs(th_new - th) < 1e-6:
            break
        th = th_new
    p_el = n_modules * m.voltage(i, tc, th) * i
    dt = th - tc
    qc_cap = n_modules * m.qc(m.imax_a, tc, th)
    return {"feasible": True, "I_A": i, "I_over_Imax": i / m.imax_a, "V_total_V": n_modules * m.voltage(i, tc, th), "P_el_W": p_el,
            "COP": q_cold_w / p_el if p_el > 0 else float("inf"), "Qh_W": qh, "Tc_K": tc, "Th_K": th, "dT_K": dt,
            "Qc_cap_at_Imax_W": qc_cap, "capacity_ratio": qc_cap / q_cold_w}
