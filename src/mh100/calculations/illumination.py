"""Transmitted-light (condenser below the stack) design options versus the continuous dry-contact rail.

Light must reach the capillary from below through the whole stack (rail, TEC layer, hot-side plate, base). The condenser cone converges on the
capillary, so the opening needed at depth d below the capillary axis is  w(d) = w_field + 2 d tan(asin(NA_c)).  The condenser NA, its working
distance and the field size are UNKNOWN (installed hardware not identified): they are parameters; a condenser NA that matches the objective
(10x: 0.25; 50x: 0.65) is the upper requirement, a stopped-down condenser the lower. Nothing here edits the CAD: no slot is cut through the TEC or
hot-side plate until a thermal architecture for it is confirmed.

Options:
  O0 continuous dry-contact rail (baseline, opaque): no transmitted light.
  O1 slotted rail + split TEC/cold plate: the capillary rests across the slot edges (two contact lines), TEC modules either side of a gap.
  O2 optical rail insert: a sapphire (or fused-silica) strip in the rail under the capillary, copper lands either side, TEC split as O1.
  O3 slotted rail only, TEC unchanged: light stops at the TEC (shows why a rail slot alone is useless).
"""
from __future__ import annotations

import math

from . import thermal_network as tn
from . import isolation_supports as iso

K_SAPPHIRE = 32.0        # W/m.K near room temperature, c-axis order of magnitude (ASSUMED; grade/orientation to verify)
K_FUSED_SILICA = 1.4


def aperture_width_mm(depth_mm, na_condenser, w_field_mm=0.0):
    """Opening needed at depth d for the full cone (field width at the capillary ~0: only the strip of the capillary seen through the ledge is lit;
    a wider illuminated field would add w_field)."""
    return w_field_mm + 2 * depth_mm * math.tan(math.asin(na_condenser))


def max_na_through(width_mm, depth_mm):
    """Largest condenser NA whose cone fits an opening of `width_mm` at depth d (field ~0)."""
    return math.sin(math.atan(width_mm / (2 * depth_mm)))


def stack_depths_mm(p):
    """Depth below the capillary axis of each stack layer's underside [mm]."""
    z0 = 0.0
    return {"rail": z0 - p.z_rail_bottom, "tec": z0 - p.z_tec_bottom, "hot_side_plate": z0 - p.z_heat_bottom, "base": z0 - p.z_base_bottom}


def contact_offset(p, arc_deg, gap_um=50.0):
    """Fluid-to-rail offset [K] for a dry contact over `arc_deg` (50 um N2 film, k_N2), ambient gain + hydrate heat (3.89 mW over 50 mm).
    Returns (offset K, R_total K.m/W, load W/m)."""
    geo = {"r_i": p.capillary_id / 2 * 1e-3, "r_si": p.silica_od / 2 * 1e-3, "r_f": p.finished_od / 2 * 1e-3}
    a = tn.Assumptions(contact_arc_deg=arc_deg, gap=gap_um * 1e-6)
    r = tn.fluid_rail_offset(geo, a, 277.7, hydrate_power_w=3.89e-3)
    return r["dT_total_K"], r["R_total"], r["q_amb_W_m"] + r["q_hyd_W_m"]


def options(p, na_condenser=0.25, slot_mm=0.30, strip_mm=2.0, sapphire_t_mm=1.0, tec_gap_mm=None):
    """Quantified comparison rows. Heat-transfer numbers use the same dry-contact network as the Phase 4 offset model."""
    d = stack_depths_mm(p)
    need = {k: aperture_width_mm(v, na_condenser) for k, v in d.items()}
    tec_gap = tec_gap_mm if tec_gap_mm is not None else need["tec"]
    off0, r0, q_load = contact_offset(p, 60.0)
    rows = []
    rows.append({"option": "O0 continuous dry-contact rail", "optical_access": "none (opaque stack)", "aperture_needed_at_tec_mm": None,
                 "contact_arc_deg": 60.0, "fluid_offset_K": off0, "tec_area_fraction": 1.0,
                 "rail_width_split": "none", "note": "baseline; reflected illumination only"})
    # O1: two contact lines at the slot edges; ~15 deg arc each (ASSUMED) -> 30 deg total
    off1, _, _ = contact_offset(p, 30.0)
    rows.append({"option": f"O1 {slot_mm:.2f} mm ledge slot (undercut/flared below) + split TEC (gap {tec_gap:.1f} mm)", "optical_access": f"yes: the ledge must be <= the capillary OD to carry it (limits NA to {max_na_through(slot_mm, -p.z_groove_bottom):.2f}); the flare must reach {need['rail']:.1f} mm at the rail underside and the TEC gap {need['tec']:.1f} mm",
                 "aperture_needed_at_tec_mm": need["tec"], "contact_arc_deg": 30.0, "fluid_offset_K": off1,
                 "tec_area_fraction": max(0.0, 1.0 - tec_gap / (p.tec_size[1])),
                 "rail_width_split": f"two strips {(p.rail_width - slot_mm) / 2:.2f} mm",
                 "note": "contact area halves; strips cooled by separate modules (inter-strip temperature difference possible)"})
    # O2: sapphire strip, full 60 deg contact on the sapphire, lateral conduction into copper lands
    t = sapphire_t_mm * 1e-3
    w_half = strip_mm / 2 * 1e-3
    r_sap_lat = w_half / (K_SAPPHIRE * t)                    # K.m/W per unit length, one side
    r_sap = r_sap_lat / 2                                     # both sides in parallel
    off2 = off0 + q_load * r_sap
    rows.append({"option": f"O2 sapphire optical insert ({strip_mm:.0f} mm strip, {sapphire_t_mm:.1f} mm thick) + split TEC", "optical_access": f"yes (strip >= {need['rail']:.1f} mm at the rail; sapphire n~1.77 adds aberration)",
                 "aperture_needed_at_tec_mm": need["tec"], "contact_arc_deg": 60.0, "fluid_offset_K": off2,
                 "tec_area_fraction": max(0.0, 1.0 - tec_gap / (p.tec_size[1])),
                 "rail_width_split": f"copper lands + {strip_mm:.0f} mm sapphire", "note": f"added sapphire lateral resistance {r_sap:.4f} K.m/W (k {K_SAPPHIRE} ASSUMED); joining sapphire to copper (braze/epoxy) is a design item"})
    rows.append({"option": f"O3 {slot_mm:.2f} mm rail slot only (TEC unchanged)", "optical_access": "none: light stops at the TEC layer", "aperture_needed_at_tec_mm": need["tec"],
                 "contact_arc_deg": 30.0, "fluid_offset_K": off1, "tec_area_fraction": 1.0, "rail_width_split": f"two strips {(p.rail_width - slot_mm) / 2:.2f} mm",
                 "note": "pays the contact penalty and gains nothing"})
    return rows, need


def split_tec_effects(p, tec_gap_mm, dT=17.0, k_air=iso.K_AIR, length_mm=30.0):
    """Air bridging the TEC gap (rail cold, base side warm): extra cold-node gas conduction [W], and the TEC active-area fraction lost."""
    area = tec_gap_mm * 1e-3 * length_mm * 1e-3
    thick = (p.z_rail_bottom - p.z_heat_bottom) * 1e-3
    return {"gap_gas_W": k_air * area / thick * dT, "tec_area_lost_fraction": tec_gap_mm / p.tec_size[1]}
