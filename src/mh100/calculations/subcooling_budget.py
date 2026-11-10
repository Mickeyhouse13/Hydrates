"""Actual fluid temperature and hydrate subcooling, with an uncertainty budget (Phase 7).

    T_fluid = T_rail + dT_offset            dT_sub = T_eq(P) - T_fluid           (T_eq from the validated Klauda-Sandler / P2F curve, absolute P in Pa)
Uncertainty terms (1 sigma, K) are kept in two classes: the offset MEAN is correctable by the rail setpoint, everything else is not.
ASSUMED where flagged; nothing here is a measurement of this apparatus.
"""
from __future__ import annotations

import math

import numpy as np

from . import equilibrium as eq
from . import fluid_temperature as ft

BAR = 1e5


def model_error_stats():
    """P2F cached curve minus experiment (K): Boettger 2016 (13 points) and Chen 2017 measured (6 points). Positive = model T_eq above experiment."""
    m = eq.CachedCurve()
    out = {}
    for name, tab in (("boettger2016", eq.boettger2016()), ("chen2017_measured", eq.chen2017_measured())):
        d = []
        for T, P in zip(tab.T, tab.P):
            if m.p_min <= P <= m.p_max:
                d.append(m.t_eq(P) - T)
        d = np.array(d)
        out[name] = {"n": int(len(d)), "mean_K": float(d.mean()), "rms_K": float(np.sqrt((d**2).mean())), "max_abs_K": float(np.abs(d).max())}
    return out


def dteq_dp_k_per_bar(p_bar, h_bar=0.5):
    m = eq.CachedCurve()
    return (m.t_eq((p_bar + h_bar) * BAR) - m.t_eq((p_bar - h_bar) * BAR)) / (2 * h_bar)


def rail_setpoint(p, t_fluid_k, offset_fn):
    return ft.solve_rail_setpoint(lambda tf: offset_fn(tf), t_fluid_k)


def uncertainty_budget(p_bar, offset_sigma_k, axial_span_k=0.01, pt100_bound_k=None, t_rail_c=5.0, control_sigma_k=0.10, pressure_bound_bar=1.035,
                       model_sigma_k=None):
    """1-sigma components of the subcooling uncertainty [K] and their RSS. pt100 bound default: IEC 60751 class A at T (0.15 + 0.002|T|), uniform -> /sqrt(3).
    Pressure bound default 0.5 % of a 207 bar range (published WIKA A-10 'up to 207 bar, +/-0.5 %'; the actual range of the installed transducer is UNKNOWN), uniform.
    model_sigma default = RMS of the P2F error against Boettger 2016 + Chen 2017."""
    pt = (0.15 + 0.002 * abs(t_rail_c)) if pt100_bound_k is None else pt100_bound_k
    st = model_error_stats()
    ms = model_sigma_k if model_sigma_k is not None else math.sqrt(0.5 * (st["boettger2016"]["rms_K"] ** 2 + st["chen2017_measured"]["rms_K"] ** 2))
    comp = {
        "offset (contact/seating, MC sigma)": offset_sigma_k,
        "rail sensor (PT100 class A, uniform)": pt / math.sqrt(3),
        "controller regulation (ASSUMED)": control_sigma_k,
        "axial non-uniformity over the visible length (uniform)": axial_span_k / math.sqrt(12),
        "pressure reading x dT_eq/dP (uniform)": abs(dteq_dp_k_per_bar(p_bar)) * pressure_bound_bar / math.sqrt(3),
        "equilibrium model vs experiment (RMS)": ms,
    }
    comp["RSS"] = math.sqrt(sum(v * v for v in comp.values()))
    return comp
