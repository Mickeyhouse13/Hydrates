"""Coupled multiphysics solver for the MH-100 capillary microreactor.

Roadmap item 8 — the integration layer that wires submodels 1–7 into
a single sequential computation at a given (P, T, flow) operating point
and time t:

    reactor_hydro  →  T(x)  →  C(x)  →  nucleation λ(x)  →  plugging r_eff(x,t)

**One-way coupling only.**  No feedback from constriction to flow, from
hydrate heat to T(x), or from CH₄ consumption to C(x).  Those require
iterative solvers and are flagged as future work.

Design case
-----------
50 bar abs, 5 °C, 100 µm ID, 50 mm cooled length, 0.1 sccm CH₄, 1 µL/min H₂O.
Chen 2017 Eq.10 growth rate at 49.5 bar: 19.084 µm/s at ΔT_sub = 1.57 K.

Status: MODEL-COMPLETE, VALIDATION-PENDING
    - Every parameter taken from upstream modules inherits that module's status
    - v_r ASSUMED from Chen 2017 at a single pressure
    - Thermal profile depends on a Params object (CAD parameters)
    - No iterative coupling (this is a skeleton, not a converged solver)
"""
from __future__ import annotations

import dataclasses
import math
from typing import NamedTuple

import numpy as np

from . import reactor_hydro
from . import mass_transfer
from . import dynamic_plugging as dp
from .equilibrium import primary_model, subcooling
from .nucleation_hazard import axial_nucleation_hazard, NucleationResult
from .mass_transfer import MassTransferResult, kl_film_theory, specific_area, c_star


# ═══════════════════════════════════════════════════════════════ Constants

# Chen 2017 Table 2 — only available growth rate at ~50 bar
V_R_CHEN_49_5BAR = 19.084e-6   # 19.084 µm/s → m/s
CHEN_PRESSURE_BAR = 49.5
CHEN_SUBCOOLING_K = 1.57

N_AXIAL_DEFAULT = 400  # default axial grid resolution


# ═══════════════════════════════════════════════════════════════ Results


class CoupledState(NamedTuple):
    """Full coupled state at one time snapshot."""
    # --- operating point ---
    P_pa: float
    T_K_inlet: float
    d_m: float
    L_m: float
    t_s: float                    # time since nucleation onset [s]

    # --- axial grid ---
    x_m: np.ndarray               # axial positions [m], shape (n,)

    # --- thermal profile ---
    T_x_K: np.ndarray             # fluid temperature T(x) [K]
    T_eq_K: float                 # equilibrium temperature at P
    subcooling_K: float           # T_eq − T_inlet

    # --- mass transfer ---
    C_x_mol_m3: np.ndarray        # dissolved CH₄ concentration C(x) [mol/m³]
    C_star_x_mol_m3: np.ndarray   # saturation concentration C*(x) [mol/m³]
    kLa_s: float                  # volumetric mass-transfer coefficient [1/s]

    # --- nucleation ---
    J_x_m3s: np.ndarray           # local nucleation rate J(x) [1/(m³·s)]
    cumulative_hazard: np.ndarray  # Λ(x) [-]
    P_nucleation: np.ndarray      # nucleation probability P(x) [-]

    # --- plugging ---
    delta_H_m: np.ndarray         # hydrate deposit thickness δ_H(x) [m]
    r_eff_m: np.ndarray           # effective bore radius [m]
    dp_ratio_x: np.ndarray        # local ΔP/ΔP₀ at each x [-]
    total_dp_ratio: float         # overall ΔP/ΔP₀ [-]
    blocked: bool                 # True if any segment fully blocked

    # --- hydrate accounting ---
    hydrate_volume_m3: float      # total hydrate deposited [m³]
    hydrate_mass_kg: float        # total hydrate mass [kg]
    ch4_consumed_mol: float       # CH₄ locked in hydrate [mol]

    # --- diagnostics ---
    hydro_state: object           # ReactorState from reactor_hydro
    status: dict                  # validation/assumption flags


class CoupledTimeline(NamedTuple):
    """Time-evolution of the coupled state."""
    t_s: np.ndarray               # time array [s]
    snapshots: list                # list of CoupledState at each time
    t_block_s: float              # time to full blockage [s]
    t_dp2x_s: float               # time to ΔP doubling [s]
    status: dict


# ═══════════════════════════════════════════════════════════════ Helpers


def _simple_thermal_profile(
    x_m: np.ndarray,
    T_inlet_K: float,
    T_rail_K: float,
    L_thermal_m: float,
) -> np.ndarray:
    """Exponential cool-down without requiring a Params object.

    T(x) = T_rail + (T_inlet − T_rail) exp(−x / L_th)

    This is a simplified version of axial_thermal.fluid_profile() that
    avoids the Params dependency, using a thermal length scale directly.

    CORRECTED 2026-11-17 (independent review caught this): for the design
    case with the default R_total=1700 K·m/W, L_th = _estimate_thermal_length(...)
    is approximately 0.119 m (~119 mm) — see tests/test_coupled_solver.py::
    TestThermalLength.test_design_case_order_of_magnitude, which already
    asserted this correctly. This docstring previously said "L_th ≈ 0.37 mm,
    so T(x) reaches T_rail within the first 1-2 mm," which was stale/wrong
    and contradicted both the test and the module's own default. At the
    real ~119 mm value, T(x) does NOT settle near T_rail within the 50 mm
    cooled length: exp(-0.05/0.119) ≈ 0.657, i.e. roughly two-thirds of the
    inlet-to-rail temperature difference is still unresolved at the cooled
    section's end. That is a property of this SIMPLIFIED model at
    R_total=1700 (itself an ASSUMED value, see _estimate_thermal_length),
    not a validated statement about the real fluid temperature -- it has
    not been reconciled against the separate capillary-contact/axial
    heat-transfer models (thermal_network.py, axial_thermal.py) or measured.
    Do not use this module to choose TEC capacity, operating temperature,
    or cooled length until that reconciliation happens.

    Status: SIMPLIFIED — does not include external heat loads, non-uniform
    rail temperature, or Params-dependent thermal resistance stack.
    """
    T = T_rail_K + (T_inlet_K - T_rail_K) * np.exp(-x_m / max(L_thermal_m, 1e-12))
    return T


def _estimate_thermal_length(
    Q_l_m3s: float,
    d_m: float,
    R_total: float = 1700.0,
) -> float:
    """Estimate thermal length scale L_th = ρ Cp Q_l R_total.

    Parameters
    ----------
    Q_l_m3s : float
        Liquid volumetric flow rate [m³/s].
    d_m : float
        Capillary internal diameter [m] (unused here, kept for interface).
    R_total : float
        Total wall thermal resistance [K·m/W].  Design-case value from
        axial_thermal: ~1700 K·m/W for flat-groove strategy.
        Status: ASSUMED — depends on groove geometry, adhesive, cover.

    Returns
    -------
    float
        Thermal length [m].
    """
    RHO_W = 999.9   # kg/m³ at 5°C
    CP_W = 4205.0    # J/(kg·K) at 5°C
    return RHO_W * CP_W * Q_l_m3s * R_total


# ═══════════════════════════════════════════════════════════════ Core solver


def solve_snapshot(
    P_pa: float,
    T_inlet_K: float,
    Q_g_std_m3s: float,
    Q_l_m3s: float,
    d_m: float = 100e-6,
    L_m: float = 0.05,
    t_s: float = 0.0,
    v_r_ms: float | np.ndarray = V_R_CHEN_49_5BAR,
    n_axial: int = N_AXIAL_DEFAULT,
    T_rail_K: float | None = None,
    R_total: float = 1700.0,
    r_hyd_mol_m3s: float = 0.0,
) -> CoupledState:
    """Compute the full coupled state at one time instant.

    Sequentially evaluates:
    1. Hydrodynamic state (reactor_hydro.compute)
    2. Axial temperature profile T(x)
    3. Axial concentration profile C(x)
    4. Axial nucleation hazard λ(x), Λ(x), S(x)
    5. Axial plugging profile r_eff(x,t), ΔP(x,t)

    Parameters
    ----------
    P_pa : float
        Absolute pressure [Pa].
    T_inlet_K : float
        Inlet fluid temperature [K].
    Q_g_std_m3s : float
        Gas flow rate at standard conditions [m³/s].
    Q_l_m3s : float
        Liquid volumetric flow rate [m³/s].
    d_m : float
        Capillary internal diameter [m].
    L_m : float
        Cooled length [m].
    t_s : float
        Time since nucleation onset [s].
    v_r_ms : float or ndarray
        Radial hydrate growth rate [m/s].  Scalar for uniform growth,
        or array of length n_axial for position-dependent growth.
        Default: Chen 2017 value at 49.5 bar.
    n_axial : int
        Number of axial grid points.
    T_rail_K : float or None
        Cold-rail temperature [K].  If None, estimated from equilibrium
        temperature minus a small offset (conservative: T_eq − 0.5 K).
    R_total : float
        Wall thermal resistance [K·m/W].  ASSUMED.
    r_hyd_mol_m3s : float
        Hydrate formation consumption rate [mol CH₄/(m³·s)].  Placeholder.

    Returns
    -------
    CoupledState

    Status: MODEL-COMPLETE, VALIDATION-PENDING.
    """
    r0_m = d_m / 2.0
    x_m = np.linspace(0, L_m, n_axial)

    # === Step 1: Hydrodynamic state ===
    hydro = reactor_hydro.compute(P_pa, T_inlet_K, Q_g_std_m3s, Q_l_m3s, d_m, L_m)

    # === Step 2: Thermal profile T(x) ===
    T_eq_K = hydro.T_eq_K
    subcool = hydro.subcooling_K

    if T_rail_K is None:
        # Conservative: rail at T_eq − 0.5 K ensures subcooling
        T_rail_K = T_eq_K - 0.5

    L_th = _estimate_thermal_length(Q_l_m3s, d_m, R_total)
    T_x = _simple_thermal_profile(x_m, T_inlet_K, T_rail_K, L_th)

    # === Step 3: Mass transfer C(x) ===
    # Get kL and a from the hydrodynamic state
    kl_result = kl_film_theory(d_m, hydro.Ca)
    a_1_m = specific_area(d_m, hydro.eps_g)
    u_liq = hydro.j_l_ms

    mt_result = mass_transfer.concentration_profile(
        p_pa=P_pa,
        x_m=x_m,
        T_K=T_x,
        kL_m_s=kl_result.kL_m_s,
        a_1_m=a_1_m,
        r_hyd_mol_m3s=r_hyd_mol_m3s,
        u_liq_ms=u_liq,
        rho_w=hydro.rho_w,
    )

    # === Step 4: Nucleation hazard ===
    # Volume element: one slug length worth of capillary
    # Slug length ~ d for Taylor flow → V_elem ~ π/4 d² × d = π/4 d³
    V_elem = math.pi / 4 * d_m ** 3

    # Get equilibrium concentration for concentration-driven supersaturation
    C_eq = c_star(P_pa, T_eq_K, hydro.rho_w)

    nuc_result = axial_nucleation_hazard(
        x_m=x_m,
        T_K=T_x,
        T_eq_K=T_eq_K,
        V_element_m3=V_elem,
        u_liq_ms=u_liq,
        C_mol_m3=mt_result.C_mol_m3,
        C_eq_mol_m3=C_eq,
    )

    # === Step 5: Plugging at time t ===
    plug_result = dp.axial_plugging_profile(
        x_m=x_m,
        v_r_ms=v_r_ms,
        t_s=t_s,
        r0_m=r0_m,
        mu_Pa_s=hydro.mu_w,
        Q_m3s=Q_l_m3s,
    )

    # Hydrate accounting
    h_vol = dp.hydrate_volume_m3(x_m, plug_result.delta_H_m, r0_m)
    h_mass = dp.hydrate_mass_kg(x_m, plug_result.delta_H_m, r0_m)
    ch4_mol = dp.methane_consumed_mol(x_m, plug_result.delta_H_m, r0_m)

    # === Assemble status ===
    status = {
        "coupling": "ONE-WAY sequential (no feedback)",
        "thermal": ("SIMPLIFIED exponential (no Params, no external heat loads); at this R_total the "
                    f"e-folding length L_th={L_th * 1e3:.1f} mm is NOT short vs the {L_m * 1e3:.0f} mm "
                    "cooled length -- the fluid may not be close to T_rail by the end of the cooled "
                    "section, unlike a short-L_th regime. NOT reconciled against thermal_network.py / "
                    "axial_thermal.py or measured; do not read T_x_K as a validated prediction."),
        "R_total": f"ASSUMED {R_total} K·m/W",
        "v_r": f"ASSUMED {v_r_ms if isinstance(v_r_ms, float) else 'spatially varying'} m/s",
        "mass_transfer": mt_result.status,
        "nucleation": nuc_result.status,
        "plugging": plug_result.status,
        "model": "UNVALIDATED — no MH-100 experimental data compared",
    }

    return CoupledState(
        P_pa=P_pa,
        T_K_inlet=T_inlet_K,
        d_m=d_m,
        L_m=L_m,
        t_s=t_s,
        x_m=x_m,
        T_x_K=T_x,
        T_eq_K=T_eq_K,
        subcooling_K=subcool,
        C_x_mol_m3=mt_result.C_mol_m3,
        C_star_x_mol_m3=mt_result.C_star_mol_m3,
        kLa_s=mt_result.kLa_s,
        J_x_m3s=nuc_result.J_m3s,
        cumulative_hazard=nuc_result.cumulative_hazard,
        P_nucleation=nuc_result.P_nucleation,
        delta_H_m=plug_result.delta_H_m,
        r_eff_m=plug_result.r_eff_m,
        dp_ratio_x=plug_result.dp_ratio,
        total_dp_ratio=plug_result.total_dp_ratio,
        blocked=plug_result.blocked,
        hydrate_volume_m3=h_vol,
        hydrate_mass_kg=h_mass,
        ch4_consumed_mol=ch4_mol,
        hydro_state=hydro,
        status=status,
    )


# ═══════════════════════════════════════════════════════════════ Timeline


def solve_timeline(
    P_pa: float,
    T_inlet_K: float,
    Q_g_std_m3s: float,
    Q_l_m3s: float,
    d_m: float = 100e-6,
    L_m: float = 0.05,
    t_max_s: float | None = None,
    n_time: int = 50,
    v_r_ms: float = V_R_CHEN_49_5BAR,
    **kwargs,
) -> CoupledTimeline:
    """Compute coupled state at multiple time steps.

    Parameters
    ----------
    t_max_s : float or None
        Maximum simulation time [s].  Default: 1.2 × full blockage time.
    n_time : int
        Number of time steps.
    **kwargs :
        Passed to solve_snapshot.

    Returns
    -------
    CoupledTimeline
    """
    r0_m = d_m / 2.0
    t_block = dp.blockage_time_s(r0_m, v_r_ms if isinstance(v_r_ms, (int, float)) else np.max(v_r_ms))
    t_dp2x = dp.dp_doubling_time_s(r0_m, v_r_ms if isinstance(v_r_ms, (int, float)) else np.max(v_r_ms))

    if t_max_s is None:
        t_max_s = 1.2 * t_block if math.isfinite(t_block) else 10.0

    t_arr = np.linspace(0, t_max_s, n_time)
    snapshots = []
    for t in t_arr:
        snap = solve_snapshot(
            P_pa, T_inlet_K, Q_g_std_m3s, Q_l_m3s,
            d_m, L_m, t_s=t, v_r_ms=v_r_ms, **kwargs,
        )
        snapshots.append(snap)

    status = {
        "solver": "sequential one-way coupling at each time step",
        "t_block_s": t_block,
        "t_dp2x_s": t_dp2x,
        "n_snapshots": n_time,
        "model": "UNVALIDATED — no iterative coupling, no experimental comparison",
    }

    return CoupledTimeline(
        t_s=t_arr,
        snapshots=snapshots,
        t_block_s=t_block,
        t_dp2x_s=t_dp2x,
        status=status,
    )


# ═══════════════════════════════════════════════════════════════ Design point


def design_point() -> dict:
    """Run the coupled solver at the MH-100 design operating point.

    Design case: 50 bar abs, 5°C (278.15 K), 100 µm ID, 50 mm cooled,
    0.1 sccm CH₄, 1 µL/min H₂O.  Chen 2017 growth rate at 49.5 bar.

    Returns
    -------
    dict
        Snapshot at t=0 and at t=t_block/2, plus key timescales.
    """
    P_pa = 50e5
    T_K = 278.15
    Q_g_std = 0.1 / 60 * 1e-6    # 0.1 sccm → m³/s
    Q_l = 1.0 / 60 * 1e-9        # 1 µL/min → m³/s
    d_m = 100e-6
    L_m = 0.05
    v_r = V_R_CHEN_49_5BAR

    r0 = d_m / 2.0
    t_block = dp.blockage_time_s(r0, v_r)
    t_dp2x = dp.dp_doubling_time_s(r0, v_r)

    # Snapshots at key times
    snap_t0 = solve_snapshot(P_pa, T_K, Q_g_std, Q_l, d_m, L_m, t_s=0.0, v_r_ms=v_r)
    snap_half = solve_snapshot(P_pa, T_K, Q_g_std, Q_l, d_m, L_m,
                               t_s=t_block / 2, v_r_ms=v_r)
    snap_block = solve_snapshot(P_pa, T_K, Q_g_std, Q_l, d_m, L_m,
                                t_s=t_block, v_r_ms=v_r)

    return {
        "design_case": {
            "P_bar": 50.0,
            "T_C": 5.0,
            "d_um": 100,
            "L_mm": 50,
            "Q_g_sccm": 0.1,
            "Q_l_uL_min": 1.0,
            "v_r_um_s": v_r * 1e6,
        },
        "timescales": {
            "t_block_s": t_block,
            "t_dp2x_s": t_dp2x,
        },
        "snapshots": {
            "t=0": {
                "subcooling_K": snap_t0.subcooling_K,
                "total_dp_ratio": snap_t0.total_dp_ratio,
                "blocked": snap_t0.blocked,
                "kLa_s": snap_t0.kLa_s,
                "hydrate_mass_kg": snap_t0.hydrate_mass_kg,
            },
            "t=t_block/2": {
                "total_dp_ratio": snap_half.total_dp_ratio,
                "blocked": snap_half.blocked,
                "hydrate_mass_kg": snap_half.hydrate_mass_kg,
                "ch4_consumed_mol": snap_half.ch4_consumed_mol,
            },
            "t=t_block": {
                "total_dp_ratio": snap_block.total_dp_ratio,
                "blocked": snap_block.blocked,
                "hydrate_mass_kg": snap_block.hydrate_mass_kg,
                "ch4_consumed_mol": snap_block.ch4_consumed_mol,
            },
        },
        "status": snap_t0.status,
    }
