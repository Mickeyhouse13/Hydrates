"""Thermal isolation of the cooled assembly from the structural frame (base) by PEEK spacers: parallel conduction paths, stiffness,
focus drift. All conductivities, moduli and CTEs are ASSUMED textbook/unsourced values unless stated (PEEK k 0.29 W/m.K is the
project baseline; unfilled grade to be verified).

Concept (interpretation, to be confirmed): n PEEK spacers (default 4 x 5x5x5 mm) separate the cooled assembly (cold rail + TEC +
heat-rejection block stack) from the structural base; the rest of the gap is air. Fasteners through the spacers, the gas gap over
the whole stack footprint, radiation, wiring and the capillary are PARALLEL thermal paths and are reported separately.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

K_PEEK = 0.29          # W/m.K baseline (user); grade to verify
K_FASTENER = {"stainless": 15.0, "titanium": 6.7, "peek": 0.29, "nylon": 0.25, "none": 0.0}   # W/m.K ASSUMED
E_PEEK = 3.6e9         # Pa, unfilled PEEK order of magnitude (ASSUMED)
NU_PEEK = 0.4
CTE_PEEK = 47e-6       # 1/K ASSUMED (unfilled)
CTE = {"copper": 16.5e-6, "aluminium": 23e-6, "ceramic_tec": 7e-6, "fused_silica": 0.55e-6}
K_AIR = 0.0245
K_ARMAFLEX = 0.036
SIGMA = 5.670374419e-8


@dataclass(frozen=True)
class Supports:
    n: int = 4
    a: float = 5e-3
    b: float = 5e-3
    length: float = 5e-3
    k: float = K_PEEK
    n_fasteners: int = 4
    fastener_material: str = "stainless"
    fastener_area: float = 2.0e-6          # m2: M2 stress area ~2.07 mm2 (ASSUMED)
    footprint_area: float = 60e-3 * 30e-3  # cooled assembly underside over the gap
    gap_fill: str = "air"                  # "air" | "armaflex"
    eps_eff: float = 0.1                   # aluminium-to-aluminium radiation exchange (ASSUMED)
    wires: float = 0.0                     # W/K from lumped wiring (see wiring_conductance)


def g_spacers(s: Supports):
    """W/K through the spacers alone (fastener holes ignored in the PEEK area)."""
    return s.n * s.k * s.a * s.b / s.length


def g_fasteners(s: Supports):
    return s.n_fasteners * K_FASTENER[s.fastener_material] * s.fastener_area / s.length


def g_gas_gap(s: Supports):
    """Conduction through the gap over the full stack footprint (minus spacer footprints)."""
    area = max(s.footprint_area - s.n * s.a * s.b, 0.0)
    k = K_AIR if s.gap_fill == "air" else K_ARMAFLEX
    return k * area / s.length


def g_radiation(s: Supports, t_mean=285.0):
    area = max(s.footprint_area - s.n * s.a * s.b, 0.0)
    return s.eps_eff * 4 * SIGMA * t_mean**3 * area


def wiring_conductance(n_leads, d_wire, length, k=390.0):
    """Lumped conduction along leads, W/K (copper assumed)."""
    return n_leads * k * math.pi / 4 * d_wire**2 / length


def capillary_conductance(od_si, d_id, length, k_si=1.4, k_w=0.6):
    area_si = math.pi / 4 * (od_si**2 - d_id**2)
    area_w = math.pi / 4 * d_id**2
    return (k_si * area_si + k_w * area_w) / length


def paths(s: Supports, dT=17.0):
    """All parallel paths: W/K and W at dT."""
    g = {"PEEK spacers": g_spacers(s), "fasteners": g_fasteners(s), "gas gap over footprint": g_gas_gap(s),
         "radiation across gap": g_radiation(s), "wiring (assumed)": s.wires}
    tot = sum(g.values())
    rows = {k: {"G_W_per_K": v, "Q_W": v * dT, "fraction": v / tot if tot else 0.0} for k, v in g.items()}
    rows["TOTAL"] = {"G_W_per_K": tot, "Q_W": tot * dT, "fraction": 1.0}
    return rows


def axial_stiffness(s: Supports):
    """N/m of the spacer set in compression (E A / L)."""
    return s.n * E_PEEK * s.a * s.b / s.length


def lateral_stiffness(s: Supports):
    """N/m in shear (G A / L); bending of a short block is ignored (stiffer)."""
    g = E_PEEK / (2 * (1 + NU_PEEK))
    return s.n * g * s.a * s.b / s.length


def deflection(force_n, stiffness_n_per_m):
    return force_n / stiffness_n_per_m


def focus_drift_um(s: Supports, dT_spacer_mean, dT_rail, rail_t=4e-3, tec_t=3.5e-3, dT_tec=10.0):
    """Vertical drop of the cold-rail top relative to the base on cooling (positive = rail top moves down) [um]:
    spacer shortening (mean spacer temperature change) + rail + TEC contraction. CTEs ASSUMED."""
    d_sp = CTE_PEEK * s.length * dT_spacer_mean
    d_rail = CTE["copper"] * rail_t * dT_rail
    d_tec = CTE["ceramic_tec"] * tec_t * dT_tec
    return (d_sp + d_rail + d_tec) * 1e6


def depth_of_focus_um(wavelength_nm, na, n=1.0):
    """Wave-optics axial resolution term n*lambda/NA^2 [um] (detector term ignored)."""
    return n * wavelength_nm * 1e-3 / na**2
