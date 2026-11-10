"""Hot-side heat path and TEC electrical routing (no TEC module is selected; all module figures are parameters, not a selection).

Energy balance: Qh = Qc + P_el, P_el = Qc / COP. COP is swept (the real value depends on the unselected module and on the hot-cold temperature difference).
Heat-rejection options are compared by the sink thermal resistance they can deliver; textbook convection coefficients are ASSUMED ranges.
The TEC power leads attach to the HOT side: they add Joule heat to the hot node and are not a cold-node conduction path.
"""
from __future__ import annotations

import math

K_CU, RHO_CU = 390.0, 1.68e-8
K_MANGANIN, RHO_MANGANIN = 22.0, 4.8e-7        # ASSUMED order-of-magnitude values
AWG_MM = {20: 0.812, 22: 0.644, 24: 0.511, 26: 0.405, 28: 0.321, 30: 0.255, 32: 0.202, 36: 0.127}
H_NAT = (5.0, 12.0)        # W/m2K natural convection + radiation (ASSUMED)
H_FORCED = (25.0, 60.0)    # W/m2K forced air (ASSUMED)


def tec_hot_side(qc_w, cop):
    """(P_el, Qh) for cold-side load qc at coefficient of performance cop."""
    p = qc_w / cop
    return p, qc_w + p


def sink_resistance_required(qh_w, dT_hot_k):
    """K/W from the heat block to ambient so the hot block stays within dT_hot_k of ambient."""
    return dT_hot_k / qh_w


def fin_area_for(r_k_w, h, eta=0.7):
    """Wetted fin area [m2] giving thermal resistance r at coefficient h and fin efficiency eta."""
    return 1.0 / (r_k_w * h * eta)


def strap_resistance(length_m, area_m2, k=K_CU):
    return length_m / (k * area_m2)


def strap_area_for(r_k_w, length_m, k=K_CU):
    return length_m / (k * r_k_w)


def base_temperature_rise(q_into_base_w, h=8.0, area_m2=2 * 0.12 * 0.07):
    """Rise of a base plate heated by q (both faces exposed, natural convection + radiation ASSUMED)."""
    return q_into_base_w / (h * area_m2)


def lead_resistance(d_mm, length_m, rho=RHO_CU):
    return rho * length_m / (math.pi / 4 * (d_mm * 1e-3) ** 2)


def lead_joule_w(i_a, d_mm, length_m, rho=RHO_CU):
    """Joule heat per lead [W]."""
    return i_a**2 * lead_resistance(d_mm, length_m, rho)


def lead_voltage_drop_v(i_a, d_mm, length_m, n_leads=2, rho=RHO_CU):
    return i_a * lead_resistance(d_mm, length_m, rho) * n_leads


def cold_end_lead_heat_w(i_a, d_mm, length_m, dT, k=K_CU, rho=RHO_CU):
    """For a lead whose cold end sits on a COLD node (e.g. PT100 / any lead that does attach cold): conduction + half the Joule heat."""
    a = math.pi / 4 * (d_mm * 1e-3) ** 2
    return k * a * dT / length_m + 0.5 * i_a**2 * rho * length_m / a


def optimal_cold_lead_area_m2(i_a, length_m, dT, k=K_CU, rho=RHO_CU):
    """Area minimising cold_end_lead_heat: A = I L sqrt(rho / (2 k dT))."""
    return i_a * length_m * math.sqrt(rho / (2 * k * dT))
