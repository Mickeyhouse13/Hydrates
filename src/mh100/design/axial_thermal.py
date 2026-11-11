"""Axial / transient fluid-temperature model, heat-gain boundary-condition reconciliation, TEC cool-down and calibration references.

Fluid energy balance along the capillary (x from the start of the cooled zone), per unit length, steady in the flow frame (axial conduction in the fluid and silica is negligible: the
fin length sqrt(kA R') ~ 0.5 mm, see `fin_length_mm`):

        rho cp Q dT/dx = (T_rail(x) - T)/R'_tot + q'_ext + q'_hyd(x)                 R'_tot = R'_water + 1/G'_contact(delta0, strategy)

Entrance length L_th = rho cp Q R'_tot; far downstream T - T_rail = (q'_ext + q'_hyd) R'_tot (the 'offset'). q'_ext is NOT a free parameter: it is the heat that the assembled geometry
lets reach the capillary (see `gain_models`). Status of every input is stated in the generated report (SOURCED / MODELLED / ASSUMED).
"""
from __future__ import annotations

import math

import CoolProp.CoolProp as CP
import numpy as np

from mh100.calculations import capillary_support as cs, enclosure_thermal as et, fluid_temperature as ft, tec_curves as tcv

RHO_W, CP_W = ft.RHO_W, ft.CP_W
T_AMB = et.T_AMB


def churchill_chu_h(d_m, t_s, t_inf):
    tf = 0.5 * (t_s + t_inf)
    f = lambda q: CP.PropsSI(q, "T", tf, "P", 101325.0, "Air")
    rho, mu, k, cp = f("D"), f("V"), f("L"), f("C")
    nu, alpha, pr = mu / rho, k / (rho * cp), mu * cp / k
    ra = 9.80665 / tf * abs(t_inf - t_s) * d_m**3 / (nu * alpha)
    nu_n = (0.6 + 0.387 * ra ** (1 / 6) / (1 + (0.559 / pr) ** (9 / 16)) ** (8 / 27)) ** 2
    return nu_n * k / d_m


def gain_models(p, t_fluid_k=277.7, cover_gap_um=60.0):
    """Heat gain per metre q' [W/m] of each model of the external gain, with the physical surfaces that each one describes and whether that situation exists in the assembled geometry."""
    geo = ft.geometry(p)
    r_f = geo["r_f"]
    k_g = et.n2_props(0.5 * (T_AMB + t_fluid_k))["k"]
    ar = et.areas_from(p)
    a = et.EnclosureAssumptions()
    h_out = et.h_outside(a.t_amb - 5.0, a)
    r_tot = (0.5 * r_f) / k_g + p.cover_thickness * 1e-3 / et.K_GLASS + ar.gap_cover_lid / k_g + p.enclosure_window_glass * 1e-3 / et.K_GLASS + 1.0 / h_out
    q_c_touch = (2 * r_f / r_tot) * (T_AMB - t_fluid_k)
    q_c_gap = (2 * r_f / (r_tot + cover_gap_um * 1e-6 / k_g)) * (T_AMB - t_fluid_k)
    h_cc = churchill_chu_h(2 * r_f, t_fluid_k, T_AMB)
    return {
        "a_exposed_halfcylinder_h10": {"q": 10.0 * math.pi * r_f * (T_AMB - t_fluid_k), "exists_in_cooled_section": False,
                                       "describes": "bare half-cylinder in room air with h = 10 W/m2K ASSUMED (Phase 4 / Phase 7 basis)",
                                       "why": "the cooled section lies in a groove under a cover, inside the sealed enclosure; no surface of the capillary sees room air there"},
        "b_free_cylinder_churchill_chu": {"q": h_cc * math.pi * r_f * (T_AMB - t_fluid_k), "exists_in_cooled_section": False, "h": h_cc,
                                          "describes": "free horizontal cylinder at 22 C ambient (upper bound for an UNCOVERED capillary)",
                                          "why": "applies only to the uncovered capillary outside the enclosure (inlet / outlet lines), which are not part of the cooled-section offset"},
        "c_stack_cover_touching": {"q": q_c_touch, "exists_in_cooled_section": True,
                                   "describes": "gas layer (0.5 r_f), cover glass, lid gas gap, window, outside natural convection / radiation to 22 C",
                                   "why": "the physical top path with the cover touching the capillary (limiting case)"},
        "c_stack_cover_gap": {"q": q_c_gap, "exists_in_cooled_section": True,
                              "describes": f"as above with the adopted {cover_gap_um:.0f} um nominal cover clearance added in series (N2)",
                              "why": "the path of the assembled Rev A geometry; uses ASSUMED outside coefficient, shell / window conductivities and the 0.5 mm frame-to-lid gap"},
        "d_none": {"q": 0.0, "exists_in_cooled_section": False, "describes": "all surfaces at rail temperature",
                   "why": "not physical: the cover and window are connected to a 22 C room; kept only as the hydrate-heat-only lower bound"},
    }


def q_ext_range(p, t_fluid_k=277.7):
    g = gain_models(p, t_fluid_k)
    return g["c_stack_cover_gap"]["q"], g["c_stack_cover_touching"]["q"], g["a_exposed_halfcylinder_h10"]["q"]


def fin_length_mm(p, r_total):
    """sqrt(kA R') of the silica tube: axial conduction length scale (mm)."""
    geo = ft.geometry(p)
    ka = 1.4 * math.pi * (geo["r_si"] ** 2 - geo["r_i"] ** 2) + 0.6 * math.pi * geo["r_i"] ** 2
    return math.sqrt(ka * r_total) * 1e3


def r_total(p, strategy="flat", delta0_m=2e-6):
    return ft.r_water(ft.geometry(p)) + 1.0 / cs.conductance(p, strategy, delta0_m)


def fluid_profile(p, q_ul_min, t_in_k, t_rail_k, q_ext_w_m, q_hyd_w_m=0.0, strategy="flat", delta0_m=2e-6, length_mm=None, n=400, rail_dT_x=None):
    """Steady axial fluid temperature T(x) (exponential integrator of the balance above). rail_dT_x: optional callable x[m] -> rail temperature minus setpoint [K]."""
    length = (p.cooled_length if length_mm is None else length_mm) * 1e-3
    rt = r_total(p, strategy, delta0_m)
    lth = RHO_W * CP_W * q_ul_min * 1e-9 / 60.0 * rt
    x = np.linspace(0.0, length, n)
    t = np.empty(n)
    t[0] = t_in_k
    for i in range(n - 1):
        tr = t_rail_k + (rail_dT_x(0.5 * (x[i] + x[i + 1])) if rail_dT_x else 0.0)
        t_ss = tr + (q_ext_w_m + q_hyd_w_m) * rt
        t[i + 1] = t_ss + (t[i] - t_ss) * math.exp(-(x[i + 1] - x[i]) / lth) if lth > 0 else t_ss
    return x, t, {"L_th_mm": lth * 1e3, "R_total": rt, "offset_far_K": (q_ext_w_m + q_hyd_w_m) * rt}


def entrance_length_to_tolerance_mm(p, q_ul_min, t_in_minus_rail_k, tol_k=0.05, strategy="flat", delta0_m=2e-6, offset_k=0.0):
    """Distance over which the inlet excess (T_in - T_rail - offset) decays below tol_k: x = L_th ln(excess / tol)."""
    rt = r_total(p, strategy, delta0_m)
    lth = RHO_W * CP_W * q_ul_min * 1e-9 / 60.0 * rt
    ex = t_in_minus_rail_k - offset_k
    return 0.0 if ex <= tol_k else lth * math.log(ex / tol_k) * 1e3


# ------------------------------------------------------------------------------------------------ transient
C_COLD_J_K = 20.0                                         # ASSUMED lumped cold mass (rail 9.9 + frame / cover + carriers / sensors), as in the TEC study


def fluid_time_constant_s(p, strategy="flat", delta0_m=2e-6):
    """Fluid-to-rail thermal time constant: rho cp pi r_i^2 R' (s): the fluid follows the rail almost instantly; the rail / cold mass governs the transient."""
    geo = ft.geometry(p)
    return RHO_W * CP_W * math.pi * geo["r_i"] ** 2 * r_total(p, strategy, delta0_m)


def cooldown_s(module: str, n: int, t_target_k: float, load_w_at_target: float, t_cool_c=20.0, dt=0.5):
    """Cool-down of the lumped cold mass from ambient with the modules at I_max (extracted-curve model); the load falls linearly to zero at ambient. None if the modules cannot reach it."""
    m = tcv.Module(module)
    imax = m.rating["imax"]
    th_c = t_cool_c + 3.0
    t, tk = 0.0, T_AMB
    while tk > t_target_k + 0.05 and t < 7200:
        dT = th_c + 273.15 - tk
        q = n * (m.q_model(imax, max(dT, 0.0), th_c) or 0.0)
        load = load_w_at_target * (T_AMB - tk) / (T_AMB - t_target_k)
        net = q - load
        if net <= 0:
            return None
        tk -= net / C_COLD_J_K * dt
        t += dt
    return t


def hydrate_heat_w_per_m(n_ch4_umol_s, conversion=1.0, l_cooled_m=0.05):
    """Crystallisation heat if a fraction `conversion` of the methane flux forms sI hydrate: n x dH(per mol CH4) / L (W/m). dH = 436.5 kJ/kg x 119.6 g/mol = 52.2 kJ/mol (SOURCED via Chen et al. ESI)."""
    dh = 436.5e3 * (0.016043 + 5.75 * 0.01801528)
    return conversion * n_ch4_umol_s * 1e-6 * dh / l_cooled_m


# ------------------------------------------------------------------------------------------------ calibration references
def ice_melting_point_c(p_bar):
    """IAPWS-95 melting line (CoolProp) of ice Ih: SOURCED property data. Dependence on pressure ~ -0.0073 K/bar."""
    s = CP.AbstractState("HEOS", "Water")
    return s.melting_line(CP.iT, CP.iP, p_bar * 1e5) - 273.15


def calibration_references(p_bar=50.0):
    """Candidate fixed-point references (each locates the fluid temperature at ONE place / condition; none proves that the flowing capillary is isothermal)."""
    return [
        {"reference": "ice Ih melting point (static water, p known)", "value_C": ice_melting_point_c(p_bar), "basis": "SOURCED: IAPWS-95 melting line (CoolProp)",
         "limits": "static water only; pressure error x -0.0073 K/bar; supercooling on freezing (use the MELTING plateau); local, not axial; ice must not be a hydrate former"},
        {"reference": "methane hydrate dissociation (heating ramp at known p)", "value_C": None, "basis": "SOURCED measurements (Boettger 2016, Chen 2017) / MODELLED P2F curve (RMS 0.18 K)",
         "limits": "equilibrium curve uncertainty ~0.1-0.2 K; kinetics and heat of dissociation shift the observed point; local to where the last crystal sits"},
        {"reference": "position-resolved dissociation front (slow rail ramp)", "value_C": None, "basis": "MEASUREMENT (to be developed)",
         "limits": "gives the axial pattern of (T_fluid - T_rail) RELATIVE to one reference point; absolute offset still needs the references above"},
        {"reference": "independent temperature probe on a dummy capillary (micro-thermocouple / fibre sensor inside a water-filled bore at the same groove contact)", "value_C": None, "basis": "ASSUMED technique (not verified)",
         "limits": "probe intrusion changes the thermal path; needs a separate cartridge; only a cross-check"},
    ]
