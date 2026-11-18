"""Physical nucleation-hazard model for methane hydrate formation in the MH-100 capillary.

This module provides the *physical* λ(t) layer that the gap assessment (§4) flagged
as MISSING.  It sits on top of the local subcooling ΔT_sub(x) from the thermal model
and the local dissolved-CH₄ concentration C(x) from the mass-transfer model, and
produces a spatially-resolved nucleation probability along the capillary.

**Relationship to induction_statistics.py** (preserved, unchanged):
    induction_statistics.py is a *statistical* tool — Epstein CIs, Weibull CVs,
    campaign sizing — that tells you how many runs to do.  This module is the
    *physical* model that tells you where and when nucleation is likely, given
    the local thermodynamic driving force.

Models implemented:

1. **Classical Nucleation Theory (CNT) for hydrates** — the standard Kashchiev-
   Firoozabadi (2002) framework adapted for gas hydrates:

       J(x) = J0 · exp(−ΔG*/kBT)      [nuclei / m³·s]

   where the critical free-energy barrier ΔG* depends on the local supersaturation
   σ = ln(C/C_eq) or equivalently on the subcooling ΔT_sub through the Clausius-
   Clapeyron relation.

2. **Survival / hazard model** — the probability that at least one nucleus forms
   in a fluid element as it traverses the capillary:

       P_nuc(L) = 1 − exp(−∫₀ᴸ J(x) · V_elem / u_l  dx)

   where V_elem is the volume of the fluid element exposed to the gas–liquid interface.

Status: **UNVALIDATED** throughout.  CNT parameters (σ_sl, ΔH_hyd, molecular volume)
are from published literature but have never been fitted to MH-100 data.  The module
provides the *structure* for a nucleation model; actual predictive capability requires
fitting to measured induction-time distributions.

References:
    Kashchiev & Firoozabadi, J. Cryst. Growth 243 (2002) 476–489.
    Natarajan et al., Chem. Eng. Sci. 49 (1994) 2075–2087.
    Sloan & Koh, Clathrate Hydrates of Natural Gases, 3rd ed. (2008).
"""
from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

# ──────────────────────────────────────────────────────────────── constants

KB = 1.380649e-23
"""Boltzmann constant [J/K].  SOURCED: CODATA 2018 exact."""

NA = 6.02214076e23
"""Avogadro constant [mol⁻¹].  SOURCED: CODATA 2018 exact."""

R_GAS = KB * NA
"""Universal gas constant [J/(mol·K)]."""

# --- Hydrate properties (sI methane hydrate) ---

SIGMA_SL = 0.020
"""Hydrate–liquid interfacial energy [J/m²].

ASSUMED: literature range 0.010–0.040 J/m² for hydrate–water interface
(Kashchiev & Firoozabadi 2002: 0.020 J/m²; Natarajan et al. 1994: 0.014 J/m²).
This is the most uncertain parameter in the entire CNT framework — a factor-of-2
change shifts the nucleation rate by many orders of magnitude.
"""

DH_HYD = 52.2e3
"""Enthalpy of hydrate formation per mol CH₄ [J/mol].

SOURCED: 436.5 kJ/kg × (16.043 + 5.75 × 18.015) g/mol = 52.2 kJ/mol CH₄.
(Chen et al. ESI; consistent with Sloan & Koh within 5%.)
"""

V_HYD = 2.17e-28
"""Molecular volume of sI hydrate per water molecule [m³].

SOURCED: sI unit cell a = 1.2 nm, 46 H₂O per unit cell →
V_cell = (1.2e-9)³ = 1.728e-27 m³, V_per_H2O = 1.728e-27 / 46 ≈ 3.76e-29 m³.
Per CH₄ (5.75 H₂O): V_per_CH4 = 5.75 × 3.76e-29 ≈ 2.16e-28 m³.
Rounded to 2.17e-28.
"""

N_HYD = 5.75
"""Hydration number for sI methane hydrate.  SOURCED: Sloan & Koh."""


# ──────────────────────────────────────────────────────────────── driving force

def supersaturation_from_subcooling(dT_sub_K: float, T_eq_K: float) -> float:
    """Thermodynamic supersaturation σ from subcooling ΔT_sub.

    Uses the Clausius-Clapeyron approximation for the liquid–hydrate system:

        σ ≈ ΔH_hyd · ΔT_sub / (R T_eq²)

    where ΔH_hyd is per mol CH₄ and T_eq is the equilibrium temperature.

    Parameters
    ----------
    dT_sub_K : float
        Subcooling = T_eq − T_fluid [K].  Must be ≥ 0.
    T_eq_K : float
        Equilibrium temperature at the system pressure [K].

    Returns
    -------
    float
        Dimensionless supersaturation σ (> 0 when subcooled).

    Status: MODELLED (Clausius-Clapeyron linearisation; exact for small ΔT_sub / T_eq).
    """
    if dT_sub_K < 0:
        return 0.0  # above equilibrium → no driving force
    return DH_HYD * dT_sub_K / (R_GAS * T_eq_K ** 2)


def supersaturation_from_concentration(C_mol_m3: float, C_eq_mol_m3: float) -> float:
    """Thermodynamic supersaturation from dissolved-CH₄ concentration ratio.

        σ = ln(C / C_eq)     when C > C_eq  (hydrate-forming conditions)
        σ = 0                 when C ≤ C_eq

    C_eq here is the equilibrium concentration at the hydrate phase boundary (the
    three-phase locus), NOT the gas–liquid saturation C* from solubility.py.
    For a metastable supersaturated liquid (C > C_eq), this gives the correct
    thermodynamic driving force for nucleation.

    Status: MODELLED (ideal-solution approximation).
    """
    if C_mol_m3 <= 0 or C_eq_mol_m3 <= 0:
        return 0.0
    ratio = C_mol_m3 / C_eq_mol_m3
    return math.log(ratio) if ratio > 1.0 else 0.0


# ──────────────────────────────────────────────────────────────── CNT barrier

def critical_barrier_J(sigma: float, T_K: float,
                       sigma_sl: float = SIGMA_SL,
                       v_hyd: float = V_HYD) -> float:
    """Critical Gibbs free energy barrier ΔG* for homogeneous nucleation [J].

    CNT for a spherical nucleus:

        ΔG* = 16π σ_sl³ v_hyd² / (3 (kB T σ)²)

    Parameters
    ----------
    sigma : float
        Dimensionless supersaturation (> 0).
    T_K : float
        Temperature [K].
    sigma_sl : float
        Hydrate–liquid interfacial energy [J/m²].
    v_hyd : float
        Molecular volume of the hydrate phase [m³ per building unit].

    Returns
    -------
    float
        ΔG* [J].  Returns inf when sigma ≤ 0 (no nucleation possible).

    Status: UNVALIDATED — CNT with ASSUMED σ_sl.
    """
    if sigma <= 0:
        return float("inf")
    numerator = 16.0 * math.pi * sigma_sl ** 3 * v_hyd ** 2
    denominator = 3.0 * (KB * T_K * sigma) ** 2
    return numerator / denominator


def critical_radius_m(sigma: float, T_K: float,
                      sigma_sl: float = SIGMA_SL,
                      v_hyd: float = V_HYD) -> float:
    """Critical nucleus radius [m].

        r* = 2 σ_sl v_hyd / (kB T σ)

    Status: UNVALIDATED — CNT with ASSUMED σ_sl.
    """
    if sigma <= 0:
        return float("inf")
    return 2.0 * sigma_sl * v_hyd / (KB * T_K * sigma)


# ──────────────────────────────────────────────────────────────── nucleation rate

J0_DEFAULT = 1e30
"""Pre-exponential factor [nuclei / m³·s].

ASSUMED order of magnitude.  Literature values for hydrate nucleation range
from 10²⁵ to 10³⁵ depending on the system and the assumed mechanism
(homogeneous vs heterogeneous).  This parameter is absorbed into fitting
against measured induction-time data — until then it carries ~5 orders
of magnitude uncertainty.
"""


def nucleation_rate(sigma: float, T_K: float,
                    J0: float = J0_DEFAULT,
                    sigma_sl: float = SIGMA_SL,
                    v_hyd: float = V_HYD) -> float:
    """Homogeneous nucleation rate J [nuclei / m³·s].

        J = J0 · exp(−ΔG* / kB T)

    Parameters
    ----------
    sigma : float
        Dimensionless supersaturation.
    T_K : float
        Temperature [K].
    J0 : float
        Pre-exponential factor [nuclei / m³·s].
    sigma_sl, v_hyd : float
        CNT parameters (see critical_barrier_J).

    Returns
    -------
    float
        Nucleation rate [nuclei / m³·s].  Returns 0.0 when sigma ≤ 0.

    Status: UNVALIDATED — CNT with ASSUMED J0 and σ_sl.
    """
    if sigma <= 0:
        return 0.0
    dG_star = critical_barrier_J(sigma, T_K, sigma_sl, v_hyd)
    exponent = -dG_star / (KB * T_K)
    # Guard against underflow
    if exponent < -700:
        return 0.0
    return J0 * math.exp(exponent)


# ──────────────────────────────────────────────────────────────── axial hazard

class NucleationResult(NamedTuple):
    """Result of the axial nucleation hazard calculation."""
    x_m: np.ndarray               # axial positions [m]
    J_m3s: np.ndarray             # local nucleation rate [nuclei/m³·s]
    sigma_driving: np.ndarray     # local supersaturation [-]
    dG_star_J: np.ndarray         # local critical barrier [J]
    r_star_m: np.ndarray          # local critical radius [m]
    cumulative_hazard: np.ndarray # Λ(x) = ∫₀ˣ J V_elem / u dx  [-]
    P_nucleation: np.ndarray      # P(x) = 1 − exp(−Λ(x))  [-]
    dG_star_over_kT: np.ndarray   # ΔG*/kBT at each point [-]
    status: dict                  # validation status tags


def axial_nucleation_hazard(
    x_m: np.ndarray,
    T_K: np.ndarray,
    T_eq_K: float,
    V_element_m3: float,
    u_liq_ms: float,
    J0: float = J0_DEFAULT,
    sigma_sl: float = SIGMA_SL,
    v_hyd: float = V_HYD,
    C_mol_m3: np.ndarray | None = None,
    C_eq_mol_m3: float | None = None,
) -> NucleationResult:
    """Axial nucleation hazard profile along the cooled capillary.

    At each position x, computes:
    1. Local supersaturation σ(x) — from subcooling by default, or from
       concentration if C(x) and C_eq are provided.
    2. Local nucleation rate J(x) from CNT.
    3. Cumulative hazard Λ(x) = ∫₀ˣ J(x') V_elem / u_l dx'.
    4. Nucleation probability P(x) = 1 − exp(−Λ(x)).

    Parameters
    ----------
    x_m : ndarray
        Axial positions [m], shape (n,).
    T_K : ndarray
        Fluid temperature at each x [K], shape (n,).
    T_eq_K : float
        Hydrate equilibrium temperature [K] at system pressure.
    V_element_m3 : float
        Volume of a representative fluid element exposed to the interface [m³].
        For a slug of length L_slug in a capillary of ID d:
        V_elem ~ π/4 d² L_slug (order 10⁻¹³ m³ for 100 µm × 1 mm).
        Status: ASSUMED — geometric estimate.
    u_liq_ms : float
        Liquid superficial velocity [m/s].
    J0, sigma_sl, v_hyd : float
        CNT parameters.
    C_mol_m3 : ndarray or None
        Dissolved-CH₄ concentration at each x [mol/m³].  If provided along
        with C_eq_mol_m3, supersaturation is computed from concentration;
        otherwise from subcooling.
    C_eq_mol_m3 : float or None
        Equilibrium dissolved-CH₄ at the hydrate phase boundary [mol/m³].
        Required when C_mol_m3 is provided.

    Returns
    -------
    NucleationResult

    Status: UNVALIDATED — CNT framework with ASSUMED σ_sl, J0, V_element.
    """
    if u_liq_ms <= 0:
        raise ValueError(f"u_liq_ms must be positive, got {u_liq_ms}")
    n = len(x_m)
    if len(T_K) != n:
        raise ValueError(f"T_K length ({len(T_K)}) must match x_m length ({n})")

    use_concentration = C_mol_m3 is not None and C_eq_mol_m3 is not None
    if C_mol_m3 is not None and C_eq_mol_m3 is None:
        raise ValueError("C_eq_mol_m3 is required when C_mol_m3 is provided")
    if use_concentration and len(C_mol_m3) != n:
        raise ValueError(f"C_mol_m3 length ({len(C_mol_m3)}) must match x_m length ({n})")

    sigma_arr = np.empty(n)
    J_arr = np.empty(n)
    dG_arr = np.empty(n)
    r_arr = np.empty(n)
    dG_kT = np.empty(n)

    for i in range(n):
        T_i = float(T_K[i])
        if use_concentration:
            sigma_arr[i] = supersaturation_from_concentration(float(C_mol_m3[i]), C_eq_mol_m3)
        else:
            dT_sub = T_eq_K - T_i
            sigma_arr[i] = supersaturation_from_subcooling(max(dT_sub, 0.0), T_eq_K)

        J_arr[i] = nucleation_rate(sigma_arr[i], T_i, J0, sigma_sl, v_hyd)
        dG_arr[i] = critical_barrier_J(sigma_arr[i], T_i, sigma_sl, v_hyd)
        r_arr[i] = critical_radius_m(sigma_arr[i], T_i, sigma_sl, v_hyd)
        dG_kT[i] = dG_arr[i] / (KB * T_i) if math.isfinite(dG_arr[i]) else float("inf")

    # Cumulative hazard: Λ(x) = ∫₀ˣ J V_elem / u dx  (trapezoidal)
    integrand = J_arr * V_element_m3 / u_liq_ms
    cumulative = np.zeros(n)
    for i in range(1, n):
        dx = x_m[i] - x_m[i - 1]
        cumulative[i] = cumulative[i - 1] + 0.5 * (integrand[i - 1] + integrand[i]) * dx

    P_nuc = 1.0 - np.exp(-cumulative)

    driving_source = "concentration" if use_concentration else "subcooling"
    status = {
        "CNT": "UNVALIDATED: Kashchiev-Firoozabadi CNT with spherical-nucleus approximation",
        "sigma_sl": f"ASSUMED: {sigma_sl} J/m² (literature range 0.010–0.040)",
        "J0": f"ASSUMED: {J0:.0e} m⁻³s⁻¹ (literature range 10²⁵–10³⁵)",
        "V_element": f"ASSUMED: {V_element_m3:.2e} m³ (geometric estimate)",
        "driving_force": f"from {driving_source}",
        "mechanism": "homogeneous nucleation only; no heterogeneous or wall-catalysed term",
        "coupling": "one-way: T(x) and optionally C(x) → J(x); no feedback to thermal or mass-transfer models",
    }

    return NucleationResult(
        x_m=x_m,
        J_m3s=J_arr,
        sigma_driving=sigma_arr,
        dG_star_J=dG_arr,
        r_star_m=r_arr,
        cumulative_hazard=cumulative,
        P_nucleation=P_nuc,
        dG_star_over_kT=dG_kT,
        status=status,
    )


# ──────────────────────────────────────────────────────────────── convenience

def induction_time_estimate(dT_sub_K: float, T_eq_K: float,
                            V_m3: float,
                            J0: float = J0_DEFAULT,
                            sigma_sl: float = SIGMA_SL) -> float:
    """Order-of-magnitude induction time t_ind ≈ 1 / (J · V) [s].

    For a stagnant volume V at uniform subcooling ΔT_sub.
    The induction time is the expected waiting time for the first nucleation
    event in V — it is NOT a deterministic onset time.

    Status: UNVALIDATED — depends entirely on J (CNT with ASSUMED parameters).
    """
    sigma = supersaturation_from_subcooling(dT_sub_K, T_eq_K)
    T_K = T_eq_K - dT_sub_K
    J = nucleation_rate(sigma, T_K, J0, sigma_sl)
    if J <= 0:
        return float("inf")
    return 1.0 / (J * V_m3)


def sensitivity_to_sigma_sl(dT_sub_K: float, T_eq_K: float,
                             sigma_sl_range: tuple[float, float] = (0.010, 0.040),
                             n: int = 20,
                             J0: float = J0_DEFAULT) -> dict:
    """Show how nucleation rate varies with σ_sl at fixed subcooling.

    This is the key sensitivity: σ_sl is the most uncertain parameter and
    enters as σ_sl³ in the exponential — a factor-of-2 change in σ_sl shifts
    log₁₀(J) by tens of decades.

    Returns a dict with arrays for plotting.

    Status: DIAGNOSTIC — illustrates the parametric sensitivity, not a prediction.
    """
    T_K = T_eq_K - dT_sub_K
    sigma = supersaturation_from_subcooling(dT_sub_K, T_eq_K)
    sigma_sls = np.linspace(sigma_sl_range[0], sigma_sl_range[1], n)
    J_values = np.array([nucleation_rate(sigma, T_K, J0, s) for s in sigma_sls])
    dG_values = np.array([critical_barrier_J(sigma, T_K, s) for s in sigma_sls])

    return {
        "sigma_sl_Jm2": sigma_sls,
        "J_m3s": J_values,
        "log10_J": np.where(J_values > 0, np.log10(J_values), -np.inf),
        "dG_star_J": dG_values,
        "dG_star_over_kT": dG_values / (KB * T_K),
        "subcooling_K": dT_sub_K,
        "T_eq_K": T_eq_K,
        "sigma": sigma,
        "status": "DIAGNOSTIC: parametric sensitivity of CNT to σ_sl; not a prediction",
    }
