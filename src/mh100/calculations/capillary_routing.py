"""Capillary routing and length, now that Molex gives a minimum bend radius (42.1 mm, 40 kpsi, lifetime; 2026-11-15).

1. Bend stress          sigma_b = E (D_silica/2) / R                               (mechanical.bending_stress)
2. S-bend (two equal arcs of radius R) giving a lateral offset h:
       h = 2R(1 - cos th),  axial length x = 2R sin th = sqrt(4 h R - h^2),  arc length s = 2 R th        (exact geometry)
3. Cartridge lift with the ends still held in the fittings: free span a, clamped-guided beam with end offset delta:
       max curvature kappa = 6 delta / a^2  ->  delta_max = a^2 / (6 R_min)                (Euler-Bernoulli, small slope)
4. Free span thermal behaviour (capillary as a fin from the cold carrier to ambient):
       m = sqrt(h_o P / (k A)),  theta(x) = theta_0 exp(-m x)                               (long-fin solution)
   with P the coated perimeter, A the silica cross-section (coating conduction neglected: k_AF << k_SiO2 and 15 um thick).
   Cold extension beyond the rail where T < T_eq:  x_c = ln((T_amb - T_rail)/(T_amb - T_eq)) / m.
5. Straight-length budget: L = L_rail + 2 L_carrier + 2 L_free + 2 L_engage, with L_free set by the larger of the thermal
   requirement (n fin lengths) and the geometric requirement (fitting outside the purged enclosure + tool clearance).
Inputs marked ASSUMED in the report are placeholders (outside coefficient, tool clearance, engagement length).
"""
from __future__ import annotations

import math

from . import mechanical as mech


def bend_stress_Pa(silica_od_m: float, radius_m: float) -> float:
    return mech.bending_stress(silica_od_m, radius_m)


def s_bend(offset_m: float, radius_m: float) -> dict:
    """Geometry of an S-bend with two arcs of radius R producing a lateral offset h (h <= 4R)."""
    if not 0 <= offset_m <= 4 * radius_m:
        raise ValueError("offset must be in [0, 4R]")
    th = math.acos(1.0 - offset_m / (2.0 * radius_m))
    return {"theta_rad": th, "axial_m": 2.0 * radius_m * math.sin(th), "arc_m": 2.0 * radius_m * th,
            "axial_check_m": math.sqrt(max(4.0 * offset_m * radius_m - offset_m**2, 0.0))}


def max_lift_with_ends_held(free_span_m: float, r_min_m: float = mech.MIN_BEND_RADIUS_M) -> float:
    """Largest vertical cartridge displacement [m] that keeps curvature <= 1/R_min over a clamped-guided free span."""
    return free_span_m**2 / (6.0 * r_min_m)


def fin_parameter(h_out: float, d_out_m: float, silica_od_m: float, id_m: float, k_silica: float = 1.4) -> float:
    perim = math.pi * d_out_m
    area = math.pi / 4.0 * (silica_od_m**2 - id_m**2)
    return math.sqrt(h_out * perim / (k_silica * area))


def cold_extension_m(m: float, t_amb: float, t_rail: float, t_eq: float) -> float:
    """Distance beyond the cold support over which the wall stays below T_eq (0 if the rail is above T_eq)."""
    if t_rail >= t_eq:
        return 0.0
    return math.log((t_amb - t_rail) / (t_amb - t_eq)) / m


def straight_length_budget(rail_mm: float, carrier_mm: float, free_mm: float, engage_mm: float) -> float:
    return rail_mm + 2 * carrier_mm + 2 * free_mm + 2 * engage_mm


def advective_length_m(q_liquid_m3_s: float, h_out: float, d_out_m: float, rho_cp: float = 4.2e6) -> float:
    """Downstream relaxation length of the fluid temperature leaving the cold zone, L_f = (rho cp Q) R', with R' ~ 1/(h_o pi D)
    (outside film dominates; silica wall 0.14 K m/W and the bore are neglected). Gas heat capacity neglected (methane rho cp ~1 % of water)."""
    return rho_cp * q_liquid_m3_s / (h_out * math.pi * d_out_m)
