"""Hydrate equilibrium in mesopores (e.g. SBA-15 / SBA-16 coatings): a Gibbs-Thomson ESTIMATE of how much lower the
dissociation temperature is for hydrate inside a cylindrical pore than in bulk water.

    dT / T_bulk = - 2 * gamma_hw * cos(theta) * v_H / (dH * r)

gamma_hw  hydrate-water interfacial energy: nucleation_hazard.SIGMA_SL and its stated range 0.010-0.040 J/m² (ASSUMED,
          the most uncertain input), so the shift is reported as a range, not one number.
cos theta wetting of the pore wall by water against hydrate: 1 (water wets silica), which gives the LARGEST shift.
v_H       hydrate volume per mole of guest: sI cell (1.2 nm, 46 waters) and the ideal hydration number (5.75 waters
          per guest), both as already used in nucleation_hazard.
dH        dissociation enthalpy per mole of guest, from the slope of the bulk equilibrium curve itself (Clausius-
          Clapeyron with an ideal gas, z = 1; real-gas z < 1 would lower it by roughly the vapour's compressibility).
r         pore radius = pore diameter / 2.

It applies to hydrate formed INSIDE the pores only; water filling the capillary bore keeps the bulk equilibrium. It is a
labelled estimate for comparing coatings, never used as the subcooling itself."""
from __future__ import annotations

import math

import numpy as np

from .nucleation_hazard import N_HYD, NA, R_GAS, SIGMA_SL

V_PER_WATER_M3 = (1.2e-9) ** 3 / 46            # sI unit cell 1.2 nm, 46 waters (nucleation_hazard.V_HYD derivation)
GAMMA_RANGE = (0.010, 0.040)                   # J/m², nucleation_hazard.SIGMA_SL docstring range
COS_THETA = 1.0


def enthalpy_from_curve(T_K, P_Pa) -> float:
    """Dissociation enthalpy [J/mol guest] from d ln P / d(1/T) of an equilibrium curve (ideal-gas Clausius-Clapeyron)."""
    slope = np.polyfit(1.0 / np.asarray(T_K, float), np.log(np.asarray(P_Pa, float)), 1)[0]
    return float(-slope * R_GAS)


def pore_shift_k(t_bulk_k: float, pore_diameter_nm: float, dh_j_mol: float, gamma: float = SIGMA_SL,
                 hydration_number: float = N_HYD) -> float:
    """How far below the bulk equilibrium temperature hydrate in a pore of this diameter dissociates [K, positive]."""
    if not (pore_diameter_nm > 0 and dh_j_mol > 0 and t_bulk_k > 0):
        raise ValueError("pore diameter, enthalpy and temperature must be positive")
    r = pore_diameter_nm * 1e-9 / 2
    v_h = hydration_number * V_PER_WATER_M3 * NA                      # m³ per mol guest
    return t_bulk_k * 2 * gamma * COS_THETA * v_h / (dh_j_mol * r)


def pore_estimate(t_bulk_k: float, pore_diameter_nm: float, dh_j_mol: float) -> dict:
    """The estimate with its range over the interfacial-energy uncertainty, ready to show beside the bulk subcooling."""
    lo, hi = (pore_shift_k(t_bulk_k, pore_diameter_nm, dh_j_mol, g) for g in GAMMA_RANGE)
    mid = pore_shift_k(t_bulk_k, pore_diameter_nm, dh_j_mol)
    return {"shift_k": mid, "shift_range_k": [lo, hi], "t_eq_pore_c": t_bulk_k - mid - 273.15,
            "pore_diameter_nm": pore_diameter_nm, "gamma_j_m2": SIGMA_SL, "gamma_range_j_m2": list(GAMMA_RANGE),
            "dh_kj_mol": dh_j_mol / 1e3, "cos_theta": COS_THETA, "hydration_number": N_HYD,
            "basis": "Gibbs-Thomson ESTIMATE for hydrate inside the coating's pores (cylindrical pore, water-wet wall, "
                     "interfacial energy assumed); bulk water in the capillary keeps the bulk equilibrium"}


def is_finite_estimate(d: dict) -> bool:
    return all(math.isfinite(v) for v in (d["shift_k"], *d["shift_range_k"]))
