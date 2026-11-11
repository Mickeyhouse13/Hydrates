"""Capillary support strategies in the cooled rail: contact locations, contact arc, finished-OD sensitivity, thermal contact resistance, fluid-to-rail offset, movement,
optical repeatability and assembly / damage risk (Rev A interface review).

Why this module exists: the visual-review CAD placed the capillary axis 55 um ABOVE the groove floor (r_max + 50 um clearance) - not a verified dry-contact arrangement - while the
Phase 7 wedge model assumes the capillary lies ON the floor. The Params option capillary_seating = "floor" (default) now makes the CAD match the wedge model; the 55 um geometry
remains available as "legacy" and is reported here as a floating bound (offset ~1.05 K), never as a design gap.

Strategies (all in the same 15 um fluoropolymer-coated, 363 um provisional finished OD; groove dimensions PROVISIONAL until Molex confirms the finished OD):
  A  flat floor, rectangular groove (the CAD): gravity seating, contact LINE on the floor, gas wedge on both sides; lateral play inside the 473 um groove.
  B  90 deg V-groove: two contact lines at 45 deg from the vertical, self-centring; 2 wedge pairs; axis height varies 1/sin(45 deg) per um of radius.
  C  round-bottom (shaped) groove, radius R_g = r_max + 5 um: conformal, gap = delta0 + (R_g - r)(1 - cos phi); contact depends on the actual OD; the groove must exceed r_max
     or the capillary is pinched; micro-machining capability UNCONFIRMED.
  D  flat floor + controlled compliant retention (two pads outside the 30 mm observation window, force per length F'): the retention reduces lift-off of the capillary where the rail
     is not flat and sets a Hertz contact patch. The window region itself is held only by its ends.
All inputs marked ASSUMED are replaced by measurements; nothing here selects or finalises a groove.
"""
from __future__ import annotations

import math

import numpy as np

from . import fluid_temperature as ft

# ---- material and process assumptions (ASSUMED; replace with supplier data / measurements) ----
E_SI, NU_SI = 73e9, 0.17                  # fused silica
E_AF, NU_AF = 1.0e9, 0.40                 # Teflon AF coating (ASSUMED: grade unknown; AF1600-AF2400 are ~1 GPa class)
E_CU, NU_CU = 117e9, 0.34
RHO_SI, RHO_AF, RHO_W = 2200.0, 2150.0, 998.0
CTE_CU, CTE_SI = 16.5e-6, 0.5e-6
MU_FRICTION = 0.15                        # PTFE-class coating on copper (ASSUMED)
OD_TOL_UM = 10.0                          # +/- finished-OD tolerance carried by the CAD (PROVISIONAL, unconfirmed by Molex)
FLATNESS_UM = 5.0                         # rail floor flatness (peak-valley, ASSUMED lapped copper)
DELTA0_UM = (0.5, 2.0, 5.0)               # effective contact gap (roughness + particles + flatness), the unmeasured parameter

G_EARTH = 9.80665


def radii_m(p):
    return {"min": (p.finished_od - p.od_tol) / 2e3, "nom": p.finished_od / 2e3, "max": (p.finished_od + p.od_tol) / 2e3}


def geo_for_radius(p, r_f):
    g = ft.geometry(p)
    g["r_f"] = r_f                                    # coating thickness absorbs the OD variation (silica OD 333 um fixed)
    return g


def weight_per_length(p):
    """Self-weight of the water-filled coated capillary [N/m]."""
    geo = ft.geometry(p)
    a_si = math.pi * (geo["r_si"] ** 2 - geo["r_i"] ** 2)
    a_af = math.pi * (geo["r_f"] ** 2 - geo["r_si"] ** 2)
    a_w = math.pi * geo["r_i"] ** 2
    return G_EARTH * (RHO_SI * a_si + RHO_AF * a_af + RHO_W * a_w)


def hertz_half_width(f_per_len, r_m, e1=E_AF, nu1=NU_AF, e2=E_CU, nu2=NU_CU):
    """Cylinder (coating) on a flat metal plane: b = sqrt(4 F' R / (pi E*)), p0 = 2F'/(pi b)  [m, Pa]. Line-contact Hertz; the 15 um coating is thicker than b for the loads
    of interest (b <~ 10 um), so the coating modulus governs (ASSUMED E_AF)."""
    e_star = 1.0 / ((1 - nu1**2) / e1 + (1 - nu2**2) / e2)
    b = math.sqrt(4.0 * f_per_len * r_m / (math.pi * e_star))
    return b, 2.0 * f_per_len / (math.pi * b) if b > 0 else float("inf")


def conformity_wavelength_m(f_per_len, amp_m=FLATNESS_UM * 1e-6, p=None):
    """Shortest floor undulation wavelength the capillary follows under a distributed load w: w = EI (2 pi/lambda)^4 a  ->  lambda_c = 2 pi (EI a / w)^(1/4).
    Shorter waves are bridged (the capillary rests on the crests); EI of the silica tube only (the coating is ~100x softer)."""
    r_o, r_i = 166.5e-6, 50e-6
    ei = E_SI * math.pi / 4 * (r_o**4 - r_i**4)
    return 2 * math.pi * (ei * amp_m / f_per_len) ** 0.25, ei


# ---------------------------------------------------------------------------------------------- conductance per strategy
def _g_round(geo, delta0_m, big_delta_m, a_w, k_gas=ft.K_N2, depth_m=0.1688e-3, h_cut=200e-6, n=20001):
    r = geo["r_f"]
    phi_max = math.acos(max(-1.0, 1.0 - depth_m / r))
    ph = np.linspace(-phi_max, phi_max, n)
    h = delta0_m + big_delta_m * (1.0 - np.cos(ph))
    dg = np.where(h <= h_cut, 1.0 / (a_w + h / (k_gas * r)), 0.0)
    return float(np.sum((dg[1:] + dg[:-1]) * np.diff(ph)) / 2.0)


def conductance(p, strategy, delta0_m, r_f=None, xs_m=0.0):
    """Gas-wedge + wall conductance per length G' [W/m.K] for strategy 'flat' | 'vee' | 'round' | 'float' (legacy 55 um above the floor)."""
    r_f = ft.geometry(p)["r_f"] if r_f is None else r_f
    geo = geo_for_radius(p, r_f)
    a_w = ft.a_wall(geo)
    half = p.groove_width / 2 * 1e-3
    if strategy == "flat":
        return ft.g_wedge(geo, delta0_m, half, xs_m=xs_m, wall_height_above_bottom_m=p.groove_depth * 1e-3, a_w=a_w)
    if strategy == "vee":
        return 2.0 * ft.g_wedge(geo, delta0_m, 1e-3, wall_height_above_bottom_m=0.0, a_w=a_w)      # plane flanks tangent at +/-45 deg: two identical wedges
    if strategy == "round":
        rg = radii_m(p)["max"] + 5e-6
        return _g_round(geo, delta0_m, rg - r_f, a_w, depth_m=p.groove_depth * 1e-3)
    if strategy == "float":
        return ft.g_wedge(geo, p.groove_floor_gap * 1e-3 if p.groove_floor_gap else 55e-6, half, wall_height_above_bottom_m=p.groove_depth * 1e-3, a_w=a_w)
    raise ValueError(strategy)


def offset_k(p, g_contact, r_f=None, t_fluid_k=277.7, h_amb=10.0):
    geo = geo_for_radius(p, ft.geometry(p)["r_f"] if r_f is None else r_f)
    q_amb, q_hyd = ft.q_prime(geo, t_fluid_k, h_amb=h_amb)
    r_tot = ft.r_water(geo) + 1.0 / g_contact
    return (q_amb + q_hyd) * r_tot, r_tot, 1.0 / g_contact


def thermal_arc_deg(p, strategy, delta0_m, r_f=None, gap_limit_m=5e-6):
    """Angular extent (both sides) over which the gas gap is <= gap_limit [deg]: the arc that carries the heat (geometry only)."""
    r = ft.geometry(p)["r_f"] if r_f is None else r_f
    if strategy in ("flat", "vee"):
        if delta0_m >= gap_limit_m:
            return 0.0
        one = math.acos(1.0 - (gap_limit_m - delta0_m) / r)
        return math.degrees(2 * one) * (2 if strategy == "vee" else 1)
    if strategy == "round":
        big = radii_m(p)["max"] + 5e-6 - r
        if delta0_m >= gap_limit_m:
            return 0.0
        return math.degrees(2 * math.acos(max(-1.0, 1.0 - (gap_limit_m - delta0_m) / big)))
    return 0.0


# ---------------------------------------------------------------------------------------------- full comparison
def lateral_play_um(p, strategy, r_f):
    w = p.groove_width * 1e3
    if strategy == "flat":
        return (w / 2 - r_f * 1e6)                           # +/- this, each side
    if strategy == "vee":
        return 0.0
    if strategy == "round":
        return 0.0
    return (w / 2 - r_f * 1e6)


def axis_height_um(strategy, r_um):
    """Capillary axis height above the groove floor / vertex reference for a radius r (um), re. the nominal case (the CAD axis z = 0 is the nominal)."""
    if strategy == "vee":
        return r_um / math.sin(math.radians(45.0))
    return r_um


def compare(p, delta0_um=2.0, retention_f_per_len=20.0):
    rad = radii_m(p)
    rows = []
    w_self = weight_per_length(p)
    for name, key, label in (("A", "flat", "flat floor, rectangular groove (CAD)"), ("B", "vee", "90 deg V-groove"), ("C", "round", "round-bottom groove R_g = r_max + 5 um"),
                             ("D", "flat", "flat floor + compliant retention pads")):
        per_od = {}
        for tag, r in rad.items():
            g = conductance(p, key, delta0_um * 1e-6, r_f=r)
            off, rtot, rc = offset_k(p, g, r_f=r)
            per_od[tag] = {"G": g, "offset_K": off, "R_total": rtot, "R_contact_wall": rc, "arc_deg": thermal_arc_deg(p, key, delta0_um * 1e-6, r_f=r),
                           "lateral_play_um": lateral_play_um(p, key, r), "axis_um": axis_height_um(key, r * 1e6)}
        f_ret = retention_f_per_len if name == "D" else w_self
        b, p0 = hertz_half_width(f_ret, rad["nom"])
        rows.append({"id": name, "label": label, "strategy": key, "per_od": per_od, "F_per_len": f_ret, "hertz_b_um": b * 1e6, "hertz_arc_deg": math.degrees(2 * b / rad["nom"]), "hertz_p0_MPa": p0 / 1e6})
    return rows


def delta0_sweep(p):
    out = {}
    for key in ("flat", "vee", "round"):
        out[key] = [(d, offset_k(p, conductance(p, key, d * 1e-6))[0]) for d in (0.3, 1.0, 2.0, 5.0, 10.0, 25.0)]
    return out


def floating_bound(p):
    """Legacy visual-review geometry: capillary 55 um above the floor (flat groove): bound, not a design."""
    g = ft.g_wedge(ft.geometry(p), 55e-6, p.groove_width / 2 * 1e-3, wall_height_above_bottom_m=0.2238e-3, a_w=ft.a_wall(ft.geometry(p)))
    return offset_k(p, g)


def movement_and_forces(p, retention_f_per_len=20.0, pad_length_mm=10.0, delta_t_k=20.0):
    rad = radii_m(p)
    w_self = weight_per_length(p)
    lam_g, ei = conformity_wavelength_m(w_self)
    lam_r, _ = conformity_wavelength_m(retention_f_per_len)
    slip_um = (CTE_CU - CTE_SI) * delta_t_k * p.cooled_length * 1e3                      # mm * 1e-6 -> um (rail contracts under the pinned capillary)
    n_pad = retention_f_per_len * 2 * pad_length_mm * 1e-3                                  # total retention force for two pads [N]
    f_fric = MU_FRICTION * n_pad
    area_si = math.pi * (ft.geometry(p)["r_si"] ** 2 - ft.geometry(p)["r_i"] ** 2)
    # global bending when a post / carrier is mis-set in height by dz over the free span L (end-supported beam with a central offset): curvature ~ 8 dz / L^2
    dz, span = 100e-6, 0.100
    kappa = 8 * dz / span**2
    sigma_bend = E_SI * ft.geometry(p)["r_si"] * kappa
    return {"w_self_N_per_m": w_self, "EI_Nm2": ei, "lambda_gravity_mm": lam_g * 1e3, "lambda_retention_mm": lam_r * 1e3, "F_retention_total_N": n_pad,
            "thermal_slip_um": slip_um, "friction_axial_N": f_fric, "friction_stress_MPa": f_fric / area_si / 1e6,
            "bending_dz_um": dz * 1e6, "bending_span_mm": span * 1e3, "bending_stress_MPa": sigma_bend / 1e6,
            "lateral_play_nominal_um": lateral_play_um(p, "flat", rad["nom"]), "lateral_play_max_od_um": lateral_play_um(p, "flat", rad["max"]), "lateral_play_min_od_um": lateral_play_um(p, "flat", rad["min"]),
            "round_groove_radius_um": (rad["max"] + 5e-6) * 1e6, "round_pinch_margin_um": 5.0, "retention_pad_length_mm": pad_length_mm}


def focus_and_field(p):
    """Optical consequences (532 nm): wave depth of field lambda/NA^2 versus the axis-height variation across the OD tolerance, per strategy."""
    out = {}
    for tag, na in (("10x MPlanN (NA 0.25)", 0.25), ("50x LCPLN50XIR (NA 0.65, provisional)", 0.65)):
        out[tag] = {"dof_um": 0.532 / na**2}
    rad = radii_m(p)
    out["axis_shift_um"] = {k: axis_height_um(k, rad["max"] * 1e6) - axis_height_um(k, rad["min"] * 1e6) for k in ("flat", "vee", "round")}
    return out
