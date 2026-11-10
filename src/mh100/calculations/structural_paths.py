"""Inventory of EVERY structural conduction path between the cooled assembly and warm structures, and the cover-configuration comparison.

Architecture (decision): ONE support system - the PEEK spacer set under the cooled cartridge/stack - isolates the cooled assembly from BOTH
the warm structural base and the warm optical/enclosure frame. The warm enclosure shell/lid mounts to the base independently; the
microscope is independently mounted and is never carried by the cooled stack; the capillary-to-rail contact is deliberately NOT insulated.
All k, geometry and lead sizes are ASSUMED where flagged. Nothing is assumed to be negligible without a number.
"""
from __future__ import annotations

import math

from . import isolation_supports as iso
from . import enclosure_thermal as et
from . import thermal_network as tn
from mh100.cad.parameters import Params

AIR = iso.K_AIR


def inventory(p: Params, s: iso.Supports | None = None, dT=17.0, a: et.EnclosureAssumptions | None = None):
    """List of dicts: path, mechanism, G [W/K], Q [W] at dT, basis. dT = structure(22 C) - cold assembly."""
    s = s or iso.Supports()
    a = a or et.EnclosureAssumptions()
    ar = et.areas_from(p)
    T_cold = a.t_amb - dT
    k_g = et.n2_props(0.5 * (a.t_amb + T_cold))["k"]
    h_out = et.h_outside(a.t_amb - 5.0, a)
    rows = []

    def add(name, mech, g, basis):
        rows.append({"path": name, "mechanism": mech, "G_W_per_K": g, "Q_W": g * dT, "basis": basis})

    add("PEEK spacers (the single support system)", "conduction", iso.g_spacers(s), f"{s.n} x {s.a*1e3:.0f}x{s.b*1e3:.0f}x{s.length*1e3:.0f} mm, k {s.k}")
    add("support fasteners", "conduction", iso.g_fasteners(s), f"{s.n_fasteners} x {s.fastener_material}, A {s.fastener_area*1e6:.1f} mm2 (ASSUMED)")
    add("gas gap under the stack footprint", "conduction", iso.g_gas_gap(s), f"{s.gap_fill}, {s.footprint_area*1e4:.0f} cm2, {s.length*1e3:.0f} mm")
    add("radiation under the stack", "radiation", iso.g_radiation(s), f"eps_eff {s.eps_eff} (ASSUMED)")
    w_pt = iso.wiring_conductance(12, 0.127e-3, 0.1)
    w_tec = iso.wiring_conductance(2, 0.64e-3, 0.1)
    add("PT100 leads (3 sensors x 4 leads)", "conduction", w_pt, "AWG36 Cu, 100 mm (ASSUMED)")
    add("TEC power leads (2)", "none (hot side)", 0.0, f"attach to the HOT side of the TEC, not a cold-node path ({w_tec*1e3:.1f} mW/K of copper would matter only if they attached cold); their Joule heat adds to the hot node (hot_side.py)")
    add("capillary silica + water to warm posts/fittings", "conduction", 2 * iso.capillary_conductance(p.silica_od * 1e-3, p.capillary_id * 1e-3, 0.022), "two sides, 22 mm each (post to rail end)")
    g_ft = ar.frame_top / (ar.gap_frame_lid / k_g + a.t_lid / a.k_wall + 1.0 / h_out) * a.frame_cold_fraction
    add("cold frame top -> warm lid (gas gap)", "conduction", g_ft, f"{ar.gap_frame_lid*1e3:.2f} mm N2 gap, polymer lid, outside film")
    g_cv = ar.cover_open / (ar.gap_cover_lid / k_g + p.enclosure_window_glass * 1e-3 / et.K_GLASS + 1.0 / h_out)
    add("cold cover -> lid window (gas gap)", "conduction", g_cv, f"{ar.gap_cover_lid*1e3:.2f} mm N2 gap, glass window")
    t_ins = p.insulation_thickness * 1e-3
    h_i = et.h_natural_vertical(0.01, 0.5 * dT, a.t_amb - 0.25 * dT)
    add("ArmaFlex lateral insulation", "conduction", ar.insulated_inner / (t_ins / a.insulation_k + 1.0 / h_i), f"{p.insulation_thickness:.0f} mm, k {a.insulation_k}")
    h_c = et.h_natural_vertical(ar.char_len_frame, 0.5 * dT, a.t_amb - 0.25 * dT)
    add("frame edges to enclosure gas", "convection", ar.frame_sides * h_c * a.frame_cold_fraction, "natural convection (Churchill-Chu)")
    for nm, why in (("lid window gasket/seal", "no solid contact to the cold frame in this concept; seal NOT designed (leak path, not a modelled conduction path)"),
                    ("purge inlet/outlet fittings", "mounted on the warm shell; no path to the cold stack; purge enthalpy is a separate term"),
                    ("feed/outlet tubing and fittings", "reach the cold rail only through the capillary (silica) listed above"),
                    ("microscope/objective", "independently mounted; not in contact; radiation to the objective not modelled")):
        add(nm, "none modelled", 0.0, why)
    return rows


def cover_configs(p: Params, t_fluid=277.7, hydrate_w=3.89e-3, l_cooled=0.05):
    """A: cover + frame on the cooled assembly (cold). B: warm frame, cold cover held by a clip on the rail. C: warm cover above the capillary.
    Returns rows with the frame/cover-related cooling load, the capillary heat gain and the dry-contact fluid offset (arc 60 deg, 50 um film)."""
    a = et.EnclosureAssumptions()
    ar = et.areas_from(p)
    T_amb = a.t_amb
    T_cold = t_fluid
    dT = T_amb - T_cold
    k_g = et.n2_props(0.5 * (T_amb + T_cold))["k"]
    base = et.cold_load(T_cold, 0.2, p, a)
    r_f = p.finished_od / 2 * 1e-3
    geo = {"r_i": p.capillary_id / 2 * 1e-3, "r_si": p.silica_od / 2 * 1e-3, "r_f": r_f}
    r_tot = tn.fluid_rail_offset(geo, tn.Assumptions(), T_cold)["R_total"]
    rows = []

    def offset(q_cap):
        return (q_cap + hydrate_w / l_cooled) * r_tot

    # A: current concept
    q_cap_A = et.capillary_gain_per_length(T_cold, p, a)
    rows.append({"config": "A cold cover + cold frame (cooled with the assembly)", "frame_cover_load_W": base["Q_frame_top_W"] + base["Q_frame_sides_W"] + base["Q_cover_W"],
                 "capillary_gain_W_per_m": q_cap_A, "fluid_offset_K": offset(q_cap_A),
                 "note": "frame and cover at rail temperature; warm lid separated by gas gaps; no solid bridge to warm structure"})
    # B: warm frame facing the cold rail across a gap; cold cover on a clip
    a_overlap = (p.rail_length * (p.rail_width - p.frame_opening_width)) * 1e-6 if p.rail_width > p.frame_opening_width else p.rail_length * 2e-3 * 1e-3
    a_overlap = max(a_overlap, 2 * p.rail_length * 2e-3 * 1e-3)          # at least 2 mm strips
    rows_B = []
    for g in (0.3, 0.45):
        g_gap = k_g * a_overlap / (g * 1e-3)
        q_B = g_gap * dT + base["Q_cover_W"]
        rows.append({"config": f"B warm frame, cold cover on a clip (frame-rail gap {g} mm, overlap {a_overlap*1e4:.1f} cm2)", "frame_cover_load_W": q_B,
                     "capillary_gain_W_per_m": q_cap_A, "fluid_offset_K": offset(q_cap_A),
                     "note": "removes frame edge/top exposure but adds the frame-rail gas bridge; the cover needs a clip that bears on cold metal; stack budget limits the gap"})
    # C: warm cover directly above the capillary
    for g in (0.1, 0.5, 1.0, 3.0):
        q_C = 2 * r_f * k_g / (g * 1e-3) * dT
        rows.append({"config": f"C warm cover {g} mm above the capillary", "frame_cover_load_W": base["Q_cover_W"],
                     "capillary_gain_W_per_m": q_C, "fluid_offset_K": offset(q_C),
                     "note": "warm glass heats the capillary top across the gas gap (dry contact then fixes the offset); frame loads removed"})
    return rows
