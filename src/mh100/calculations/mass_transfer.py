"""Axial dissolved-CH₄ mass balance along the cooled capillary.

Governing equation (steady, plug-flow in the liquid slug):

    dC/dx  =  kL a (C* − C)  −  r_hyd(x)

where
    C(x)    dissolved CH₄ concentration [mol/m³]
    C*(x)   saturation concentration at local T(x), P  (from solubility.py)
    kL      liquid-side mass-transfer coefficient [m/s]  (film theory: D_CH4 / δ)
    a       specific interfacial area [1/m]  (geometric, from slug-flow holdup)
    r_hyd   volumetric hydrate consumption rate [mol/m³·s]  (placeholder; UNVALIDATED)

kL a is UNVALIDATED — film theory with the Bretherton film thickness gives an order-
of-magnitude estimate only; actual values depend on film recirculation, Marangoni
effects, and slug-cap renewal that this model ignores.  The purpose of this module
is to provide the *structure* of the axial mass balance so that sensitivity studies
and future experimental validation have a framework to plug into.

Temperature coupling: T(x) comes from axial_thermal.fluid_profile(); C*(T,P) from
solubility.concentration_mol_m3().  The two profiles are currently ONE-WAY coupled
(T drives C, hydrate heat from C does not yet feed back into T).

Status of every parameter is tagged:  SOURCED / MODELLED / ASSUMED / UNVALIDATED.
"""
from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

from mh100.calculations import hydrodynamics as hd, solubility as sol

# ──────────────────────────────────────────────────────────────── constants

D_CH4_WATER = 1.0e-9
"""Diffusivity of CH₄ in water [m²/s].

ASSUMED order of magnitude.  Literature values at 25 °C range 1.49–1.88 × 10⁻⁹ m²/s
(Witherspoon & Saraf 1965; Jähne et al. 1987).  At 5 °C the value is lower — Stokes-
Einstein scaling suggests ~0.6–0.8 × 10⁻⁹ — but we keep 1.0 × 10⁻⁹ as a round ASSUMED
upper bound until measured.
"""

HYDRATION_NUMBER = 5.75
"""Moles H₂O per mole CH₄ in sI hydrate (ideal cage occupancy).  SOURCED: Sloan & Koh."""


# ──────────────────────────────────────────────────────────────── kL (film theory)

class FilmTheoryKL(NamedTuple):
    """Film-theory mass-transfer coefficient and its inputs."""
    kL_m_s: float       # D / δ  [m/s]
    delta_m: float      # Bretherton film thickness  [m]
    D_m2s: float        # diffusivity used  [m²/s]
    Ca: float           # capillary number used
    status: str         # validation tag


def kl_film_theory(d_m: float, Ca: float, D: float = D_CH4_WATER) -> FilmTheoryKL:
    """Liquid-side mass-transfer coefficient from film theory: kL = D / δ.

    δ is the Bretherton (Aussilous-Quéré) film thickness for a slug-flow bubble
    in a round capillary.  The model assumes the liquid film is stagnant and the
    only transport mechanism is molecular diffusion across it.

    Parameters
    ----------
    d_m : float
        Capillary inner diameter [m].
    Ca : float
        Capillary number µ·U/σ (dimensionless).
    D : float
        Diffusivity of dissolved CH₄ in water [m²/s].  Default: D_CH4_WATER (ASSUMED).

    Returns
    -------
    FilmTheoryKL
        Named tuple with kL, δ, D, Ca and a validation-status string.

    Status: UNVALIDATED
        The film-theory estimate kL = D/δ is a textbook starting point.  In slug flow
        the recirculating caps, Marangoni stresses, and bubble-nose renewal all enhance
        transfer well beyond the stagnant-film prediction.  Published kLa values in
        similar microchannels are typically 0.1–10 s⁻¹ (Yue et al. 2007, Shao et al.
        2010), while the film-theory estimate at MH-100 conditions gives kLa ~ 100–500
        s⁻¹ — suggesting the geometric `a` is overestimated or that the film model is
        too optimistic for the slug-cap region and too pessimistic for the film region.
        **Use only for order-of-magnitude screening.**
    """
    delta = hd.bretherton_film(d_m, Ca)
    if delta <= 0:
        raise ValueError(f"Bretherton film thickness non-positive ({delta:.3e} m) at Ca={Ca:.3e}")
    kL = D / delta
    return FilmTheoryKL(
        kL_m_s=kL,
        delta_m=delta,
        D_m2s=D,
        Ca=Ca,
        status="UNVALIDATED: film-theory kL = D/δ; no recirculation, no Marangoni, no cap renewal",
    )


# ──────────────────────────────────────────────────────────────── interfacial area

def specific_area(d_m: float, gas_holdup: float) -> float:
    """Gas–liquid specific interfacial area for idealised cylindrical bubbles [1/m].

    a = 4 ε_g / d       (cylinder of diameter d, fraction ε_g of the channel length)

    This is a first-order geometric estimate.  Actual area depends on cap shape, film
    corrugation, and coalescence behaviour — none of which are modelled here.

    Status: ASSUMED — geometric idealisation only.
    """
    if not 0.0 < gas_holdup < 1.0:
        raise ValueError(f"gas_holdup must be in (0, 1), got {gas_holdup}")
    return 4.0 * gas_holdup / d_m


# ──────────────────────────────────────────────────────────────── C*(x) helper

def c_star(p_pa: float, t_k: float, rho_w: float = 1000.0) -> float:
    """Equilibrium dissolved-CH₄ concentration at (P, T).

    Wraps solubility.concentration_mol_m3 and flags extrapolation.

    Status: MODELLED (Krichevsky-Kasarnovsky fit to Böttger 2016 data).
            At 278 K the operating point is EXTRAPOLATED 5 K below the data range.
    """
    return sol.concentration_mol_m3(p_pa, t_k, rho_w)


def c_star_extrapolated(t_k: float) -> bool:
    """True if the solubility model is extrapolated at this temperature."""
    return sol.is_extrapolated(t_k)


# ──────────────────────────────────────────────────────────────── axial profile

class MassTransferResult(NamedTuple):
    """Result of the axial dissolved-CH₄ balance."""
    x_m: np.ndarray            # axial positions [m], length n
    C_mol_m3: np.ndarray       # dissolved-CH₄ concentration profile [mol/m³]
    C_star_mol_m3: np.ndarray  # saturation profile [mol/m³]
    T_K: np.ndarray            # temperature profile used [K]
    kLa_s: float               # kL·a used [1/s]
    kL_m_s: float              # kL used [m/s]
    a_m: float                 # specific area used [1/m]
    supersaturation: np.ndarray  # (C − C*) / C*  (negative = undersaturated)
    status: dict               # validation status of every input


def concentration_profile(
    p_pa: float,
    x_m: np.ndarray,
    T_K: np.ndarray,
    kL_m_s: float,
    a_1_m: float,
    C_in_mol_m3: float | None = None,
    r_hyd_mol_m3s: float = 0.0,
    u_liq_ms: float | None = None,
    rho_w: float = 1000.0,
) -> MassTransferResult:
    """Steady axial dissolved-CH₄ profile C(x) by exponential integration.

    Solves  dC/dx = kLa (C* − C) − r_hyd  /  u_l   in the liquid frame.

    The integration is piece-wise exponential on each [x_i, x_{i+1}] segment,
    analogous to axial_thermal.fluid_profile() for temperature:

        C_{i+1} = C*_i − (r_hyd / kLa) + [C_i − C*_i + r_hyd / kLa] exp(−kLa Δx / u_l)

    where C*_i = C*(P, T_i) varies along x through T(x).

    Parameters
    ----------
    p_pa : float
        Absolute pressure [Pa] (constant along x — ΔP ≪ P_abs).
    x_m : ndarray
        Axial positions [m], monotonically increasing, shape (n,).
    T_K : ndarray
        Fluid temperature at each x [K], shape (n,).  Typically from
        axial_thermal.fluid_profile().
    kL_m_s : float
        Liquid-side mass-transfer coefficient [m/s].
    a_1_m : float
        Specific interfacial area [1/m].
    C_in_mol_m3 : float or None
        Inlet dissolved-CH₄ concentration [mol/m³].  Default: saturated at inlet T.
    r_hyd_mol_m3s : float
        Volumetric hydrate-formation consumption rate [mol CH₄ / (m³·s)].
        PLACEHOLDER — constant along x.  Set to 0 to see dissolution-only behaviour.
        Status: UNVALIDATED (not coupled to kinetics; use for sensitivity only).
    u_liq_ms : float or None
        Liquid superficial velocity [m/s].  If None, must be supplied.
    rho_w : float
        Water density [kg/m³] (for C* calculation).

    Returns
    -------
    MassTransferResult
        Concentration profile and diagnostics.

    Notes
    -----
    One-way coupling only: T(x) → C*(x) → C(x).  Hydrate heat from C does not
    feed back into T.  A fully coupled solver is gap-assessment item §4.7.
    """
    if u_liq_ms is None or u_liq_ms <= 0:
        raise ValueError(f"u_liq_ms must be a positive float, got {u_liq_ms}")

    n = len(x_m)
    if len(T_K) != n:
        raise ValueError(f"T_K length ({len(T_K)}) must match x_m length ({n})")

    kLa = kL_m_s * a_1_m

    # Saturation profile
    C_star = np.array([c_star(p_pa, float(T_K[i]), rho_w) for i in range(n)])

    # Inlet condition
    if C_in_mol_m3 is None:
        C_in_mol_m3 = C_star[0]  # saturated at inlet T

    # Integrate: exponential integrator on each segment
    C = np.empty(n)
    C[0] = C_in_mol_m3

    # r_hyd is consumed from the liquid, so the balance is:
    #   u dC/dx = kLa (C* − C) − r_hyd
    # Steady-state for a constant-C* segment:
    #   C_ss = C* − r_hyd / kLa
    # Exponential approach:
    #   C(x+dx) = C_ss + (C(x) − C_ss) exp(−kLa dx / u)
    for i in range(n - 1):
        dx = x_m[i + 1] - x_m[i]
        # Use midpoint C* (average of endpoints) for better accuracy
        C_star_mid = 0.5 * (C_star[i] + C_star[i + 1])
        if kLa > 0:
            C_ss = C_star_mid - r_hyd_mol_m3s / kLa
            decay = math.exp(-kLa * dx / u_liq_ms) if kLa * dx / u_liq_ms < 500 else 0.0
            C[i + 1] = C_ss + (C[i] - C_ss) * decay
        else:
            # kLa == 0: no gas-to-liquid transfer at all, so there is no restoring term
            # toward C* -- "C_ss = C*" was WRONG here (audit fix, 2026-11-17): with r_hyd > 0
            # and no replenishment, dissolved CH4 is consumed and MUST decrease, not freeze at
            # C[i]. The governing balance collapses to u dC/dx = -r_hyd (a pure linear drift,
            # never clamped to C_star_mid), which integrates exactly over a constant-r_hyd
            # segment to the line below. When r_hyd_mol_m3s is also 0 this reduces to
            # C[i+1] = C[i] (no source or sink => genuinely unchanged), which is correct.
            C[i + 1] = C[i] - r_hyd_mol_m3s * dx / u_liq_ms

    supersaturation = (C - C_star) / np.where(C_star > 0, C_star, 1.0)

    status = {
        "kL": "UNVALIDATED: film-theory kL = D/δ (stagnant Bretherton film)",
        "a": "ASSUMED: geometric a = 4 ε_g / d (cylindrical bubble idealisation)",
        "C_star": ("MODELLED: Krichevsky-Kasarnovsky fit (Böttger 2016); "
                   f"extrapolated={c_star_extrapolated(float(T_K[0]))}"),
        "r_hyd": ("PLACEHOLDER: constant r_hyd along x; not coupled to kinetics"
                  if r_hyd_mol_m3s > 0 else "r_hyd = 0 (dissolution-only)"),
        "coupling": "ONE-WAY: T(x) → C*(x) → C(x); no heat feedback from hydrate formation",
        "pressure_drop": "NEGLECTED: ΔP ≪ P_abs (order 500 Pa vs 5 MPa)",
    }

    return MassTransferResult(
        x_m=x_m,
        C_mol_m3=C,
        C_star_mol_m3=C_star,
        T_K=T_K,
        kLa_s=kLa,
        kL_m_s=kL_m_s,
        a_m=a_1_m,
        supersaturation=supersaturation,
        status=status,
    )


# ──────────────────────────────────────────────────────────────── convenience

def design_point_kla(d_m: float = 100e-6, Ca: float = 5.7e-5,
                     gas_holdup: float = 0.155,
                     D: float = D_CH4_WATER) -> dict:
    """Order-of-magnitude kLa at the MH-100 design point.

    Uses the UNVALIDATED film-theory estimate.  Returns a dict with kL, a, kLa
    and all intermediate values for transparency.

    Default Ca and gas_holdup are from reactor_hydro.compute() at the design case
    (50 bar, 278.15 K, 0.1 sccm CH₄, 1 µL/min H₂O, 100 µm ID).
    """
    ft = kl_film_theory(d_m, Ca, D)
    a = specific_area(d_m, gas_holdup)
    return {
        "kL_m_s": ft.kL_m_s,
        "delta_m": ft.delta_m,
        "a_1_m": a,
        "kLa_1_s": ft.kL_m_s * a,
        "D_m2s": D,
        "Ca": Ca,
        "gas_holdup": gas_holdup,
        "d_m": d_m,
        "status_kL": ft.status,
        "status_a": "ASSUMED: geometric a = 4 ε_g / d",
    }


def dissolution_length_m(kLa: float, u_liq_ms: float, fraction: float = 0.95) -> float:
    """Axial length for C to reach `fraction` of C* from C=0 (no consumption).

    L = −u / kLa · ln(1 − fraction)

    Status: UNVALIDATED (depends entirely on the kLa estimate).
    """
    if not 0.0 < fraction < 1.0:
        raise ValueError(f"fraction must be in (0, 1), got {fraction}")
    return -u_liq_ms / kLa * math.log(1.0 - fraction)
