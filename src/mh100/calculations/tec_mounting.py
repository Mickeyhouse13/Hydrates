"""Mechanical basis for the TEC / hot-side stack: module layout on the rail, preload, load path, rail bow, spring / fastener loads, thermal expansion, cold-plate channel
requirements and lead / sensor requirements. No TEC is selected; the shortlist is the Same Sky CP50141 / CP35147 / CP20151 (15 x 15 mm, curves extracted in the previous milestone).

Quantities marked ASSUMED are placeholders until the manufacturer, supplier or a measurement replaces them. The compression of 1 MPa is read from the datasheet page 2 with an
ambiguous column (see tec_curves.COMPRESSION_MPA): it must be confirmed with Same Sky before any spring is sized.
"""
from __future__ import annotations

import math

from . import tec_curves as tcv

E_CU = 117e9
MODULE_MM = 15.0
PITCH_CLEARANCE_MM = 0.6            # 15 +/- 0.3 mm body tolerance: modules cannot abut; pitch = 15 + tolerance + 0.3 mm assembly clearance (ASSUMED)
THICK_TOL_MM = 0.1                  # datasheet thickness tolerance
E_MODULE_GPA = 40.0                 # effective axial modulus of a module (ASSUMED, ceramic/BiTe stack): only used to show that it is far stiffer than any spring
K_AL, K_CU, K_SS, K_TI, K_PEEK = 167.0, 390.0, 15.0, 6.7, 0.25
CP_W, RHO_W, MU_W, K_W = 4180.0, 998.0, 1.0e-3, 0.6


def layout(n, rail_length_mm=60.0, pitch_mm=None):
    pitch = (MODULE_MM + PITCH_CLEARANCE_MM) if pitch_mm is None else pitch_mm
    span = MODULE_MM + (n - 1) * pitch
    xs = [(i - (n - 1) / 2) * pitch for i in range(n)]
    return {"n": n, "pitch_mm": pitch, "span_mm": span, "x_centres_mm": xs, "fits_rail": span <= rail_length_mm, "margin_to_rail_mm": rail_length_mm - span,
            "cooled_length_coverage_mm": min(span, 50.0)}


def preload(module="CP50141", rail_width_mm=12.0, mpa=None):
    mpa = tcv.COMPRESSION_MPA if mpa is None else mpa
    a_hot = MODULE_MM * MODULE_MM
    a_cold = MODULE_MM * min(rail_width_mm, MODULE_MM)             # the 12 mm rail covers only 12 x 15 mm of the cold face
    return {"F_hot_N": mpa * a_hot, "F_cold_footprint_N": mpa * a_cold, "cold_overhang_each_side_mm": (MODULE_MM - rail_width_mm) / 2,
            "pressure_on_cold_footprint_MPa_at_Fhot": mpa * a_hot / a_cold}


def rail_bow_um(n_modules, force_per_module_n, rail_length_mm=60.0, rail_width_mm=12.0, rail_thickness_mm=4.0, pitch_mm=None, support="ends"):
    """Mid-span deflection of the copper rail under the module preload.
    support = 'ends': the cartridge carriers react the load at the rail ends (simply supported span L): the load is a uniform pressure over the module span a,
               delta = w a (8 L^3 - 4 L a^2 + a^3) / (384 E I), w = F_total / a   (beam theory; upper bound for a clamped end).
    support = 'bridge': the reaction acts on the rail top directly opposite the modules (closed force loop through the rail thickness): bending ~ 0; only local compression."""
    lay = layout(n_modules, rail_length_mm, pitch_mm)
    a = lay["span_mm"] * 1e-3
    big_l = rail_length_mm * 1e-3
    f_tot = n_modules * force_per_module_n
    if support == "bridge":
        strain = (f_tot / (n_modules * MODULE_MM * min(rail_width_mm, MODULE_MM) * 1e-6)) / E_CU
        return strain * rail_thickness_mm * 1e3                       # um of through-thickness compression (0.03 um)
    i = rail_width_mm * 1e-3 * (rail_thickness_mm * 1e-3) ** 3 / 12.0
    w = f_tot / a
    return w * a * (8 * big_l**3 - 4 * big_l * a**2 + a**3) / (384 * E_CU * i) * 1e6


def thickness_mismatch(force_per_module_n, spring_rate_n_per_mm):
    """A rigid rail and a rigid hot plate on n modules whose thickness differs by 0.1 mm: only compliance in the load path shares the load.
    Module axial stiffness k_m = E A / t (very high), so the thickest module takes the load until the springs yield 0.1 mm."""
    k_m = E_MODULE_GPA * 1e9 * (MODULE_MM * 1e-3) ** 2 / 4e-3 * 1e-3        # N/mm
    dF = spring_rate_n_per_mm * THICK_TOL_MM                                 # force change over the mismatch for a spring in each module path
    return {"k_module_N_per_mm": k_m, "dF_N": dF, "dF_fraction": dF / force_per_module_n, "max_rate_for_20pct_N_per_mm": 0.2 * force_per_module_n / THICK_TOL_MM,
            "min_preload_deflection_mm": force_per_module_n / (0.2 * force_per_module_n / THICK_TOL_MM)}


def screw_heat_leak_w(material, dt_k, length_mm, d_mm=3.0):
    """Conduction through one M3 hold-down screw bridging the cold stack and the base (thermal-bridge check): k A dT / L; A = tensile stress area 5.03 mm^2."""
    k = {"stainless": K_SS, "titanium": K_TI, "peek": K_PEEK}[material]
    return k * 5.03e-6 * dt_k / (length_mm * 1e-3)


def screw_load(f_total_n, n_screws=2, material="stainless"):
    """Tension per screw against the tensile capacity (A2-70 proof ~450 MPa; Ti-6Al-4V ~800 MPa; PEEK ~90 MPa with creep, ASSUMED values)."""
    proof = {"stainless": 450e6, "titanium": 800e6, "peek": 90e6}[material]
    t = f_total_n / n_screws
    return {"tension_N": t, "capacity_N": proof * 5.03e-6, "utilisation": t / (proof * 5.03e-6)}


def thermal_expansion(n_modules, delta_t_rail_k=17.0, delta_t_plate_k=2.0, pitch_mm=None, alpha_rail=16.5e-6, alpha_plate=23e-6):
    """Relative in-plane displacement between the cold-side (rail) and hot-side (plate) faces at the outermost module centre [um] and the resulting shear strain over the module."""
    lay = layout(n_modules, pitch_mm=pitch_mm)
    x = max(abs(v) for v in lay["x_centres_mm"])
    d = abs(alpha_rail * (-delta_t_rail_k) - alpha_plate * (-delta_t_plate_k)) * x * 1e3
    return {"outer_module_offset_mm": x, "relative_shift_um": d, "shear_strain": d * 1e-3 / 4.0}


def coldplate_channel(q_hot_w, d_h_mm=2.0, path_length_mm=140.0, dt_cool_k=1.0):
    """Square serpentine channel: coolant flow for a given coolant rise, laminar h (Nu = 3.6 constant flux), wall-to-coolant resistance, pressure drop (f Re = 56.9)."""
    q = q_hot_w / (RHO_W * CP_W * dt_cool_k)                                  # m3/s
    a = (d_h_mm * 1e-3) ** 2
    v = q / a
    re = RHO_W * v * d_h_mm * 1e-3 / MU_W
    h = 3.6 * K_W / (d_h_mm * 1e-3)
    area = 4 * d_h_mm * 1e-3 * path_length_mm * 1e-3
    dp = (56.9 / re) * (path_length_mm / d_h_mm) * RHO_W * v**2 / 2
    return {"flow_ml_min": q * 6e7, "velocity_m_s": v, "Re": re, "h_W_m2K": h, "R_wall_coolant_K_W": 1.0 / (h * area), "dp_Pa": dp, "d_h_mm": d_h_mm, "path_mm": path_length_mm}


def lead_requirements(i_a, awg=20):
    """Copper lead drop and conduction for the module current (hot-side attachment: the leads leave at the hot-face temperature)."""
    d = {20: 0.812e-3, 22: 0.644e-3}[awg]
    a = math.pi * d**2 / 4
    r_per_m = 1.72e-8 / a
    return {"area_mm2": a * 1e6, "R_ohm_per_m": r_per_m, "drop_V_per_m": i_a * r_per_m, "ampacity_ok": i_a < 3.0}


def bridge_deflection_um(f_total_n, thickness_mm, width_mm=24.0, span_mm=80.0, e_pa=70e9):
    """Central deflection of a clamp bridge (simply supported, central load) carrying the total preload; the CAD retaining frame is 1.4 mm thick and cannot do this."""
    i = width_mm * 1e-3 * (thickness_mm * 1e-3) ** 3 / 12.0
    return f_total_n * (span_mm * 1e-3) ** 3 / (48 * e_pa * i) * 1e6


def bridge_thickness_for_mm(f_total_n, max_um, width_mm=24.0, span_mm=80.0, e_pa=70e9):
    i = f_total_n * (span_mm * 1e-3) ** 3 / (48 * e_pa * max_um * 1e-6)
    return (12.0 * i / (width_mm * 1e-3)) ** (1.0 / 3.0) * 1e3
