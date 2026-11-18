"""Stopped-flow operation: what a stationary charge in the cooled capillary can do once a hydrate film forms.

Charge: gas fraction eps_g of the cooled volume V holds n_g = eps_g V c_g mol CH4; water n_w = (1-eps_g) V rho_w / M_w.
Stoichiometric limit: hydrate CH4.n_h H2O; water convertible by the gas on hand = n_g n_h; gas needed for all the water = n_w / n_h.
Film consumption: a film of thickness delta_h spreading at v over a bubble of radius r_b consumes
    dn/dt = 2 pi r_b v delta_h rho_h / M_h           [mol CH4 / s]        (lateral growth only; thickening excluded)
and one bubble of length L_b is covered in L_b / v, consuming n_cover = 2 pi r_b L_b delta_h rho_h / M_h.
Isolated charge (both valves closed, rigid volume): the gas lost to hydrate lowers the pressure, ideal-gas isothermal
    dP / P = - dn / n_g_total   (n_g_total includes any gas-side dead volume at the same pressure)
and the subcooling falls by dT_eq/dP * dP. In constant-pressure mode the pump replaces the gas and dP = 0.
"""
from __future__ import annotations

import math

M_W, M_CH4 = 0.01801528, 0.016043


def charge(v_m3: float, eps_g: float, c_g_mol_m3: float, rho_w: float = 1000.0, n_h: float = 5.75) -> dict:
    n_g = eps_g * v_m3 * c_g_mol_m3
    n_w = (1.0 - eps_g) * v_m3 * rho_w / M_W
    return {"n_g_mol": n_g, "n_w_mol": n_w, "water_convertible_frac": min(n_g * n_h / n_w, 1.0),
            "gas_needed_for_all_water_mol": n_w / n_h, "gas_limited": n_g * n_h < n_w}


def hydrate_molar_density(rho_h: float = 920.0, n_h: float = 5.75) -> float:
    return rho_h / (M_CH4 + n_h * M_W)


def film_consumption_mol_s(r_b: float, v: float, delta_h: float, rho_h: float = 920.0, n_h: float = 5.75) -> float:
    return 2.0 * math.pi * r_b * v * delta_h * hydrate_molar_density(rho_h, n_h)


def cover_one_bubble(r_b: float, l_b: float, v: float, delta_h: float, rho_h: float = 920.0, n_h: float = 5.75) -> dict:
    n = 2.0 * math.pi * r_b * l_b * delta_h * hydrate_molar_density(rho_h, n_h)
    return {"t_cover_s": l_b / v, "n_ch4_mol": n}


def isolated_pressure_drop(dn_mol: float, n_g_total_mol: float, p_pa: float) -> float:
    """Pressure fall [Pa] when dn mol of gas leaves a rigid isothermal gas volume holding n_g_total."""
    return p_pa * dn_mol / n_g_total_mol
