"""MH-100 Rev B fluidic recalculation (ECR §7) for both KIMBLE dimensional scenarios.

For a selected capillary platform (``cad.revb_capillary.CapillaryPlatform``) this computes the §7
quantities at EACH END of the capillary ID range, so the K1/K2 dimensional ambiguity is carried
through as a span and never collapsed to a single fabricated value:

  A. internal volume            V = π D_i² L / 4
  B. liquid-only residence time τ = V / Q_l          (gas-liquid behaviour is evaluated separately)
  C. flow velocity              u = 4 Q_l / (π D_i²)
  D. Reynolds number            Re = ρ u D_i / μ
  E. laminar single-phase ΔP    = 128 μ L Q_l / (π D_i⁴)   REFERENCE ONLY (ECR §7E): this must NOT be
                                   applied to slug-flow methane–water experiments.
  F. Tee-to-capillary expansion from the 0.50 mm P-712 through-hole into the larger capillary bore.
  H. dead volume                = P-712 swept 2.9 µL + any CONFIRMED adapter volume.

Explicitly NOT done here, to avoid inventing correlations or validated limits (ECR §7 G/I/J, §13):
  * Gas-liquid flow-regime prediction → use ``calculations.flow_regime`` (literature map, imaging-
    validation pending). A bigger bore pushes toward bubbly/churn rather than the sub-mm Taylor-flow
    regime, but that is a flagged screening result, not a recomputation here.
  * Glass-wall heat transfer / axial T profile → the thermal modules; the glass wall is ~0.20 mm of
    borosilicate (k ≈ 1.1 W/m·K) vs. the thin coated silica, a real change left to those modules.
  * Hydrate nucleation / plugging effects of the larger bore → the nucleation/plugging modules.

Every number here is a MODEL reference computed from PUBLISHED-UNVERIFIED dimensions. It is not a
measurement and not an operating limit (ECR §7J, §13).
"""
from __future__ import annotations

import math
from typing import Optional

from . import fluids
from ..cad.revb_capillary import KIMBLE_GLASS, P712, CapillaryPlatform

_P712_THRU_MM = P712.thru_hole_mm  # 0.50


def _point(d_i_mm: float, length_mm: float, Q_l_m3s: float, P_pa: float, T_K: float) -> dict:
    d = d_i_mm * 1e-3
    L = length_mm * 1e-3
    A = math.pi * d * d / 4.0
    V = A * L
    rho = fluids.density(P_pa, T_K, "Water")
    mu = fluids.viscosity(P_pa, T_K, "Water")
    u = Q_l_m3s / A if A > 0 else float("nan")
    tau = V / Q_l_m3s if Q_l_m3s > 0 else float("inf")
    Re = rho * u * d / mu
    dP_laminar = 128.0 * mu * L * Q_l_m3s / (math.pi * d**4)
    return {
        "d_i_mm": d_i_mm,
        "volume_uL": V * 1e9,
        "residence_time_liquid_only_s": tau,
        "velocity_mm_s": u * 1e3,
        "reynolds": Re,
        "dP_laminar_reference_mbar": dP_laminar / 100.0,
        "_note_dP": "REFERENCE ONLY — single-phase; do NOT apply to slug-flow methane–water (ECR §7E)",
    }


def tee_expansion(d_i_mm: float, Q_l_m3s: float, P_pa: float, T_K: float,
                  tee_hole_mm: float = _P712_THRU_MM) -> dict:
    """Flow expanding from the 0.50 mm P-712 through-hole into the capillary bore (ECR §7F)."""
    a_tee = math.pi * (tee_hole_mm * 1e-3) ** 2 / 4.0
    a_cap = math.pi * (d_i_mm * 1e-3) ** 2 / 4.0
    u_tee = Q_l_m3s / a_tee
    u_cap = Q_l_m3s / a_cap
    return {
        "tee_hole_mm": tee_hole_mm,
        "capillary_id_mm": d_i_mm,
        "area_ratio_cap_over_tee": a_cap / a_tee,
        "velocity_tee_mm_s": u_tee * 1e3,
        "velocity_capillary_mm_s": u_cap * 1e3,
        "velocity_drop_factor": u_tee / u_cap if u_cap > 0 else float("inf"),
        "note": "sudden expansion into a larger bore → possible recirculation/dead zones and a "
                "flow-regime shift away from sub-mm Taylor flow; qualitative, not a validated ΔP (ECR §7F,G)",
    }


def dead_volume(adapter_uL: Optional[float] = None) -> dict:
    """P-712 swept volume plus any CONFIRMED adapter volume (ECR §7H). Adapter unknown → flagged."""
    d = {"tee_swept_uL": P712.swept_volume_uL}
    if adapter_uL is None:
        d["adapter_uL"] = None
        d["total_uL"] = None
        d["note"] = "adapter not yet selected/confirmed (ECR §5) — total dead volume cannot be stated yet"
    else:
        d["adapter_uL"] = adapter_uL
        d["total_uL"] = P712.swept_volume_uL + adapter_uL
    return d


def scenario_fluidics(platform: CapillaryPlatform,
                      Q_l_ul_min: float = 5.0,
                      P_bar: float = 50.0,
                      T_C: float = 5.0,
                      adapter_uL: Optional[float] = None) -> dict:
    """Full §7 A–F,H reference for a platform, evaluated at both ID-range ends.

    ``Q_l_ul_min`` is a liquid-only reference flow (ECR §7B). P,T set the water properties.
    """
    P_pa = P_bar * 1e5
    T_K = T_C + 273.15
    Q = Q_l_ul_min * fluids.ULMIN_TO_M3S
    id_lo, id_hi = platform.id_range_mm
    length = platform.length_mm

    ends = {"id_min": _point(id_lo, length, Q, P_pa, T_K)}
    if id_hi != id_lo:
        ends["id_max"] = _point(id_hi, length, Q, P_pa, T_K)
    expansion = {"id_min": tee_expansion(id_lo, Q, P_pa, T_K)}
    if id_hi != id_lo:
        expansion["id_max"] = tee_expansion(id_hi, Q, P_pa, T_K)

    return {
        "platform": platform.summary(),
        "conditions": {"Q_l_ul_min": Q_l_ul_min, "P_bar": P_bar, "T_C": T_C,
                       "basis": "liquid-only reference (water properties); gas-liquid evaluated separately (ECR §7B)"},
        "A_to_E_by_id_end": ends,
        "F_tee_expansion_by_id_end": expansion,
        "H_dead_volume": dead_volume(adapter_uL),
        "status": "MODEL reference from PUBLISHED-UNVERIFIED dimensions; not a measurement or operating limit (ECR §7J, §13)",
    }
