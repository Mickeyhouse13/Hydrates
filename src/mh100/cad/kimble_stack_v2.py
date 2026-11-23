"""KIMBLE Assembly V2: engineering changes on top of the Rev B stack (pure Python, no CAD kernel).

V2 keeps the Rev B architecture (water-cooled TEC, removable cold block, independent sleeves,
stop-limited spring clamp, dry-N2 lid) and changes only what the design review and the 50x objective require:

  * metal: cold block and keeper in aluminium 6061-T6 (was copper C110);
  * no height shim: the platform pocket is 1.6 mm deep (was 2.0 + 0.4 shim) so the water block (heat sink) seats
    the stack at the design height directly; pocket depth is printed to suit the measured water block + TEC;
  * keeper: no viewing slot. Split keeper = two pads either side of the 12 mm observation zone, nothing above
    the viewed glass; the pads remain the capillary travel stop;
  * cold block: 0.2 x 45 deg lip chamfer on the groove edges inside the observation zone; second MP-2444 bore
    from the -X face (mirror of the +X bore); groove grease filled only to the capillary centreline;
  * window: carried on a 0.3 mm metal ledge 0.5 mm above the keeper (was 1.2 mm printed ledge 1.5 mm above),
    so the LCPLN50XIR (WD 3.76 mm conservative) can reach focus; window heater required;
  * sleeves: optional close-fit inserts sized from the measured glass OD; dummy-rod lateral alignment of the
    cold block at assembly.

Inputs are the corrected Rev B KIMBLE values (OD 1.9-2.2 mm and ID 1.5-1.8 mm, both UNVERIFIED; 2.2 mm sleeve
bore; 1.4 x 12 mm Rev B slot). Evidence classes as in kimble_stack.py. Nothing here is a physical measurement.
Status: PLANNING_ONLY. KIMBLE glass configuration is NONPRESSURIZED; every pressure item stays BLOCKED.
"""
from __future__ import annotations

import math
import random
from dataclasses import replace

from mh100.cad import kimble_stack as K

T0 = K.T0
SIGMA = K.SIGMA

# --------------------------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------------------------
KIMBLE = {
    # K1 interpretation: wall 0.20 mm, so OD and ID move together. Both ends UNVERIFIED (measure the glass).
    "corners": [{"od": 1.9, "id": 1.5}, {"od": 2.2, "id": 1.8}],
    "evidence": "MP: DWK K1 interpretation (revb_capillary.K1), unverified; measure OD/ID before fabrication",
}
SLEEVE_BORE_D = K.INPUTS["sleeve_bore_d"][0]          # 2.2 mm ED

OBJECTIVES = {
    "LCPLN50XIR": {
        "role": "PRIMARY (our system)", "maker_model": "Olympus/Evident LCPLN50XIR", "mag": 50, "na": 0.65,
        "wd_design_mm": 3.76, "wd_range_mm": (3.76, 4.50), "cover_correction_mm": (0.0, 1.2), "ofn": 22.0,
        "evidence": "MP: Evident published WD through glass 3.76-4.50 mm, collar 0-1.2 mm (owner, 2026-11-23). "
                    "3.76 mm used conservatively; objective marking and collar setting NOT yet verified.",
        "barrel_d_mm": None,   # NOT assumed: measure nose/barrel diameter
        "raman_532nm": "UNVERIFIED: NIR-optimised (IR) objective; 532 nm transmission, coating reflectance and "
                       "autofluorescence are not established by the IR specifications. Verify independently.",
    },
    "MPLN10X": {
        "role": "SECONDARY literature reference only (Wenqi setup); lab availability unconfirmed",
        "maker_model": "Olympus MPlanN 10x", "mag": 10, "na": 0.25,
        "wd_design_mm": 10.6, "wd_range_mm": (10.6, 10.6), "cover_correction_mm": None, "ofn": 22.0,
        "evidence": "Literature (Wenqi). FN 22 is ASM (same as primary) - confirm. Uncorrected for cover glass.",
        "barrel_d_mm": None, "raman_532nm": "not assessed (reference objective)",
    },
}

N_WINDOW = K.P.window_n            # UV fused silica 1.458
N_GLASS = 1.47                     # borosilicate capillary (ASM)
N_WATER = 1.333
TIP_CLEARANCE = K.P.objective_tip_clearance   # 0.5 mm

# V2 parameter set (Rev B dataclass, changed fields only)
V2 = replace(K.P, slot_w=K.P.keeper_w, keeper_split=True, ledge_gap=0.5, ledge_t=0.3,
             pocket_depth=1.6, shim_fitted=False, metal="aluminium")
MAT = K.MATERIALS[V2.metal]
V2_EXTRA = {
    "metal_note": f"aluminium {MAT['grade']} cold block and keeper (k {MAT['k']:.0f} W/mK ASM)",
    "keeper": "split: two 12 x 9 x 1 pads at |Y - centre| 6..15 mm, 2 screws each; open over the observation zone",
    "height_setting": "no shim: pocket depth 1.6 mm printed to suit the measured water block + TEC thickness",
    "groove_lip_chamfer_mm": 0.2,           # 45 deg, observation zone only
    "obs_zone_y": (K.P.center_y - K.P.slot_l / 2, K.P.center_y + K.P.slot_l / 2),
    "window_ledge_material": "stainless or aluminium ring, 0.3 mm ledge, bonded into the lid snout",
    "second_sensor": "MP-2444 #2, -X face, mirror of #1",
    "grease_fill_rule": "groove grease to the capillary centreline only; upper half dry (keeps grease out of view)",
    "k_groove_grease_ASM": 0.7,             # W/mK generic silicone heat-sink compound (ASM)
}
REVB = K.P


# --------------------------------------------------------------------------------------------
# 1. Residence time (corrected KIMBLE ID)
# --------------------------------------------------------------------------------------------
def residence_times(q_ul_min: float = 10.0, lengths_mm=(40.0, 12.0)) -> list:
    q = q_ul_min / 60.0                                       # uL/s = mm^3/s
    rows = []
    for L in lengths_mm:
        for c in KIMBLE["corners"]:
            a = math.pi / 4 * c["id"] ** 2
            rows.append({"region_mm": L, "id_mm": c["id"], "volume_uL": round(a * L, 2),
                         "tau_s": round(a * L / q, 0), "mean_velocity_mm_s": round(q / a, 4)})
    return rows


# --------------------------------------------------------------------------------------------
# 2. Optical clearance (air-path cone; conservative because refraction at the capillary only narrows it)
# --------------------------------------------------------------------------------------------
def _cap(p, od, idd, insert_wall=0.0):
    n = K.nominal_stack(p)
    bottom = n["capillary_bottom"] + insert_wall
    return n, bottom, bottom + od / 2, bottom + od, (od - idd) / 2


def optical_check(p, objective: str, od: float, idd: float, focus: str = "centre", groove_chamfer: float = 0.0) -> dict:
    obj = OBJECTIVES[objective]
    n, bottom, centre, top, wall = _cap(p, od, idd)
    f = centre if focus == "centre" else top - wall           # 'inner_top' = upper inner wall (interface)
    water = idd / 2 if focus == "centre" else 0.0
    tan_na = math.tan(math.asin(obj["na"]))
    chamfer = math.tan(math.radians(p.slot_chamfer_deg))
    limits = {
        "keeper_aperture_bottom": (p.slot_w / 2, n["cb_top"] - f),
        "keeper_aperture_top": (p.slot_w / 2 + p.keeper_t * chamfer, n["keeper_top"] - f),
        "groove_lip": (p.groove_w / 2, n["cb_top"] - groove_chamfer - f),
        "groove_lip_chamfer_top": (p.groove_w / 2 + groove_chamfer, n["cb_top"] - f),
        "window_ledge_aperture": (p.ledge_aperture_d / 2, n["window_bottom"] - f),
    }
    na_by = {k: round(math.sin(math.atan(h / d)), 3) for k, (h, d) in limits.items()}
    na_unvig = min(na_by.values())
    gap_air = n["window_bottom"] - top
    glass_total = p.window_t + wall
    if obj["cover_correction_mm"] is not None:
        lo, hi = obj["cover_correction_mm"]
        collar_ok = lo - 1e-9 <= glass_total <= hi + 1e-9      # 1.0 window + 0.2 wall = 1.2: AT the collar limit
        free = obj["wd_design_mm"] - (gap_air + water / N_WATER)
        wd_rule = "WD(front lens -> window top, collar set to window + capillary wall) minus air gap and water depth/n"
    else:
        collar_ok = None
        free = obj["wd_design_mm"] - (p.window_t / N_WINDOW + gap_air + wall / N_GLASS + water / N_WATER)
        wd_rule = "air WD minus air-equivalent depth (t/n) of window, air gap, wall and water"
    return {
        "objective": objective, "od": od, "id": idd, "focus": focus, "focus_z": round(f, 3),
        "na_objective": obj["na"], "na_unvignetted": na_unvig, "na_by_feature": na_by,
        "limiting_feature": min(na_by, key=na_by.get), "cone_ok": na_unvig >= obj["na"],
        "collection_fraction_vs_full_na": round(min(1.0, (na_unvig / obj["na"]) ** 2), 2),
        "glass_in_path_mm": round(glass_total, 3), "collar_range_ok": collar_ok,
        "air_gap_window_to_capillary_mm": round(gap_air, 3),
        "free_distance_front_to_window_mm": round(free, 3), "wd_ok": free >= TIP_CLEARANCE, "wd_rule": wd_rule,
        "fov_mm": round(obj["ofn"] / obj["mag"], 3),
    }


def optical_matrix(p, groove_chamfer: float) -> list:
    return [optical_check(p, o, c["od"], c["id"], fo, groove_chamfer)
            for o in OBJECTIVES for c in KIMBLE["corners"] for fo in ("centre", "inner_top")]


def optical_summary() -> dict:
    v2 = optical_matrix(V2, V2_EXTRA["groove_lip_chamfer_mm"])
    rb = optical_matrix(REVB, 0.0)
    prim = [r for r in v2 if r["objective"] == "LCPLN50XIR"]
    prim_rb = [r for r in rb if r["objective"] == "LCPLN50XIR"]
    n2 = K.nominal_stack(V2)
    return {
        "v2": v2, "revb": rb,
        "v2_primary_all_pass": all(r["cone_ok"] and r["wd_ok"] and r["collar_range_ok"] for r in prim),
        "v2_primary_min_free_mm": min(r["free_distance_front_to_window_mm"] for r in prim),
        "v2_primary_min_na": min(r["na_unvignetted"] for r in prim),
        "revb_primary_na": min(r["na_unvignetted"] for r in prim_rb),
        "revb_primary_min_free_mm": min(r["free_distance_front_to_window_mm"] for r in prim_rb),
        "revb_primary_pass": all(r["cone_ok"] and r["wd_ok"] for r in prim_rb),
        "nose_requirement": {
            "window_top_z": round(n2["window_top"], 3), "lid_roof_top_z": round(n2["lid_roof_top"], 3),
            "objective_insertion_depth_below_lid_top_mm": round(n2["lid_roof_top"] - n2["window_top"], 2),
            "max_barrel_d_in_low_well_mm": V2.well_id_low - 1.0,
            "status": "MEASURE: LCPLN50XIR nose/barrel diameter not assumed; lid snout bore is sized after measurement",
        },
        "raman_532nm": OBJECTIVES["LCPLN50XIR"]["raman_532nm"],
        "model_note": "Air-path cone with focus inside the capillary (conservative: refraction at the cylindrical wall "
                      "and water only narrows the cone in air). Cylindrical-lens aberration of the capillary not modelled.",
    }


# --------------------------------------------------------------------------------------------
# 3. Keeper retention and contact stress
# --------------------------------------------------------------------------------------------
E_GLASS, NU_GLASS = K.INPUTS["glass_E"][0], 0.20
E_M, NU_M = MAT["E"], MAT["nu"]
SIGMA_ALLOW = K.INPUTS["glass_allowable"][0]


def keeper_retention(p=V2, span_mm: float = 20.0, edge_r_mm: float = 0.2, contact_len_mm: float = 1.0) -> dict:
    build_case = "shimmed" if p.shim_fitted else "pocket_matched"
    ts = K.tolerance_stack(p, n=8000)["cases"][build_case]
    rows = []
    for c in KIMBLE["corners"]:
        n, bottom, centre, top, _ = _cap(p, c["od"], c["id"])
        r = c["od"] / 2
        solid_clear = n["cb_top"] - top                                   # capillary top -> solid keeper underside
        rows.append({"od": c["od"], "lift_to_solid_keeper_mm": round(solid_clear, 3),
                     "passes_through_aperture": p.slot_w > c["od"],
                     "rev_b_slot_edge_lift_mm": round(n["cb_top"] - (centre + math.sqrt(max(r**2 - (REVB.slot_w / 2) ** 2, 0))), 3)})
    od = 2.05
    c_m = od / 2 * 1e-3
    i = math.pi / 64 * ((od * 1e-3) ** 4 - (1.65e-3) ** 4)
    L = span_mm * 1e-3
    d_allow = SIGMA_ALLOW * L**2 / (6 * E_GLASS * c_m)                  # fixed-guided forced displacement
    f_allow = 12 * E_GLASS * i * d_allow / L**3
    e_star = 1 / ((1 - NU_GLASS**2) / E_GLASS + (1 - NU_M**2) / E_M)
    r_star = 1 / (1 / (od / 2e3) + 1 / (edge_r_mm * 1e-3))
    f_line = f_allow / (2 * contact_len_mm * 1e-3)                      # two edges
    b = math.sqrt(4 * f_line * r_star / (math.pi * e_star))
    p_max = 2 * f_line / (math.pi * b)
    return {
        "per_corner": rows, "build_case": build_case,
        "tolerance_stack_top_clearance_build_min_mm": ts["top_clearance_mm"]["min"],
        "tolerance_stack_floor_clearance_build_min_mm": ts["floor_clearance_mm"]["min"],
        "p_keeper_contact_build": ts["p_keeper_contact"], "p_floor_contact_build": ts["p_floor_contact"],
        "allowable_forced_displacement_um": round(d_allow * 1e6, 1), "force_at_allowable_N": round(f_allow, 3),
        "hertz_edge_r_mm_ASM": edge_r_mm, "hertz_contact_len_mm_ASM": contact_len_mm,
        "hertz_p_max_MPa_at_allowable_force": round(p_max / 1e6, 0),
        "hertz_surface_tension_est_MPa": round((1 - 2 * NU_GLASS) / 3 * p_max / 1e6, 1),
        "verdict": "Keeper is a travel stop, never a clamp: any forced contact above ~{:.0f} um bends the glass past "
                   "{:.0f} MPa and the edge contact stress at that force is already high. Retention relies on clearance "
                   "(feeler check >= 0.1 mm at assembly), edges broken R0.2, and no preload path through the glass."
                   .format(d_allow * 1e6, SIGMA_ALLOW / 1e6),
    }


def lateral_stack(n: int = 20000, seed: int = 11, block_locate_half_mm: float = 0.20, jig_locate_half_mm: float = 0.05) -> dict:
    """Capillary X-offset in the groove: sleeve bore play + sleeve print + cold-block lateral location."""
    rng = random.Random(seed)
    out = {}
    for case, loc in (("free_block", block_locate_half_mm), ("dummy_rod_jig", jig_locate_half_mm)):
        contact = 0
        worst = 9.0
        for _ in range(n):
            c = rng.choice(KIMBLE["corners"])
            od = c["od"]
            play = (SLEEVE_BORE_D - od) / 2
            off = rng.uniform(-play, play) + rng.uniform(-0.10, 0.10) + rng.uniform(-loc, loc)
            side = (V2.groove_w - od) / 2 - abs(off)
            worst = min(worst, side)
            contact += side < 0
        out[case] = {"min_side_clearance_mm": round(worst, 3), "p_side_contact": round(contact / n, 4),
                     "block_locate_half_mm_ASM": loc}
    out["insert_sizing"] = [{"od_measured": c["od"], "radial_play_mm": round((SLEEVE_BORE_D - c["od"]) / 2, 3),
                             "insert_wall_mm": round(max(0.0, (SLEEVE_BORE_D - c["od"]) / 2 - 0.01), 3),
                             "raises_capillary_mm": round(max(0.0, (SLEEVE_BORE_D - c["od"]) / 2 - 0.01), 3)}
                            for c in KIMBLE["corners"]]
    out["insert_rule"] = ("Fit inserts only if measured radial play > 0.05 mm. Inserts are bottom-referenced, so they raise "
                          "the capillary by the insert wall: re-check floor/top clearance (reprint the pocket if needed).")
    return out


# --------------------------------------------------------------------------------------------
# 4. Thermal: aluminium block -> grease -> glass -> fluid
# --------------------------------------------------------------------------------------------
def _groove_conductance(od, idd, k_grease, wetted_frac=0.5):
    gap = 0.5 * ((V2.groove_w - od) / 2 + (K.nominal_stack(V2)["capillary_bottom"] - K.nominal_stack(V2)["groove_floor"]))
    g_grease = k_grease * wetted_frac * math.pi * od * 1e-3 / (gap * 1e-3)
    g_glass = 2 * math.pi * 1.1 / math.log(od / idd)
    g_water = 4.36 * 0.58 / (idd * 1e-3) * math.pi * idd * 1e-3          # laminar, constant flux
    return {"gap_mm": round(gap, 3), "grease": g_grease, "glass": g_glass, "water": g_water,
            "total": 1 / (1 / g_grease + 1 / g_glass + 1 / g_water)}


def window_temperature_v2(t_cu: float) -> dict:
    dew = K.room_dew_point_c(V2)
    t_free = K.window_temperature(t_cu, V2)
    heater = K.window_heater_required_w(t_cu, 3.0, V2)
    return {"t_window_unheated_C": round(t_free, 2), "room_dew_point_C": round(dew, 2),
            "heater_W_for_dew_plus_3C": heater, "t_window_C": round(max(t_free, dew + 3.0), 2)}


def thermal_gradient(t_cu: float = 2.0) -> dict:
    win = window_temperature_v2(t_cu)
    n = K.nominal_stack(V2)
    rows = []
    for c in KIMBLE["corners"]:
        cap_top = n["capillary_bottom"] + c["od"]
        gap = n["window_bottom"] - cap_top
        tm = 0.5 * (win["t_window_C"] + t_cu) + T0
        h = 0.0259 / (gap * 1e-3) + 4 * SIGMA * tm**3 * (1 / (1 / 0.9 + 1 / 0.9 - 1))
        exposed = min(V2.slot_w, c["od"]) * 1e-3
        q_line = h * exposed * (win["t_window_C"] - t_cu)                   # W/m into the capillary top
        for label, k in (("grease_ok_k0.7", V2_EXTRA["k_groove_grease_ASM"]), ("grease_k3.0", 3.0), ("void_air", 0.026 + 0.02)):
            g = _groove_conductance(c["od"], c["id"], k)
            rows.append({"od": c["od"], "id": c["id"], "interface": label, "G_per_len_W_mK": round(g["total"], 2),
                         "q_in_W_per_m": round(q_line, 3), "dT_fluid_minus_block_K": round(q_line / g["total"], 3)})
    # in the block: thermistor tip 0.6 mm from groove wall; block heat flux ~1 W over 40x40 mm -> negligible
    return {"t_block_C": t_cu, "window": win, "rows": rows,
            "block_internal_dT_K": round(1.0 / (MAT["k"] * (V2.cb_xy * 1e-3) ** 2) * 0.6e-3, 5),
            "conclusion": "With continuous grease the fluid runs ~0.1 K warm of the block; a void or dry groove "
                          "raises this to ~1 K, comparable to Wenqi's 1-4 K subcooling. Hence the dummy-capillary "
                          "calibration before any hydrate run."}


def equilibration(q_ul_min: float = 10.0) -> dict:
    rows = []
    q = q_ul_min * 1e-9 / 60
    n = K.nominal_stack(V2)
    for c in KIMBLE["corners"]:
        g = _groove_conductance(c["od"], c["id"], V2_EXTRA["k_groove_grease_ASM"])["total"]
        mcp = q * 1000 * 4180
        l_e = mcp / g * 1e3
        a_i = math.pi / 4 * (c["id"] * 1e-3) ** 2
        a_g = math.pi / 4 * ((c["od"] * 1e-3) ** 2 - (c["id"] * 1e-3) ** 2)
        cap = 4.18e6 * a_i + 1.7e6 * a_g
        tau = cap / g
        u = q / a_i * 1e3
        lead = abs(V2_EXTRA["obs_zone_y"][0] - (V2.center_y - V2.cb_xy / 2))
        rows.append({"id": c["id"], "thermal_entry_length_mm": round(l_e, 3), "length_to_99pct_mm": round(4.6 * l_e, 2),
                     "time_constant_s": round(tau, 2), "time_to_99pct_s": round(4.6 * tau, 1),
                     "block_edge_to_obs_zone_mm": lead, "transit_to_obs_zone_s": round(lead / u, 0)})
    return {"q_uL_min": q_ul_min, "rows": rows,
            "block_thermal_mass_J_K": round(MAT["rho"] * MAT["cp"] * (V2.cb_xy * 1e-3) ** 2 * n["cb_t"] * 1e-3, 1),
            "conclusion": "Fluid reaches block temperature within ~1 mm of entering the block and within ~15 s of a step; "
                          "it spends >2 min in the block before reaching the observation zone."}


# --------------------------------------------------------------------------------------------
# 5. Crystal displacement through the observation region
# --------------------------------------------------------------------------------------------
WENQI = {"pressure_bar": (30.0, 80.9), "subcooling_K": (1.0, 4.0), "Re": (0.7, 68.9), "propagation_um_s": (3.1, 156.3),
         "evidence": "owner meeting notes; verify against the original paper"}


def crystal_displacement(q_ul_min: float = 10.0, hold_s: float = 30.0) -> list:
    q = q_ul_min / 60.0
    rows = []
    for o, obj in OBJECTIVES.items():
        fov = obj["ofn"] / obj["mag"]
        for c in KIMBLE["corners"]:
            a = math.pi / 4 * c["id"] ** 2
            u = q / a
            umax = 2 * u
            rows.append({
                "objective": o, "fov_mm": round(fov, 3), "id": c["id"], "u_mean_mm_s": round(u, 4), "u_centre_mm_s": round(umax, 4),
                "fov_transit_centre_s": round(fov / umax, 1), "fov_transit_mean_s": round(fov / u, 1),
                "obs_zone_transit_mean_s": round(V2.slot_l / u, 0),
                "growth_front_fov_crossing_s": [round(fov * 1e3 / WENQI["propagation_um_s"][1], 1), round(fov * 1e3 / WENQI["propagation_um_s"][0], 0)],
                "max_q_uL_min_to_hold_free_crystal_%ds" % hold_s: round(fov / hold_s / 2 * a * 60, 2),
            })
    return rows


# --------------------------------------------------------------------------------------------
# 6. Peltier clamp
# --------------------------------------------------------------------------------------------
def clamp_check(p=V2, k_tol=0.10, free_tol_mm=0.3, column_tol_mm=0.1) -> dict:
    n = K.nominal_stack(p)
    comp = p.spring_free - n["spring_installed"]
    lo = p.spring_k * (1 - k_tol) * (comp - free_tol_mm - column_tol_mm)
    hi = p.spring_k * (1 + k_tol) * (comp + free_tol_mm + column_tol_mm)
    total = 4 * n["spring_force_N"]
    return {"per_spring_nominal_N": round(n["spring_force_N"], 2), "per_spring_range_unmatched_N": [round(lo, 1), round(hi, 1)],
            "max_min_ratio_unmatched": round(hi / lo, 2), "per_spring_range_matched_pm5pct_N": [round(n["spring_force_N"] * 0.95, 1), round(n["spring_force_N"] * 1.05, 1)],
            "total_nominal_N": round(total, 1), "tec_pressure_kPa": round(total / (K.INPUTS["tec_ceramic"][0][0] ** 2) * 1e3, 1),
            "margin_to_solid_mm": round(n["spring_margin_to_solid"], 2), "stop": "rigid M3 hex standoff columns (geometry sets preload)",
            "open_item": "TEC mounting pressure target still to be confirmed against the Marlow installation guide",
            "procedure": "Measure each spring force at the installed length (8.99 mm) on a scale; fit a set within +/-5 %. "
                         "Verify 4 corner gaps between bar and pad with feeler gauges after assembly (equal within 0.05 mm)."}


# --------------------------------------------------------------------------------------------
# 7. Geometry of V2 additions
# --------------------------------------------------------------------------------------------
def second_sensor(p=V2) -> dict:
    s1 = K.sensor_placement(p)
    tip_x = p.axis_x - p.groove_w / 2 - p.thermistor_wall
    entry_x = p.axis_x - p.cb_xy / 2
    screws = [(p.axis_x + sx * p.keeper_screw_dx, p.center_y + sy * p.keeper_screw_dy) for sx in (-1, 1) for sy in (-1, 1)]
    min_screw_dy = min(abs(y - s1["y"]) for _, y in screws) - 0.8 - p.thermistor_d / 2
    return {"entry": "-X face", "entry_x": entry_x, "tip_x": round(tip_x, 3), "y": s1["y"], "z": s1["z"],
            "bore_d": p.thermistor_d, "bore_depth": round(tip_x - entry_x, 3),
            "tip_to_capillary_axis_mm": round(p.axis_x - tip_x, 3), "clear_to_keeper_taps_mm": round(min_screw_dy, 2),
            "sensor_1": s1}


def grease_fill(p=V2) -> dict:
    n = K.nominal_stack(p)
    out = []
    for c in KIMBLE["corners"]:
        centre = n["capillary_bottom"] + c["od"] / 2
        area = (centre - n["groove_floor"]) * p.groove_w - math.pi * (c["od"] / 2) ** 2 / 2
        out.append({"od": c["od"], "fill_height_above_floor_mm": round(centre - n["groove_floor"], 3),
                    "area_mm2": round(area, 3), "volume_uL_40mm": round(area * p.cb_xy, 0)})
    return {"rule": V2_EXTRA["grease_fill_rule"], "per_corner": out}


# --------------------------------------------------------------------------------------------
# 8. Calibration procedure and gates
# --------------------------------------------------------------------------------------------
CALIBRATION = [
    "Dummy capillary: same KIMBLE lot as the experiment, water-filled, with a 0.25 mm sheathed T-type thermocouple "
    "(or bare-bead 0.08 mm) sealed in at the observation-zone centre (Y = -2.0). Thermocouple calibrated at 0 C "
    "(stirred ice bath) and one other point against a reference thermometer.",
    "Assemble exactly as for experiments: same grease, fill to the centreline, same keeper, lid closed, purge on and "
    "enclosure dew point at least 5 C below the lowest setpoint.",
    "Setpoints (T_block from MP-2444 #1): 20, 15, 10, 5, 2, 0, -2, -5 C, then back up. Hold until both thermistors "
    "and the thermocouple drift < 0.02 K/min; log 5 min.",
    "Repeat at 0 and 10 uL/min water flow, and with the window heater on/off.",
    "Record dT = T_capillary - T_block and T2 - T1 (lateral). Fit dT(T_block, Q). Accept if fit residual < 0.1 K "
    "and up/down hysteresis < 0.1 K.",
    "Optical cross-check without the thermocouple: ice melting in the water-filled capillary at a 0.1 K/min ramp; "
    "the observed melt onset must agree with the corrected T_capillary within 0.2 K.",
    "Use the fitted dT to convert setpoint to fluid temperature for every subcooling value reported.",
    "Repeat after any re-greasing, capillary change, TEC change or pocket reprint.",
]


def gates() -> dict:
    return {
        "release_state": "PLANNING_ONLY",
        "pressure_classification": "NONPRESSURIZED (KIMBLE glass): thermal, optical and assembly validation only",
        "fabrication_approved": False,
        "methane_pressure_qualified": False,
        "pressure_items": "BLOCKED: capillary rating, fittings, containment, relief, pressure measurement and "
                          "institutional approval all outstanding (see pressure_qualification_gate.py). Wenqi's 30-80.9 bar "
                          "is far outside this configuration.",
        "reserved_interfaces": "Future pressure-rated tubing, fittings, gas-liquid mixer and pressure transducer are "
                               "envelope reservations only; no part of V2 is a pressure boundary.",
        "required_evidence_before_fabrication": [
            "Measured KIMBLE OD/ID (micrometer, 5 positions, 3 capillaries)",
            "LCPLN50XIR model marking, collar setting and nose/barrel diameter",
            "LCPLN50XIR 532 nm transmission / suitability for Raman, verified independently",
            "Dry-fit feeler checks: floor, top and side clearances >= 0.1 mm",
            "Dummy-capillary calibration dT(T_block, Q) per the procedure",
            "Water block + TEC thickness measured before the platform is printed (pocket depth set to suit, no shim)",
            "Aluminium keeper taps: M2 thread engagement >= 2.5 d or helical inserts",
            "Spring set matched within +/-5 % and TEC pressure target confirmed against Marlow guidance",
        ],
    }


def report() -> dict:
    return {
        "assembly": "KIMBLE V2 (Rev B architecture + review changes)",
        **gates(),
        "inputs": {"kimble": KIMBLE, "sleeve_bore_d": SLEEVE_BORE_D, "revb_slot": [REVB.slot_w, REVB.slot_l],
                   "objectives": OBJECTIVES, "wenqi": WENQI},
        "v2_changes": {"keeper_split": V2.keeper_split, "ledge_gap": V2.ledge_gap, "ledge_t": V2.ledge_t,
                       "pocket_depth": V2.pocket_depth, "shim_fitted": V2.shim_fitted, "metal": V2.metal,
                       "material": MAT, **V2_EXTRA},
        "tolerance_stack": K.tolerance_stack(V2, n=8000)["cases"],
        "nominal_stack_v2": {k: (round(v, 3) if isinstance(v, float) else v) for k, v in K.nominal_stack(V2).items()},
        "residence_times": residence_times(),
        "optical": optical_summary(),
        "keeper": keeper_retention(),
        "lateral": lateral_stack(),
        "thermal": {str(t): thermal_gradient(t) for t in (-5.0, 2.0, 10.0)},
        "equilibration": equilibration(),
        "crystal_displacement": crystal_displacement(),
        "clamp": clamp_check(),
        "second_sensor": second_sensor(),
        "grease_fill": grease_fill(),
        "calibration_procedure": CALIBRATION,
    }
