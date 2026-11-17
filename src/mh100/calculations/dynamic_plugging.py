"""Dynamic hydrate-plugging model for the MH-100 capillary.

This module tracks how hydrate growth on the capillary wall narrows the
effective bore over time and position, increasing the pressure drop until
blockage.

**Physical picture** (single-bore annular growth, most conservative):
    At each axial position z, hydrate deposits as an annular film on the
    capillary wall, reducing the effective radius from r₀ to:

        r_eff(z, t) = r₀ − δ_H(z, t)

    where δ_H is the radial hydrate thickness growing at the local radial
    growth rate v_r(z).  The pressure drop scales as r_eff⁻⁴ (Hagen-Poiseuille),
    so even modest wall coverage causes dramatic ΔP rise.

**Growth-rate coupling:**
    The radial growth rate v_r(z) at each position depends on the local
    subcooling ΔT_sub(z) = T_eq − T(z).  This module accepts v_r(z) as
    an input (computed from the kinetics model or supplied directly) rather
    than re-implementing Chen's Eq. 10, keeping the coupling one-way and
    explicit.

**What this module does NOT model:**
    - Slug capture, agglomeration, or deposition from bulk suspension
    - Partial annular growth (wedge, eccentric, porous deposit)
    - Deposit permeability (Darcy flow through a porous plug)
    - Mechanical detachment or sloughing
    - Feedback of constriction on local flow, temperature, or concentration

Status: **UNVALIDATED** throughout.  The annular-growth geometry is the
simplest possible model; real plugging is more complex (porous, eccentric,
intermittent).  Every assumption is flagged.

**The single most load-bearing assumption, called out explicitly (independent review, 2026-11-17):**
v_r(z), the RADIAL rate at which hydrate narrows the bore, is set equal to Chen et al. 2017's measured
AXIAL hydrate-front propagation rate (how fast the hydrate plug's leading edge advances along the
capillary's length in their apparatus) — a different physical process, not just the same process at a
different pressure. Nothing in Chen 2017 measures radial wall-growth in a flowing capillary, so this is a
substitution between two different growth modes, not a sourced radial rate with extra uncertainty. Any
t_block / t_dp2x number this module produces (e.g. design_point_plugging()'s ~2.6 s at the default 19
µm/s) is therefore a mathematical consequence of that substitution, not a validated plugging-time
prediction, and must never be presented as a predicted operating limit or design constraint on its own —
real hydrate film-growth rate, morphology, and deposition behaviour in this geometry may differ from the
axial crystal-front velocity by an unknown factor in either direction.

References:
    Sloan & Koh, Clathrate Hydrates of Natural Gases, 3rd ed. (2008), Ch. 11.
    Jassim et al., Chem. Eng. Sci. 65 (2010) 5862–5869.
"""
from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np


# ──────────────────────────────────────────────────────────────── constants

RHO_HYDRATE = 913.0
"""Density of sI methane hydrate [kg/m³].  SOURCED: Sloan & Koh."""

M_HYDRATE = 16.043e-3 + 5.75 * 18.015e-3
"""Molar mass of sI CH₄ hydrate (CH₄·5.75 H₂O) [kg/mol].  SOURCED."""


# ──────────────────────────────────────────────────────────────── geometry

def effective_radius(r0_m: float, delta_H_m: float) -> float:
    """Effective bore radius r_eff = r₀ − δ_H [m].

    Parameters
    ----------
    r0_m : float
        Initial capillary bore radius [m].
    delta_H_m : float
        Radial hydrate deposit thickness [m].

    Returns
    -------
    float
        Effective radius [m], clamped to ≥ 0.

    Status: MODELLED (annular geometry assumption).
    """
    return max(r0_m - delta_H_m, 0.0)


def constriction_ratio(r0_m: float, delta_H_m: float) -> float:
    """Fractional constriction = δ_H / r₀ (0 = clean, 1 = fully blocked).

    Status: MODELLED.
    """
    if r0_m <= 0:
        return 1.0
    return min(delta_H_m / r0_m, 1.0)


def area_ratio(r0_m: float, delta_H_m: float) -> float:
    """Flow area ratio A_eff / A₀ = (r_eff / r₀)².

    Status: MODELLED.
    """
    r_eff = effective_radius(r0_m, delta_H_m)
    if r0_m <= 0:
        return 0.0
    return (r_eff / r0_m) ** 2


# ──────────────────────────────────────────────────────────────── deposit growth

def deposit_thickness_m(v_r_ms: float, t_s: float) -> float:
    """Radial hydrate deposit thickness δ_H = v_r · t [m].

    Parameters
    ----------
    v_r_ms : float
        Radial growth rate [m/s].  ASSUMED equal to the axial propagation
        rate from Chen Eq. 10 — the actual radial rate in a capillary may
        differ due to curvature, confinement, and flow shear.
    t_s : float
        Elapsed time since nucleation [s].

    Returns
    -------
    float
        Deposit thickness [m].

    Status: ASSUMED — linear growth, no induction lag, no acceleration/deceleration.
    """
    if v_r_ms < 0 or t_s < 0:
        return 0.0
    return v_r_ms * t_s


# ──────────────────────────────────────────────────────────────── pressure drop

def dp_hagen_poiseuille(mu_Pa_s: float, L_m: float, Q_m3s: float, r_m: float) -> float:
    """Hagen-Poiseuille pressure drop for laminar flow in a circular tube.

        ΔP = 8 μ L Q / (π r⁴)

    Parameters
    ----------
    mu_Pa_s : float
        Dynamic viscosity [Pa·s].
    L_m : float
        Tube length [m].
    Q_m3s : float
        Volumetric flow rate [m³/s].
    r_m : float
        Tube radius [m].

    Returns
    -------
    float
        Pressure drop [Pa].  Returns inf when r_m ≤ 0 (fully blocked).
    """
    if r_m <= 0:
        return float("inf")
    return 8.0 * mu_Pa_s * L_m * Q_m3s / (math.pi * r_m ** 4)


def dp_ratio(r0_m: float, delta_H_m: float) -> float:
    """Pressure-drop ratio ΔP(t) / ΔP(t=0) = (r₀ / r_eff)⁴.

    At fixed flow rate and viscosity, ΔP ∝ r⁻⁴.

    Status: MODELLED (Hagen-Poiseuille, laminar, incompressible, Newtonian).
    """
    r_eff = effective_radius(r0_m, delta_H_m)
    if r_eff <= 0:
        return float("inf")
    return (r0_m / r_eff) ** 4


# ──────────────────────────────────────────────────────────────── blockage time

def blockage_time_s(r0_m: float, v_r_ms: float, fraction: float = 1.0) -> float:
    """Time for the deposit to block a given fraction of the bore.

        t_block = fraction · r₀ / v_r

    Parameters
    ----------
    r0_m : float
        Initial bore radius [m].
    v_r_ms : float
        Radial growth rate [m/s].
    fraction : float
        Fraction of radius to block (default 1.0 = full blockage).
        0.5 means 50% radius reduction (which gives 16× ΔP increase).

    Returns
    -------
    float
        Blockage time [s].  Returns inf when v_r ≤ 0.

    Status: ASSUMED — linear growth, uniform deposit.
    """
    if v_r_ms <= 0 or r0_m <= 0:
        return float("inf")
    return fraction * r0_m / v_r_ms


def dp_doubling_time_s(r0_m: float, v_r_ms: float) -> float:
    """Time for ΔP to double (ΔP/ΔP₀ = 2 → r_eff/r₀ = 2^{-1/4}).

        δ_H = r₀ (1 − 2^{-1/4})
        t = r₀ (1 − 2^{-1/4}) / v_r

    Status: MODELLED (Hagen-Poiseuille + linear growth).
    """
    if v_r_ms <= 0 or r0_m <= 0:
        return float("inf")
    # 1 - 2^(-1/4) ≈ 0.1591
    delta_for_2x = r0_m * (1.0 - 2.0 ** (-0.25))
    return delta_for_2x / v_r_ms


# ──────────────────────────────────────────────────────────────── axial profile

class PluggingResult(NamedTuple):
    """Result of the axial plugging calculation at a given time snapshot."""
    x_m: np.ndarray            # axial positions [m]
    delta_H_m: np.ndarray      # deposit thickness at each x [m]
    r_eff_m: np.ndarray        # effective radius at each x [m]
    dp_ratio: np.ndarray       # ΔP(x)/ΔP₀(x) at each x [-]
    total_dp_Pa: float         # total ΔP across the capillary [Pa]
    total_dp_ratio: float      # total ΔP / clean-channel ΔP [-]
    max_constriction: float    # max δ_H / r₀ along the capillary [-]
    blocked: bool              # True if any position is fully blocked
    t_s: float                 # time snapshot [s]
    status: dict               # validation flags


def axial_plugging_profile(
    x_m: np.ndarray,
    v_r_ms: np.ndarray | float,
    t_s: float,
    r0_m: float,
    mu_Pa_s: float = 1.52e-3,
    Q_m3s: float = 1.667e-11,
) -> PluggingResult:
    """Axial plugging profile at a given time snapshot.

    Computes the deposit thickness, effective radius, and segmental
    pressure drop at each axial position x for a uniform annular-growth
    model.

    Parameters
    ----------
    x_m : ndarray, shape (n,)
        Axial positions [m].
    v_r_ms : ndarray shape (n,) or float
        Radial growth rate at each position [m/s].  Can be spatially
        varying (coupled to local subcooling) or uniform (single float).
        ASSUMED equal to axial propagation rate from Chen Eq. 10.
    t_s : float
        Time since onset of growth [s].
    r0_m : float
        Initial bore radius [m].
    mu_Pa_s : float
        Dynamic viscosity [Pa·s].  Default 1.52e-3 (water at 5°C, 50 bar).
        SOURCED: NIST WebBook.
    Q_m3s : float
        Volumetric flow rate [m³/s].  Default 1.667e-11 (1 µL/min).

    Returns
    -------
    PluggingResult

    Status: UNVALIDATED — annular geometry, linear growth, no deposit
    porosity, no flow feedback.
    """
    n = len(x_m)
    if isinstance(v_r_ms, (int, float)):
        v_r_arr = np.full(n, float(v_r_ms))
    else:
        v_r_arr = np.asarray(v_r_ms, dtype=float)
        if len(v_r_arr) != n:
            raise ValueError(f"v_r_ms length ({len(v_r_arr)}) must match x_m length ({n})")

    # Deposit thickness at each position: δ_H(z) = v_r(z) · t
    delta_H = np.clip(v_r_arr * t_s, 0.0, r0_m)
    r_eff = np.maximum(r0_m - delta_H, 0.0)

    # Local ΔP ratio
    with np.errstate(divide="ignore"):
        dp_rat = np.where(r_eff > 0, (r0_m / r_eff) ** 4, np.inf)

    # Total ΔP: integrate segmentally
    # Each segment has its own r_eff → different ΔP contribution
    total_dp = 0.0
    total_dp_clean = 0.0
    for i in range(1, n):
        dx = x_m[i] - x_m[i - 1]
        r_seg = 0.5 * (r_eff[i - 1] + r_eff[i])  # midpoint radius
        dp_seg = dp_hagen_poiseuille(mu_Pa_s, dx, Q_m3s, r_seg)
        dp_seg_clean = dp_hagen_poiseuille(mu_Pa_s, dx, Q_m3s, r0_m)
        total_dp += dp_seg
        total_dp_clean += dp_seg_clean

    if total_dp_clean > 0:
        total_dp_rat = total_dp / total_dp_clean
    else:
        total_dp_rat = 1.0

    max_constr = float(np.max(delta_H / r0_m)) if r0_m > 0 else 1.0
    is_blocked = bool(np.any(r_eff <= 0))

    status = {
        "geometry": "ASSUMED: annular uniform deposit (simplest possible model)",
        "growth": "ASSUMED: linear, v_r = v_axial from Chen Eq. 10 or user-supplied",
        "feedback": "NONE: constriction does not affect local T, C, or flow redistribution",
        "viscosity": f"mu = {mu_Pa_s:.4e} Pa·s (water at ~5°C)",
        "flow_model": "Hagen-Poiseuille (laminar, incompressible, Newtonian)",
    }

    return PluggingResult(
        x_m=x_m,
        delta_H_m=delta_H,
        r_eff_m=r_eff,
        dp_ratio=dp_rat,
        total_dp_Pa=total_dp,
        total_dp_ratio=total_dp_rat,
        max_constriction=max_constr,
        blocked=is_blocked,
        t_s=t_s,
        status=status,
    )


# ──────────────────────────────────────────────────────────────── time evolution

class PluggingTimeline(NamedTuple):
    """Time evolution of plugging at a fixed axial position or capillary-averaged."""
    t_s: np.ndarray           # time points [s]
    delta_H_m: np.ndarray     # deposit thickness vs time [m]
    r_eff_m: np.ndarray       # effective radius vs time [m]
    dp_ratio: np.ndarray      # ΔP ratio vs time [-]
    constriction: np.ndarray  # δ_H / r₀ vs time [-]
    t_block_s: float          # time to full blockage [s]
    t_dp2x_s: float           # time for ΔP doubling [s]
    status: dict


def plugging_timeline(
    r0_m: float,
    v_r_ms: float,
    t_max_s: float | None = None,
    n_points: int = 200,
) -> PluggingTimeline:
    """Time evolution of plugging at a single point (fixed growth rate).

    Parameters
    ----------
    r0_m : float
        Initial bore radius [m].
    v_r_ms : float
        Radial growth rate [m/s].
    t_max_s : float or None
        End time [s].  Defaults to 1.5× full-blockage time.
    n_points : int
        Number of time points.

    Returns
    -------
    PluggingTimeline

    Status: MODELLED — linear growth, Hagen-Poiseuille.
    """
    t_block = blockage_time_s(r0_m, v_r_ms)
    t_dp2x = dp_doubling_time_s(r0_m, v_r_ms)

    if t_max_s is None:
        if math.isfinite(t_block):
            t_max_s = 1.5 * t_block
        else:
            t_max_s = 3600.0  # 1 hour default

    t = np.linspace(0, t_max_s, n_points)
    delta = np.clip(v_r_ms * t, 0.0, r0_m)
    r_eff = np.maximum(r0_m - delta, 0.0)
    constr = delta / r0_m if r0_m > 0 else np.ones_like(delta)

    with np.errstate(divide="ignore"):
        dp_rat = np.where(r_eff > 0, (r0_m / r_eff) ** 4, np.inf)

    status = {
        "growth": f"ASSUMED: linear at v_r = {v_r_ms:.3e} m/s",
        "t_block_s": t_block,
        "t_dp2x_s": t_dp2x,
        "model": "single-point, Hagen-Poiseuille r⁻⁴ scaling",
    }

    return PluggingTimeline(
        t_s=t,
        delta_H_m=delta,
        r_eff_m=r_eff,
        dp_ratio=dp_rat,
        constriction=constr,
        t_block_s=t_block,
        t_dp2x_s=t_dp2x,
        status=status,
    )


# ──────────────────────────────────────────────────────────────── hydrate volume

def hydrate_volume_m3(x_m: np.ndarray, delta_H_m: np.ndarray, r0_m: float) -> float:
    """Total hydrate volume in the capillary [m³].

    Integrates the annular deposit volume:
        dV = π [r₀² − (r₀ − δ_H)²] dx = π [2 r₀ δ_H − δ_H²] dx

    Status: MODELLED (annular geometry).
    """
    integrand = math.pi * (2.0 * r0_m * delta_H_m - delta_H_m ** 2)
    integrand = np.maximum(integrand, 0.0)
    return float(np.trapezoid(integrand, x_m))


def hydrate_mass_kg(x_m: np.ndarray, delta_H_m: np.ndarray, r0_m: float,
                    rho: float = RHO_HYDRATE) -> float:
    """Total hydrate mass in the capillary [kg].

    Status: MODELLED.
    """
    return hydrate_volume_m3(x_m, delta_H_m, r0_m) * rho


def methane_consumed_mol(x_m: np.ndarray, delta_H_m: np.ndarray, r0_m: float,
                         rho: float = RHO_HYDRATE,
                         M_hyd: float = M_HYDRATE) -> float:
    """Moles of CH₄ consumed by hydrate formation [mol].

    One mole of hydrate contains one mole of CH₄ (sI, single occupancy assumed).

    Status: MODELLED (single occupancy; real occupancy is ~95-97%).
    """
    mass = hydrate_mass_kg(x_m, delta_H_m, r0_m, rho)
    return mass / M_hyd


# ──────────────────────────────────────────────────────────────── design helpers

def design_point_plugging(
    r0_m: float = 50e-6,
    L_m: float = 0.05,
    v_r_ms: float = 1.9e-5,
    mu_Pa_s: float = 1.52e-3,
    Q_m3s: float = 1.667e-11,
    n_x: int = 200,
) -> dict:
    """Plugging characteristics at the MH-100 design point.

    Default growth rate 19 µm/s from Chen 2017 at 49.5 bar, 1.57 K subcooling.
    ASSUMED: radial rate = axial rate.

    Returns a dict with key timescales and a few time snapshots.

    Status: UNVALIDATED — illustrative only.
    """
    t_block = blockage_time_s(r0_m, v_r_ms)
    t_dp2x = dp_doubling_time_s(r0_m, v_r_ms)

    x = np.linspace(0, L_m, n_x)

    # Snapshots at 0%, 25%, 50%, 75%, 100% of blockage time
    snapshots = {}
    for frac in [0.0, 0.25, 0.50, 0.75, 1.0]:
        t = frac * t_block if math.isfinite(t_block) else 0.0
        label = f"{frac*100:.0f}%"
        res = axial_plugging_profile(x, v_r_ms, t, r0_m, mu_Pa_s, Q_m3s)
        snapshots[label] = {
            "t_s": t,
            "total_dp_ratio": res.total_dp_ratio,
            "max_constriction": res.max_constriction,
            "hydrate_mass_kg": hydrate_mass_kg(x, res.delta_H_m, r0_m),
            "blocked": res.blocked,
        }

    return {
        "r0_m": r0_m,
        "L_m": L_m,
        "v_r_ms": v_r_ms,
        "t_block_s": t_block,
        "t_dp2x_s": t_dp2x,
        "snapshots": snapshots,
        "status": {
            "v_r": (f"ASSUMED: {v_r_ms*1e6:.1f} µm/s from Chen 2017 at ~50 bar, ~1.6 K subcooling, "
                    "SUBSTITUTED for the radial wall-growth rate (Chen measured AXIAL plug-front "
                    "propagation, a different process -- see module docstring). t_block/t_dp2x below "
                    "are a mathematical consequence of this substitution, NOT a validated prediction "
                    "of when the real capillary plugs -- do not present as an operating limit."),
            "geometry": "ASSUMED: annular uniform deposit in 100 µm bore",
            "model": "UNVALIDATED: linear growth, Hagen-Poiseuille, no feedback",
        },
    }
