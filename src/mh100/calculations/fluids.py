"""Fluid properties and unit conversions (CoolProp, IAPWS-95 water, Setzmann-Wagner methane).

Pressures are ABSOLUTE Pa. Standard reference: 273.15 K, 101325 Pa (0 degC, 1 atm), the
convention used by the README example; many MFCs use 20 degC or 25 degC -- set explicitly.
CoolProp's pure-methane EOS does NOT predict hydrate equilibrium and neglects water-methane mixing.
"""
from mh100._lazy import lazy

CP = lazy("CoolProp.CoolProp")

T_STD = 273.15
P_STD = 101325.0
BAR = 1e5
SCCM_TO_M3S = 1e-6 / 60.0
ULMIN_TO_M3S = 1e-9 / 60.0


def bar_abs_to_pa(p_bar_abs):
    return p_bar_abs * BAR


def gauge_to_abs(p_gauge_pa, p_atm=P_STD):
    """Explicit gauge->absolute conversion. Never pass gauge pressures to property functions."""
    return p_gauge_pa + p_atm


def _check(P, T):
    if P <= 0 or T <= 0:
        raise ValueError("P (absolute, Pa) and T (K) must be > 0")


def z_factor(P, T, fluid="Methane"):
    _check(P, T)
    return CP.PropsSI("Z", "T", T, "P", P, fluid)


def density(P, T, fluid):
    _check(P, T)
    return CP.PropsSI("D", "T", T, "P", P, fluid)


def viscosity(P, T, fluid):
    _check(P, T)
    return CP.PropsSI("V", "T", T, "P", P, fluid)


def cp_mass(P, T, fluid):
    _check(P, T)
    return CP.PropsSI("C", "T", T, "P", P, fluid)


def gas_flow_actual(q_std, P, T, z_r=None, z_std=None, t_std=T_STD, p_std=P_STD):
    """Q_r = Q_std (P_std/P)(T/T_std)(Z_r/Z_std)   [m^3/s in, m^3/s out]

    z_r / z_std default to CoolProp methane values; pass z_r=0.90 to reproduce the README example.
    """
    zr = z_factor(P, T) if z_r is None else z_r
    zs = z_factor(p_std, t_std) if z_std is None else z_std
    return q_std * (p_std / P) * (T / t_std) * (zr / zs)


def methane_molar_flow(q_std, t_std=T_STD, p_std=P_STD):
    """mol/s from standard volumetric flow, using real-gas Z at standard state."""
    rho = density(p_std, t_std, "Methane")  # kg/m^3
    return q_std * rho / CP.PropsSI("M", "Methane")


WATER_M = 0.01801528  # kg/mol
