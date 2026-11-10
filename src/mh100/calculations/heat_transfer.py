"""8.8 Heat transfer building blocks. Stage temperature != fluid temperature.

Conductivities and heat of formation are INPUTS with explicit status; none are embedded as verified.
"""
import math


def r_cond_cyl(r_o, r_i, k, length):
    """R = ln(ro/ri) / (2 pi k L) [K/W]"""
    if r_o <= r_i:
        raise ValueError("r_o must exceed r_i")
    return math.log(r_o / r_i) / (2.0 * math.pi * k * length)


def wall_resistance(d_id, d_silica, d_finished, k_silica, k_coating, length):
    """Series silica + coating radial resistance, full-circumference contact (best case)."""
    r1, r2, r3 = d_id / 2, d_silica / 2, d_finished / 2
    return r_cond_cyl(r2, r1, k_silica, length) + r_cond_cyl(r3, r2, k_coating, length)


def sensible_heat(mdot, cp, dT):
    """Q = mdot cp dT [W]"""
    return mdot * cp * dT


def hydrate_formation_power(n_ch4_dot, dh_per_mol, conversion=1.0):
    """Upper bound when conversion=1. dh_per_mol [J/mol CH4] must be a verified literature input."""
    return n_ch4_dot * dh_per_mol * conversion


def contact_fraction_note():
    return "Groove contact is partial; full-circumference conduction is a lower bound on resistance."
