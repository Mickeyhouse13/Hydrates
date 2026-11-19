"""MH-100 Rev B custom thermal-stage calculations (ECR §2; CAP500 removed).

Thermal design of the custom heating/cooling stage built around the KIMBLE 34500-99 glass capillary
(OD 2.05 mm ref, wall 0.20 mm borosilicate). Reuses the repo's own, sourced primitives rather than a
parallel model: ``tec_model`` (TEC couple model with datasheet-sourced modules) and
``thermal_network`` (wall/contact resistance, cooling load, cooldown). Covers:

  * glass-wall conduction resistance (the key change vs the thin coated silica);
  * rail→fluid temperature offset through the glass wall + contact;
  * cold-side cooling load to hold the target;
  * TEC operating point (sourced module), temperature uniformity, contact-resistance sensitivity,
    transient cooldown;
  * **HOT-SIDE HEAT REJECTION, explicitly** — Qh = Qc + P_elec from the TEC, and the heat-sink
    thermal resistance required to reject it at ambient, with a passive/forced-air/liquid verdict.

Every output separates VERIFIED component specs (TEC datasheet ratings; borosilicate k from
literature) from ASSUMED properties (contact resistance, ambient, coolant temperature, stage areas),
as ECR §2 requires. Nothing is pressure-qualified; nonhazardous nonpressurized testing only (ECR §7).
"""
from __future__ import annotations

import math

from . import thermal_network as tn
from . import tec_model as tm

# Verified / literature constants
K_BOROSILICATE_W_MK = 1.14   # borosilicate 3.3 thermal conductivity (literature, ~1.1–1.2 W/m·K)
CU_K = 390.0                 # copper rail

# Default (ASSUMED) stage + environment properties — overridable
DEFAULTS = dict(
    od_mm=2.05, id_mm=1.65, wall_mm=0.20,          # glass (K1 midpoints)
    cooled_length_mm=50.0,
    t_fluid_target_C=5.0, t_ambient_C=22.0, t_coolant_C=25.0,
    contact_wrap_frac=0.33,                        # groove contact arc (ASSUMED)
    contact_gap_um=20.0, k_fill_W_mK=0.3,          # contact fill (ASSUMED)
    h_amb_W_m2K=8.0,                               # natural convection (ASSUMED)
    hydrate_W=0.004,                               # upper-bound exothermic load (small)
    exposed_cold_area_cm2=6.0, ins_area_cm2=20.0,  # stage areas (ASSUMED)
    ins_thickness_mm=5.0, k_ins_W_mK=0.03,         # closed-cell insulation (ASSUMED)
    tec_module="Tark Thermal CP14-127-06-L1-W4.5 (56760-505)", n_modules=1,
    r_if_cold=0.10, r_plate_to_coolant=0.25, r_if_hot=0.10,   # interface resistances (ASSUMED)
    cold_mass_g=15.0, cp_J_gK=0.9,                 # rail+cartridge lumped mass (ASSUMED)
)


def _module(name: str) -> tm.Module:
    for m in tm.PHASE7_CANDIDATES + tm.CANDIDATES:
        if m.name == name:
            return m
    raise ValueError(f"unknown TEC module {name!r}")


def glass_wall_resistance(od_mm: float, id_mm: float, wrap_frac: float) -> float:
    """Cylindrical conduction resistance of the glass wall over a contact wrap [K·m/W per unit length]."""
    r_i, r_o = id_mm / 2e3, od_mm / 2e3
    return math.log(r_o / r_i) / (2 * math.pi * K_BOROSILICATE_W_MK * wrap_frac)


def stage_thermal(**over) -> dict:
    """Full custom-stage thermal result. Keyword overrides replace DEFAULTS."""
    c = {**DEFAULTS, **over}
    L = c["cooled_length_mm"] / 1e3
    t_fluid = c["t_fluid_target_C"]
    t_amb = c["t_ambient_C"]

    # --- glass wall + contact resistance, rail→fluid offset ---
    r_wall = glass_wall_resistance(c["od_mm"], c["id_mm"], c["contact_wrap_frac"])
    r_contact = tn.r_contact(c["od_mm"] / 2e3, c["contact_wrap_frac"] * 360.0,
                             c["contact_gap_um"] / 1e6, c["k_fill_W_mK"])
    r_total_per_m = r_wall + r_contact
    q_amb_per_m = c["h_amb_W_m2K"] * math.pi * (c["od_mm"] / 1e3) * (t_amb - t_fluid)
    q_hyd_per_m = c["hydrate_W"] / L
    dT_offset = (q_amb_per_m + q_hyd_per_m) * r_total_per_m   # fluid warmer than rail by this
    t_rail_C = t_fluid - dT_offset
    t_rail_K = t_rail_C + 273.15

    # --- cold-side cooling load ---
    load = tn.cooling_load(
        exposed_cold_area_m2=c["exposed_cold_area_cm2"] / 1e4, h_amb=c["h_amb_W_m2K"],
        d_t=(t_amb - t_rail_C), ins_area_m2=c["ins_area_cm2"] / 1e4,
        ins_thickness_m=c["ins_thickness_mm"] / 1e3, k_ins=c["k_ins_W_mK"], hydrate_w=c["hydrate_W"])
    q_cold = load["total_W"]

    # --- TEC operating point (sourced module) ---
    m = _module(c["tec_module"])
    op = tm.operating_point(m, c["n_modules"], q_cold, t_rail_K, c["t_coolant_C"] + 273.15,
                            r_if_cold=c["r_if_cold"], r_plate_to_coolant=c["r_plate_to_coolant"], r_if_hot=c["r_if_hot"])

    # --- HOT-SIDE HEAT REJECTION (ECR explicit priority) ---
    hot = {"note": "TEC infeasible at this operating point — resize module/coolant", "feasible": False}
    if op.get("feasible"):
        qh = op["Qh_W"]
        # To hold the coolant/sink at t_coolant above ambient while rejecting Qh, the sink-to-ambient
        # resistance must satisfy: R_sink <= (t_coolant - t_amb)/Qh.
        r_sink_required = (c["t_coolant_C"] - t_amb) / qh if qh > 0 else float("inf")
        if r_sink_required <= 0:
            verdict = "INFEASIBLE passively: coolant set-point is at/below ambient — needs active chilling below ambient"
        elif r_sink_required >= 2.0:
            verdict = "passive natural-convection heatsink sufficient (R_sink target is loose)"
        elif r_sink_required >= 0.3:
            verdict = "forced-air heatsink (fan) required"
        else:
            verdict = "liquid cooling required (R_sink target is very low)"
        hot = {
            "feasible": True, "Qh_W": round(qh, 3), "P_elec_W": round(op["P_el_W"], 3),
            "Qc_W": round(q_cold, 4), "COP": round(op["COP"], 3),
            "required_sink_resistance_K_per_W": round(r_sink_required, 3),
            "verdict": verdict,
            "basis": "Qh = Qc + P_elec from tec_model.operating_point; R_sink = (t_coolant - t_amb)/Qh",
        }

    # --- uniformity, contact sensitivity, transient ---
    axial_dT = tn.rail_axial_gradient(q_amb_per_m + q_hyd_per_m, L, k=CU_K)
    # contact-resistance sensitivity: +/-50% on the contact gap
    dT_offset_hi = (q_amb_per_m + q_hyd_per_m) * (r_wall + 1.5 * r_contact)
    dT_offset_lo = (q_amb_per_m + q_hyd_per_m) * (r_wall + 0.5 * r_contact)
    c_J_per_K = c["cold_mass_g"] * c["cp_J_gK"]   # g * J/(g·K) = J/K
    try:
        cooldown_s = tn.lumped_cooldown_time(c_J_per_K, (t_amb - t_rail_C), max(q_cold, 1e-6))
    except Exception:
        cooldown_s = None

    return {
        "inputs_assumed_vs_verified": {
            "VERIFIED": {"tec_module_ratings": m.source, "k_borosilicate_W_mK": K_BOROSILICATE_W_MK},
            "ASSUMED": {"contact_resistance": "wrap/gap/fill", "ambient_C": t_amb, "coolant_C": c["t_coolant_C"],
                        "stage_areas_cm2": [c["exposed_cold_area_cm2"], c["ins_area_cm2"]],
                        "interface_resistances_K_W": [c["r_if_cold"], c["r_plate_to_coolant"], c["r_if_hot"]]},
        },
        "glass_wall": {"R_wall_K_m_W": round(r_wall, 4), "R_contact_K_m_W": round(r_contact, 4),
                       "rail_to_fluid_offset_K": round(dT_offset, 3),
                       "note": "glass wall (0.20 mm borosilicate) is the dominant new resistance vs the thin coated silica"},
        "target": {"t_fluid_C": t_fluid, "required_rail_C": round(t_rail_C, 3)},
        "cold_side_load_W": {k: round(v, 4) for k, v in load.items()},
        "tec_operating_point": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in op.items()},
        "hot_side_heat_rejection": hot,
        "temperature_uniformity_K": round(axial_dT, 4),
        "contact_sensitivity_offset_K": {"low": round(dT_offset_lo, 3), "nominal": round(dT_offset, 3), "high": round(dT_offset_hi, 3)},
        "transient_cooldown_s": round(cooldown_s, 1) if cooldown_s else None,
        "status": "custom-stage thermal model from sourced TEC data + ASSUMED stage/contact/ambient; "
                  "not a measurement, not pressure-qualified (ECR §2, §7)",
    }
