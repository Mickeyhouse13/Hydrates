"""Fluid-to-rail temperature offset: governing equations, contact models, flow/thermal-entrance effect, uncertainty (Phase 7).

    T_fluid = T_rail + dT_offset,     dT_offset = q' * R'_total          [K],  q' [W/m], R' [K.m/W]
    q'      = q'_amb + q'_hyd,        q'_amb = h_amb * pi * r_f * (T_amb - T_fluid)   (exposed upper half of the coated capillary)
                                      q'_hyd = P_hydrate / L_cooled                    (3.89 mW upper bound over 50 mm = 0.078 W/m)
    R'_total = R'_water + 1/G'_contact                                   (series: bore convection, then wall + gas contact in parallel over the circumference)

Three contact models (all in K.m/W per unit length):
  * PHASE4 (uniform film, the number behind "2.2 K"): R'_contact = gap/(k_gas r_f theta), 50 um film over 60 deg (= the groove side clearance, NOT the bottom gap),
    wall resistance divided by phi = theta/360.  Kept for traceability; it treats the 55 um groove clearance as if it were the film under the capillary.
  * WEDGE (geometric): the capillary lies on the flat groove bottom with a minimum gap delta0 (roughness/particles); the gas gap grows as r(1-cos th)+delta0 toward the
    sides, and the side walls (clearance s) add gap h = s - r sin th. Each angular element is a series wall resistance a_w + gas h/(k r); elements conduct in parallel
    (circumferential conduction in the thin wall is ignored: conservative). delta0 and the seating are UNMEASURED: the result is a distribution, not a number.
  * SAPPHIRE: the capillary lies on a polished flat (small delta0), heat leaves by lateral conduction in the sapphire strip into copper lands (+ a joint resistance).
Solid-to-solid contact at the tangent line is not added (conservative). Pressure does not enter the offset: the gap gas is purge nitrogen near 1 atm and the water
properties change by <1 % over 30-80 bar; pressure acts through T_eq(P). A gas slug in the bore (methane, k ~0.03 W/m.K) would raise R'_water ~20x locally: flagged, not modelled.
"""
from __future__ import annotations

import math

import numpy as np

from . import thermal_network as tn

K_N2 = 0.0245
K_WATER, RHO_W, CP_W = 0.6, 998.0, 4180.0
NU_LAMINAR = 4.36                  # fully developed laminar, constant wall flux


def geometry(p):
    return {"r_i": p.capillary_id / 2 * 1e-3, "r_si": p.silica_od / 2 * 1e-3, "r_f": p.finished_od / 2 * 1e-3}


def a_wall(geo, k_si=1.4, k_af=0.15):
    """Radial wall resistance per radian [K.m/W]: R'_wall,element = a_w / d(theta)."""
    return math.log(geo["r_si"] / geo["r_i"]) / k_si + math.log(geo["r_f"] / geo["r_si"]) / k_af


def r_water(geo, k_w=K_WATER, nu=NU_LAMINAR):
    """Bore convection resistance per length: 1/(h pi D), h = Nu k / D  ->  R' = 1/(pi Nu k)."""
    return 1.0 / (math.pi * nu * k_w)


def q_prime(geo, t_fluid_k, t_amb_k=295.15, h_amb=10.0, hydrate_w=3.89e-3, l_cooled=0.05):
    q_amb = h_amb * math.pi * geo["r_f"] * (t_amb_k - t_fluid_k)
    q_hyd = hydrate_w / l_cooled
    return q_amb, q_hyd


def g_wedge(geo, delta0_m, groove_half_width_m, xs_m=0.0, wall_height_above_bottom_m=0.2238e-3, k_gas=K_N2, a_w=None, h_cut_m=200e-6, n=20001):
    """Parallel conductance per length [W/m.K] through the gas wedge (+ wall) around the circumference of a capillary lying on a flat groove bottom.
    xs = lateral shift of the capillary toward one wall (m); the walls are at +/- groove_half_width (relative to the groove centre)."""
    r = geo["r_f"]
    a_w = a_wall(geo) if a_w is None else a_w
    th = np.linspace(-math.pi, math.pi, n)
    x, y = r * np.sin(th), -r * np.cos(th)                       # theta measured from straight down; centre at the origin
    y_bottom = -(r + delta0_m)
    h = y - y_bottom                                              # vertical gap to the flat bottom
    y_wall_top = y_bottom + wall_height_above_bottom_m
    xr, xl = groove_half_width_m - xs_m, groove_half_width_m + xs_m   # distances from the capillary axis to the right/left wall
    h_r = np.where(y <= y_wall_top, xr - x, np.inf)
    h_l = np.where(y <= y_wall_top, xl + x, np.inf)
    h = np.minimum(h, np.minimum(np.where(x > 0, h_r, np.inf), np.where(x < 0, h_l, np.inf)))
    h = np.maximum(h, delta0_m)
    ok = h <= h_cut_m
    dg = np.where(ok, 1.0 / (a_w + h / (k_gas * r)), 0.0)
    return float(np.sum((dg[1:] + dg[:-1]) * np.diff(th)) / 2.0)          # trapezoid rule (np.trapz/np.trapezoid differ between numpy 1.x and 2.x)


def offset_wedge(p, delta0_m, xs_m=0.0, t_fluid_k=277.7, h_amb=10.0, k_af=0.15, k_si=1.4):
    geo = geometry(p)
    g = g_wedge(geo, delta0_m, groove_half_width_m=p.groove_width / 2 * 1e-3, xs_m=xs_m, a_w=a_wall(geo, k_si, k_af))
    r_tot = r_water(geo) + 1.0 / g
    q_amb, q_hyd = q_prime(geo, t_fluid_k, h_amb=h_amb)
    return {"G_contact": g, "R_total": r_tot, "R_water": r_water(geo), "R_contact_wall": 1.0 / g, "q_amb": q_amb, "q_hyd": q_hyd, "offset_K": (q_amb + q_hyd) * r_tot}


def offset_phase4(p, t_fluid_k=277.7, h_amb=10.0, arc_deg=60.0, gap_m=50e-6, k_af=0.15):
    a = tn.Assumptions(h_amb=h_amb, contact_arc_deg=arc_deg, gap=gap_m, k_af=k_af)
    r = tn.fluid_rail_offset(geometry(p), a, t_fluid_k, hydrate_power_w=3.89e-3)
    r["offset_K"] = r["dT_total_K"]
    return r


def offset_sapphire(p, delta0_m=0.3e-6, strip_mm=2.0, thick_mm=1.0, k_sapphire=32.0, joint_t_um=25.0, joint_k=1.0, t_fluid_k=277.7, h_amb=10.0, k_af=0.15):
    """Capillary on a polished sapphire flat (no side walls): wedge conduction on a plane, then lateral sapphire spreading and a joint to copper."""
    geo = geometry(p)
    g = g_wedge(geo, delta0_m, groove_half_width_m=1.0, a_w=a_wall(geo, 1.4, k_af))          # walls out of reach: plane only
    half = strip_mm / 2 * 1e-3
    t = thick_mm * 1e-3
    r_sap = (half - 0.1e-3) / (k_sapphire * t) / 2                                            # two sides in parallel, source half-width ~0.1 mm
    r_joint = joint_t_um * 1e-6 / (joint_k * strip_mm * 1e-3)                                 # joint under the strip
    r_tot = r_water(geo) + 1.0 / g + r_sap + r_joint
    q_amb, q_hyd = q_prime(geo, t_fluid_k, h_amb=h_amb)
    return {"G_contact": g, "R_total": r_tot, "R_sapphire": r_sap, "R_joint": r_joint, "offset_K": (q_amb + q_hyd) * r_tot}


def offset_distribution(p, n=4000, seed=7, t_fluid_k=277.7):
    """Monte Carlo of the WEDGE model. ASSUMED input distributions (replace with measurements): delta0 lognormal (median 2 um, sigma_ln 0.8),
    lateral seating shift uniform +/- the side clearance, k_AF U(0.10, 0.25), h_amb U(5, 15) W/m2K (enclosure natural convection with purge)."""
    rng = np.random.default_rng(seed)
    geo = geometry(p)
    s_clear = p.groove_width / 2 * 1e-3 - geo["r_f"]
    d0 = np.exp(rng.normal(math.log(2e-6), 0.8, n))
    xs = rng.uniform(-s_clear, s_clear, n)
    kaf = rng.uniform(0.10, 0.25, n)
    hamb = rng.uniform(5.0, 15.0, n)
    out = np.empty(n)
    for i in range(n):
        out[i] = offset_wedge(p, d0[i], xs[i], t_fluid_k, hamb[i], kaf[i])["offset_K"]
    return out


def thermal_length_m(q_ul_min, r_total):
    """e-folding length of the fluid temperature toward the wall temperature: L_th = (rho cp Q) R'."""
    mdot_cp = RHO_W * CP_W * q_ul_min * 1e-9 / 60.0
    return mdot_cp * r_total


def fluid_minus_rail_along(x_m, q_ul_min, r_total, offset_k, t_in_minus_rail_k):
    """Fluid minus rail temperature along the cooled length (x from the start of the cooled zone): relaxation from the inlet excess to the steady offset."""
    lth = thermal_length_m(q_ul_min, r_total)
    return offset_k + (t_in_minus_rail_k - offset_k) * np.exp(-np.asarray(x_m) / lth)


def solve_rail_setpoint(offset_fn, t_fluid_target_k, iters=30):
    """T_rail such that T_rail + offset(T_fluid) = target; offset depends on T_fluid through the ambient gain (fixed-point iteration)."""
    t_rail = t_fluid_target_k
    for _ in range(iters):
        t_rail_new = t_fluid_target_k - offset_fn(t_fluid_target_k)
        if abs(t_rail_new - t_rail) < 1e-9:
            break
        t_rail = t_rail_new
    return t_rail
