"""Phase 4b: enclosure thermal model with natural convection, purge-driven convection and purge sensible load modelled SEPARATELY.

Baseline decisions (user, MH-100 Rev A): dry capillary contact (no paste/pad); 6 mm closed-cell AF/ArmaFlex insulation on
non-optical external cold surfaces at k = 0.036 W/m.K (grade/installation to be verified); sealed enclosure with dry-N2 purge,
design case 0.2 sL/min, maintenance flows 0-0.2 sL/min. No fixed convection coefficient is imposed: h comes from correlations.

Network (all temperatures K):
  * Frame top and the cover-in-opening conduct to the lid across thin gas gaps (conduction, k_gas/gap), then through the lid /
    window and the outside surface (natural convection + radiation) to ambient.
  * Frame sides/ends and the insulated stack exchange with a well-mixed enclosure gas node via natural convection
    (Churchill-Chu vertical plate) mixed with purge-driven forced convection (laminar flat plate), h = (h_n^3 + h_f^3)^(1/3).
  * Gas node: walls (polymer shell + outside surface) and the purge inflow warm it; the cold surfaces cool it.
  * Purge sensible load is carried by the gas node (mass flow x cp x temperature change).
  * Humidity: well-mixed steady state, dry-N2 purge diluting leak ingress of room air; dew point from CoolProp psychrometrics.
ASSUMED / unsourced: shell k, wall thickness, emissivity, leak rates, thermal-isolation fraction of the frame, cold-surface
temperatures. Textbook correlations are standard (Churchill-Chu, laminar flat plate); applicability at these tiny length scales is
a limitation. Jet impingement at the purge inlet and gas stratification are NOT modelled.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import CoolProp.CoolProp as CP

from mh100.cad.parameters import Params

SIGMA = 5.670374419e-8
P_ATM = 101325.0
RHO_N2_STD = 1.2504            # kg/m3 at 0 C, 1 atm
G = 9.80665
K_ARMAFLEX = 0.036             # W/m.K, user-specified preliminary value (grade and installation to be verified)
K_GLASS = 1.4                  # fused silica / borosilicate order of magnitude (assumed)
T_AMB = 295.15                 # 22 C
RH_AMB = 0.50


@dataclass(frozen=True)
class EnclosureAssumptions:
    t_amb: float = T_AMB
    rh_amb: float = RH_AMB
    k_wall: float = 0.2            # W/m.K polymer shell/lid (ASSUMED)
    t_wall: float = 2.0e-3
    t_lid: float = 1.5e-3
    eps_out: float = 0.9           # outside emissivity (ASSUMED)
    insulation_k: float = K_ARMAFLEX
    insulation_t: float | None = None   # None -> Params.insulation_thickness (decision: 6 mm)
    frame_cold_fraction: float = 1.0   # 1 = bare aluminium frame at rail temperature; <1 = partly isolated frame
    leak_slpm: float = 0.002       # room-air ingress equivalent (ASSUMED; seals not designed)


def n2_props(T, P=P_ATM):
    f = lambda q: CP.PropsSI(q, "T", T, "P", P, "Nitrogen")
    rho, mu, k, cp = f("D"), f("V"), f("L"), f("C")
    return {"rho": rho, "mu": mu, "k": k, "cp": cp, "Pr": mu * cp / k, "nu": mu / rho, "alpha": k / (rho * cp), "beta": 1.0 / T}


def slpm_to_kgs(q_slpm):
    return q_slpm * 1e-3 / 60.0 * RHO_N2_STD


def h_natural_vertical(L, dT, T_film):
    """Churchill-Chu whole-range vertical plate; Nu_min ~ 0.68 (conduction limit) for tiny Ra. h [W/m2K]."""
    p = n2_props(T_film)
    ra = G * p["beta"] * abs(dT) * L**3 / (p["nu"] * p["alpha"])
    nu = (0.825 + 0.387 * ra ** (1 / 6) / (1 + (0.492 / p["Pr"]) ** (9 / 16)) ** (8 / 27)) ** 2
    return nu * p["k"] / L


def h_forced_plate(u, L, T_film):
    """Laminar flat plate (Re < 5e5), h = 0.664 Re^0.5 Pr^(1/3) k/L; 0 for no flow."""
    if u <= 0:
        return 0.0
    p = n2_props(T_film)
    re = u * L / p["nu"]
    return 0.664 * re**0.5 * p["Pr"] ** (1 / 3) * p["k"] / L


def h_mixed(hn, hf):
    return (hn**3 + hf**3) ** (1 / 3)


def h_outside(T_surf, a: EnclosureAssumptions, L=0.05):
    """Outside surface to ambient: natural convection (vertical plate) + linearised radiation."""
    T_f = 0.5 * (T_surf + a.t_amb)
    dT = max(a.t_amb - T_surf, 0.05)
    return h_natural_vertical(L, dT, T_f) + 4 * a.eps_out * SIGMA * T_f**3


def dew_point(T_gas, w):
    """Dew point [K] of moist N2/air at humidity ratio w (kg water / kg dry gas) using air psychrometrics (CoolProp HAPropsSI)."""
    return CP.HAPropsSI("D", "T", T_gas, "P", P_ATM, "W", w)


def w_ambient(a: EnclosureAssumptions):
    return CP.HAPropsSI("W", "T", a.t_amb, "P", P_ATM, "R", a.rh_amb)


def dew_point_enclosure(purge_slpm, a: EnclosureAssumptions, T_gas=None):
    """Steady well-mixed humidity: ingress of room air (leak_slpm) diluted by dry purge. Returns (w, T_dew [K])."""
    mleak = slpm_to_kgs(a.leak_slpm)
    mpurge = slpm_to_kgs(purge_slpm)
    w = w_ambient(a) * mleak / (mleak + mpurge) if (mleak + mpurge) > 0 else w_ambient(a)
    return w, dew_point(T_gas or a.t_amb, w)


@dataclass(frozen=True)
class Areas:
    frame_top: float
    frame_sides: float
    cover_open: float
    insulated_inner: float       # cold stack surfaces behind the ArmaFlex layer
    wall_total: float            # shell walls + lid (to ambient)
    cross_section: float         # enclosure interior cross-section for purge velocity
    gap_frame_lid: float
    gap_cover_lid: float
    char_len_frame: float


def areas_from(p: Params) -> Areas:
    ex, ey = p.base[0] - 2 * p.enclosure_inset, p.base[1] - 2 * p.enclosure_inset
    h_int = (p.z_lid_bottom - p.z_base_top) * 1e-3
    wall = (2 * (ex + ey) * (p.z_lid_bottom - p.z_base_top) + ex * ey) * 1e-6
    ft = (p.rail_length * p.frame_width - p.window_length * p.frame_opening_width) * 1e-6
    fs = 2 * (p.rail_length + p.frame_width) * p.frame_thickness * 1e-6
    cov = p.window_length * p.frame_opening_width * 1e-6
    ins = (2 * (p.rail_length + p.rail_width) * p.rail_thickness + 2 * (p.tec_size[0] + p.tec_size[1]) * p.tec_size[2]) * 1e-6
    return Areas(ft, fs, cov, ins, wall, (ex - 2 * p.enclosure_wall) * 1e-3 * h_int, p.enclosure_lid_gap * 1e-3,
                 (p.z_lid_bottom - p.z_cover_top) * 1e-3, p.frame_thickness * 1e-3)


def cold_load(T_cold, purge_slpm, p: Params, a: EnclosureAssumptions = EnclosureAssumptions()):
    """Cooling load on the cold block [W] and its parts, plus enclosure gas temperature."""
    ar = areas_from(p)
    T_amb = a.t_amb
    k_g = n2_props(0.5 * (T_amb + T_cold))["k"]
    h_out = h_outside(T_amb - 5.0, a)
    # (1) frame top -> lid across the thin gas gap (conduction), through the lid, to ambient
    r1 = ar.gap_frame_lid / k_g + a.t_lid / a.k_wall + 1.0 / h_out
    g_frame_top = a.frame_cold_fraction * ar.frame_top / r1
    # (2) cover in the opening -> lid window (glass) across the gas gap -> ambient
    r2 = ar.gap_cover_lid / k_g + p.enclosure_window_glass * 1e-3 / K_GLASS + 1.0 / h_out
    g_cover = ar.cover_open / r2
    # (3) gas node: forced + natural convection to frame sides and to the insulated stack outer surface
    mdot = slpm_to_kgs(purge_slpm)
    u = (purge_slpm * 1e-3 / 60.0) / ar.cross_section if purge_slpm > 0 else 0.0
    T_film = 0.5 * (T_amb + T_cold)
    dT_nat = max(0.5 * (T_amb - T_cold), 0.5)
    h_n = h_natural_vertical(ar.char_len_frame, dT_nat, T_film)
    h_f = h_forced_plate(u, 0.06, T_film)
    h_c = h_mixed(h_n, h_f)
    g_sides = a.frame_cold_fraction * ar.frame_sides * h_c
    h_ins_out = h_mixed(h_natural_vertical(0.01, dT_nat, T_film), h_f)
    t_ins = a.insulation_t if a.insulation_t is not None else p.insulation_thickness * 1e-3
    g_ins = ar.insulated_inner / (t_ins / a.insulation_k + 1.0 / h_ins_out) if t_ins > 0 else ar.insulated_inner * h_ins_out
    g_cold_gas = g_sides + g_ins
    r_wall = a.t_wall / a.k_wall + 1.0 / h_out
    g_wall = ar.wall_total / r_wall
    cp = n2_props(T_amb)["cp"]
    g_purge = mdot * cp
    T_g = (g_wall * T_amb + g_purge * T_amb + g_cold_gas * T_cold) / (g_wall + g_purge + g_cold_gas)
    q_frame_top = g_frame_top * (T_amb - T_cold)
    q_cover = g_cover * (T_amb - T_cold)
    q_sides = g_sides * (T_g - T_cold)
    q_ins = g_ins * (T_g - T_cold)
    q_purge_sensible = g_purge * (T_amb - T_g)           # enthalpy the purge gives up to the node (leaves at T_g)
    return {"T_cold_K": T_cold, "purge_slpm": purge_slpm, "T_gas_K": T_g, "h_natural": h_n, "h_forced": h_f, "h_mixed": h_c,
            "h_outside": h_out, "u_purge_m_s": u, "Q_frame_top_W": q_frame_top, "Q_cover_W": q_cover, "Q_frame_sides_W": q_sides,
            "Q_insulated_stack_W": q_ins, "Q_total_W": q_frame_top + q_cover + q_sides + q_ins, "Q_purge_into_node_W": q_purge_sensible,
            "Q_wall_into_node_W": g_wall * (T_amb - T_g)}


def capillary_gain_per_length(T_fluid, p: Params, a: EnclosureAssumptions = EnclosureAssumptions()):
    """Heat gain per metre of capillary through the optical stack (cover touching, gas gap to lid window, outside) [W/m]."""
    ar = areas_from(p)
    r_f = p.finished_od / 2 * 1e-3
    k_g = n2_props(0.5 * (a.t_amb + T_fluid))["k"]
    h_out = h_outside(a.t_amb - 5.0, a)
    r_tot = (0.5 * r_f) / k_g + p.cover_thickness * 1e-3 / K_GLASS + ar.gap_cover_lid / k_g + p.enclosure_window_glass * 1e-3 / K_GLASS + 1.0 / h_out
    return (2 * r_f / r_tot) * (a.t_amb - T_fluid)
