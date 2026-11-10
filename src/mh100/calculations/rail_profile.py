"""Axial temperature profile of the cold rail with ACTIVE (Peltier) extraction over the module footprint.

Model: 1-D steady conduction in the copper rail, k A T'' = e'(x) - q'(x):  q' = uniform distributed gain (W/m, cover/frame/convection reaching the rail),
Q_end = concentrated gain at each rail end (capillary conduction + the T2 carriers), e'(x) = uniform extraction (Peltier-pumped heat flux) over the module span,
sized so that the total extracted heat equals the total gain (steady state). Temperatures are relative to the rail centre.
This corrects the Phase 6 statement "0.36 K gradient": 0.36 K was the end rise above a PASSIVE-conductance sink (K/A), not an end-to-centre gradient.
The extraction flux is lumped (a controller holds the PT100 temperature); interface resistance between module and rail is not in the profile.
"""
from __future__ import annotations

import numpy as np


def profile(rail_length_m=0.06, width_m=12e-3, thick_m=4e-3, k=390.0, q_dist_w=0.40, q_end_w=0.043, module_span_m=None, n=601):
    """Return (x [m], T - T(0) [K]) for x in [-L/2, L/2]. module_span None -> extraction over the full rail length."""
    L = rail_length_m
    x = np.linspace(-L / 2, L / 2, n)
    dx = x[1] - x[0]
    ka = k * width_m * thick_m
    span = L if module_span_m is None else min(module_span_m, L)
    src = np.full(n, q_dist_w / L * dx)                      # W per node, uniform gain
    src[0] += q_end_w
    src[-1] += q_end_w
    src[0] -= q_dist_w / L * dx / 2                          # half cells at the ends
    src[-1] -= q_dist_w / L * dx / 2
    inside = np.abs(x) <= span / 2 + 1e-12
    total = src.sum()
    ext = np.where(inside, 1.0, 0.0)
    ext = ext / ext.sum() * total
    net = src - ext                                          # W per node, + = heating
    # flux balance from the centre outward: conductive flux F_{i+1/2} = ka (T_i - T_{i+1})/dx must carry the accumulated net heating of the outer part
    mid = n // 2
    T = np.zeros(n)
    flux = np.cumsum(net[::-1])[::-1]                        # heat entering from node i to the end (outer sums)
    # right half: T_{i+1} = T_i + F_i dx / ka  with F_i = heat that must flow inward through the segment (i, i+1) = sum of net over nodes > i
    right = np.cumsum(net[::-1])[::-1]
    for i in range(mid, n - 1):
        T[i + 1] = T[i] + right[i + 1] * dx / ka
    left = np.cumsum(net)
    for i in range(mid, 0, -1):
        T[i - 1] = T[i] + left[i - 1] * dx / ka
    return x, T


def summary(x, T, visible_m=0.027, sensor_x_m=0.022):
    c = float(T[len(T) // 2])
    mask = np.abs(x) <= visible_m / 2
    return {"end_minus_centre_K": float(max(T[0], T[-1]) - c), "visible_span_K": float(T[mask].max() - T[mask].min()),
            "sensor_minus_centre_K": float(np.interp(sensor_x_m, x, T) - c)}


def analytic_full_length(q_end_w, rail_length_m=0.06, width_m=12e-3, thick_m=4e-3, k=390.0):
    """Check case: uniform gain matched by uniform extraction over the full length, end loads only: T(L/2) - T(0) = Q_end L / (4 k A)."""
    return q_end_w * rail_length_m / (4 * k * width_m * thick_m)
