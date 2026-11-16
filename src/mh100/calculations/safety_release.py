"""Methane release on capillary failure: inventory, choked flow through the open bore, enclosure flammability, stored energy.

Inventory upstream of the break = gas-side volume (pump cylinder + line + tee) at pressure P:  n = P V / (Z R T).
Open-bore discharge (sheared capillary, pump holding P): choked isentropic flow of an ideal gas through area A = pi r^2,
    m_dot = C_d A P sqrt(gamma / (R_s T)) (2/(gamma+1))^((gamma+1)/(2(gamma-1)))          (choked while P_up/P_amb > 1.84)
with C_d = 0.6-0.8 for a sharp bore (ASSUMED). Capillary friction (L/D ~ 500) lowers this; the value is an upper bound.
Enclosure: well-mixed volume V_e with purge Q_p; methane fraction y(t) = (q/(q+Q_p)) (1 - exp(-(q+Q_p) t / V_e)) for a leak q (vol at 1 atm).
Lower flammability limit of methane in air: 5.0 vol % (4.4 % in some references; 4.4 used as the conservative bound).
Stored energy of the compressed gas (isothermal availability relative to atmosphere): W = P V ln(P/P_atm) - (P - P_atm) V.
"""
from __future__ import annotations

import math

R = 8.314462618
R_S = 518.28         # J/kg/K methane
GAMMA = 1.31         # methane at ~280 K, low-pressure value (ASSUMED constant)
LFL = 0.044          # conservative lower flammability limit, volume fraction
P_ATM = 101325.0
STD_MOLAR_VOL = 0.022414


def inventory_mol(v_m3: float, p_pa: float, t_k: float, z: float) -> float:
    return p_pa * v_m3 / (z * R * t_k)


def choked_mass_flow(p_pa: float, t_k: float, r_m: float, cd: float = 0.7) -> float:
    a = math.pi * r_m**2
    g = GAMMA
    return cd * a * p_pa * math.sqrt(g / (R_S * t_k)) * (2.0 / (g + 1.0)) ** ((g + 1.0) / (2.0 * (g - 1.0)))


def enclosure_fraction(q_std_m3_s: float, q_purge_m3_s: float, v_e_m3: float, t_s: float) -> float:
    k = (q_std_m3_s + q_purge_m3_s) / v_e_m3
    return q_std_m3_s / (q_std_m3_s + q_purge_m3_s) * (1.0 - math.exp(-k * t_s))


def time_to_lfl(q_std_m3_s: float, q_purge_m3_s: float, v_e_m3: float, lfl: float = LFL) -> float:
    """Seconds until the well-mixed enclosure reaches the LFL; inf if the steady fraction stays below it."""
    y_inf = q_std_m3_s / (q_std_m3_s + q_purge_m3_s)
    if y_inf <= lfl:
        return math.inf
    k = (q_std_m3_s + q_purge_m3_s) / v_e_m3
    return -math.log(1.0 - lfl / y_inf) / k


def max_leak_for_lfl(q_purge_m3_s: float, lfl: float = LFL) -> float:
    """Largest continuous leak (std m3/s) the purge keeps below the LFL at steady state."""
    return q_purge_m3_s * lfl / (1.0 - lfl)


def stored_energy_j(v_m3: float, p_pa: float) -> float:
    return p_pa * v_m3 * math.log(p_pa / P_ATM) - (p_pa - P_ATM) * v_m3
