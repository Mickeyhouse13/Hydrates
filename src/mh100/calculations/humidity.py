"""Brief section 8.13: humidity and condensation, keeping the three water inventories separate.

  1. Room air entering the optical enclosure  -> dew point vs the coldest exposed surface (condensation/frost on optics).
     The purge/leak balance that sets the enclosure dew point is in moisture_balance.py (Phase 6); this module only states the
     requirement it must meet.
  2. Water vapour in the methane SUPPLY        -> frost/dew point of the feed line at line pressure (cylinder specification).
  3. Liquid water from the pump                 -> the reactor is water-saturated regardless; vapour carried away by the gas is
     compared with the liquid feed.

Equations
  Room dew point: CoolProp humid-air (HAPropsSI, ASHRAE RP-1485), 1 atm.
  Feed-line frost/dew point: water partial pressure p_w = y_w * P_line (ideal mixing, enhancement factor ~1, ASSUMED);
    solve p_w = p_sat(T), with p_sat over ice below 273.16 K (Murphy & Koop 2005, eq. 7; equation quoted, paper not re-read here)
    and over liquid above (CoolProp IAPWS-95).
  Saturated water content of the methane-rich gas in the reactor: y_w ~ E * p_sat(T) / P with E = 1 (ASSUMED; real E > 1 at 50 bar,
    so this is a LOWER bound on water carried by the gas).
"""
from __future__ import annotations

import math

import CoolProp.CoolProp as CP
from scipy.optimize import brentq

P_ATM = 101325.0
T_TRIPLE = 273.16


def p_sat_ice(T: float) -> float:
    """Saturation vapour pressure over hexagonal ice [Pa], Murphy & Koop (2005) eq. 7, valid T > 110 K."""
    return math.exp(9.550426 - 5723.265 / T + 3.53068 * math.log(T) - 0.00728332 * T)


def p_sat_water(T: float) -> float:
    """Saturation pressure over liquid water [Pa] (CoolProp IAPWS-95), T >= triple point."""
    return CP.PropsSI("P", "T", T, "Q", 0, "Water")


def p_sat(T: float) -> float:
    return p_sat_ice(T) if T < T_TRIPLE else p_sat_water(T)


def room_dew_point_K(t_k: float, rh: float) -> float:
    """Dew point of room air at 1 atm (frost point if below 0 C is not distinguished by HAPropsSI)."""
    if not 0.0 < rh <= 1.0:
        raise ValueError("rh must be in (0, 1]")
    return CP.HAPropsSI("D", "T", t_k, "P", P_ATM, "R", rh)


def condensation_margin_K(t_surface_k: float, t_amb_k: float, rh: float) -> float:
    """Surface temperature minus room dew point; negative => condensation (or frost) on an unpurged surface."""
    return t_surface_k - room_dew_point_K(t_amb_k, rh)


def feed_frost_point_K(y_w: float, p_line_pa: float) -> float:
    """Temperature at which water in the methane supply would condense/deposit at line pressure."""
    if y_w <= 0:
        raise ValueError("y_w must be > 0")
    pw = y_w * p_line_pa
    return brentq(lambda T: p_sat(T) - pw, 150.0, 400.0)


def saturated_gas_water_fraction(T: float, p_pa: float, enhancement: float = 1.0) -> float:
    """Mole fraction of water in methane saturated over liquid water (ideal, E=1 default => lower bound)."""
    return enhancement * p_sat(T) / p_pa


def water_carried_by_gas_ratio(ch4_mol_s: float, water_mol_s: float, T: float, p_pa: float, enhancement: float = 1.0) -> float:
    """Water leaving as vapour in the gas, as a fraction of the liquid water feed."""
    y = saturated_gas_water_fraction(T, p_pa, enhancement)
    return ch4_mol_s * y / (1.0 - y) / water_mol_s
