"""Lid / notch seal leakage and humidity ingress for the purged enclosure.

The purge keeps the enclosure at a small OVERPRESSURE, so pressure-driven ingress of room air is suppressed; humid air then enters by
DIFFUSION through the seal gaps against the purge outflow. Both paths are estimated from gap geometry. Gap heights, seal widths and the
overpressure are ASSUMED/placeholder (the seals are not designed); results size the allowed gap, they do not prove a seal works.
"""
from __future__ import annotations

import math

import CoolProp.CoolProp as CP

P_ATM = 101325.0
D_H2O_AIR = 2.5e-5        # m2/s binary diffusion of water vapour in air/N2 near room temperature (textbook order, ASSUMED)
MU_N2 = 1.75e-5


def slit_flow_m3_s(h_m, width_m, length_m, dp_pa, mu=MU_N2):
    """Laminar pressure-driven flow through a slit of gap h, perimeter width `width`, flow length `length`: Q = h^3 w dP / (12 mu L)."""
    return h_m**3 * width_m * dp_pa / (12 * mu * length_m)


def slit_flow_slpm(h_m, width_m, length_m, dp_pa):
    q = slit_flow_m3_s(h_m, width_m, length_m, dp_pa)
    return q * 60.0 * 1e3 * (P_ATM + dp_pa) / P_ATM * (273.15 / 295.15)          # approx standard litres/min


def annulus_leak_m3_s(d_m, h_m, length_m, dp_pa, mu=MU_N2):
    """Concentric annulus (a capillary through a notch seal with radial clearance h): Q = pi d h^3 dP / (12 mu L)."""
    return math.pi * d_m * h_m**3 * dp_pa / (12 * mu * length_m)


def vapour_density_kg_m3(t_k=295.15, rh=0.5):
    w = CP.HAPropsSI("W", "T", t_k, "P", P_ATM, "R", rh)
    rho_air = 1.0 / CP.HAPropsSI("V", "T", t_k, "P", P_ATM, "R", rh)
    return w / (1 + w) * rho_air


def diffusion_ingress_kg_s(gap_m, width_m, length_m, t_k=295.15, rh=0.5, d=D_H2O_AIR):
    """Water-vapour diffusion through a slit of cross-section gap x width and flow length `length` (Fick, concentration to ~0 inside)."""
    return d * gap_m * width_m * vapour_density_kg_m3(t_k, rh) / length_m


def dew_point_from_ingress(purge_slpm, ingress_kg_s, t_gas=295.15):
    """Well-mixed dew point [K] when ingress_kg_s of water is carried by the dry purge."""
    mdot = purge_slpm * 1e-3 / 60.0 * 1.2504
    if mdot <= 0:
        return CP.HAPropsSI("D", "T", t_gas, "P", P_ATM, "R", 0.5)
    w = ingress_kg_s / mdot
    return CP.HAPropsSI("D", "T", t_gas, "P", P_ATM, "W", w)


def perimeter_m(p):
    ex, ey = (p.base[0] - 2 * p.enclosure_inset) * 1e-3, (p.base[1] - 2 * p.enclosure_inset) * 1e-3
    return 2 * (ex + ey)
