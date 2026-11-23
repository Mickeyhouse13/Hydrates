"""KIMBLE Rev B top stack: parameters and engineering analyses (pure Python, no CAD kernel).

Single source of truth for the Rev B stack built by ``scripts/build_kimble_stack_revb.py``.
All coordinates are in the PlatformV5 frame (mm): X across the channel, Y along the capillary,
Z up from the V5 underside. Capillary axis at X = 9.0; cold-zone centre at Y = -2.0.

Rev B changes relative to the Rev A cold cap (commit 3be2c13, kept as a superseded record):
  * the capillary is supported ONLY by the tested connector sleeves; it floats in a top-open,
    grease-filled groove and never carries clamp preload or TEC-thickness interference;
  * a 2.0 mm pocket in the V5 channel floor plus a selectable shim under the water block sets the
    groove height, so TEC/block thickness variation is absorbed by the shim, not by the glass;
  * four M3 heat-set inserts in the V5 rails (interface SI-001) carry two spring-loaded clamp bars
    on rigid stop columns (preload set by geometry, not screw torque) and the removable purged lid.

Evidence classes follow config/custom_stage_interfaces.yaml: MP manufacturer, VP vendor page, ED existing
digital file, UR user report, CALC, ASM assumption. Nothing here is a physical measurement.
Status: PLANNING_ONLY. KIMBLE glass configuration is NONPRESSURIZED.
"""
from __future__ import annotations

import math
import random
from dataclasses import asdict, dataclass, field

SIGMA = 5.670374419e-8
T0 = 273.15

# --------------------------------------------------------------------------------------------
# Inputs with evidence class
# --------------------------------------------------------------------------------------------
INPUTS = {
    "v5_floor_z": (11.0, "ED", "PlatformV5 mesh"),
    "v5_top_z": (15.5, "ED", "PlatformV5 mesh"),
    "channel_x": ((-11.25, 29.25), "ED", "PlatformV5 mesh"),
    "rail_x": (((-30.0, -11.25), (29.25, 48.0)), "ED", "PlatformV5 mesh"),
    "flange_y": ((-44.0, 58.0), "ED", "PlatformV5 mesh (solid under rails)"),
    "outlet_gap_x": ((2.7, 15.3), "ED", "PlatformV5 mesh"),
    "sleeve_bore_d": (2.2, "ED", "both connector-sleeve STLs"),
    "sleeve_bore_center_above_base": (17.0, "ED", "both connector-sleeve STLs"),
    "sleeve_fit": ("tested", "UR", "owner physical fit test 2026-11-20"),
    "block_size": ((40.0, 80.0, 12.0), "VP", "retailer listing, no tolerance"),
    "block_nozzle_od": (9.5, "VP", "retailer listing"),
    "tec_thickness_lapped": ((3.91, 0.03), "MP", "Marlow TR060-6.5-40 -01L/-01LS"),
    "tec_thickness_standard": ((4.04, 0.13), "MP", "Marlow TR060-6.5-40 -01/-01S"),
    "tec_ceramic": ((40.13, 0.64), "MP", "Marlow datasheet"),
    "tec_porch_envelope_y": (44.70, "MP", "Marlow datasheet"),
    "tec_electrical": ({"Imax": 6.5, "Vmax_27C": 15.8, "dTmax_27C": 76.0, "Qmax_27C": 61.0, "R_ac": 2.1}, "MP", "Marlow 102-0391 Rev E"),
    "kimble_od": ((1.9, 2.2), "MP", "DWK K1 interpretation, unverified (revb_capillary.K1)"),
    "kimble_id_min": (1.5, "MP", "DWK K1 interpretation, unverified"),
    "kimble_length": (100.0, "MP", "revb_capillary.K1"),
    "glass_E": (63e9, "ASM", "borosilicate handbook value"),
    "glass_allowable": (7e6, "ASM", "conservative long-term stress for annealed borosilicate"),
}

# Cold-block / keeper metal (handbook values, ASM). eps = bare machined surface.
MATERIALS = {
    "copper": {"grade": "C110", "k": 390.0, "rho": 8960.0, "cp": 385.0, "E": 117e9, "nu": 0.34, "eps": 0.3},
    "aluminium": {"grade": "6061-T6", "k": 167.0, "rho": 2700.0, "cp": 896.0, "E": 68.9e9, "nu": 0.33, "eps": 0.1},
}


@dataclass(frozen=True)
class StackParams:
    # platform modifications (SI-001 inserts and floor pocket)
    axis_x: float = 9.0
    center_y: float = -2.0
    pocket_depth: float = 2.0
    pocket_y: tuple = (-42.5, 38.0)
    nozzle_relief_y: tuple = (-58.5, -42.5)
    insert_hole_d: float = 4.0            # ASM: M3 x 5.7 heat-set insert (confirm vendor hole spec)
    insert_hole_depth: float = 7.0
    insert_length: float = 5.7
    insert_xs: tuple = (-20.625, 38.625)  # rail centrelines
    insert_ys: tuple = (-19.0, 15.0)      # clamp-bar lines, symmetric about centre_y
    insert_reinforce_d: float = 10.0      # slicer modifier: 100 % infill + 6 walls
    # stack
    tim_t: float = 0.05                   # ASM thermal grease bond line, each side
    tim_t_tol: float = 0.02
    tec_key: str = "lapped"
    shim_step: float = 0.1                # stainless shim set 0.1/0.2/0.5/1.0 mm
    shim_fitted: bool = True              # False: pocket depth sized to the heat sink, no shim part
    groove_floor_target_z: float = 26.4   # 0.5 mm nominal floor clearance: absorbs a -01LS -> -01 TEC swap
    groove_w: float = 2.6
    cb_floor_t: float = 1.0
    cb_top_target_z: float = 29.5
    cb_xy: float = 40.0
    metal: str = "copper"                 # cold block + keeper material (key into MATERIALS)
    # keeper (copper, screwed to cold block, metal-to-metal stop; never touches capillary)
    keeper_t: float = 1.0
    keeper_w: float = 12.0
    keeper_l: float = 30.0
    keeper_screw_dx: float = 4.5
    keeper_screw_dy: float = 13.0
    keeper_split: bool = False            # True: two keeper pads either side of the observation zone, nothing above it
    slot_w: float = 1.4                   # Rev A value retained pending objective selection
    slot_l: float = 12.0
    slot_chamfer_deg: float = 45.0
    thermistor_d: float = 2.5             # ASM: MP-2444 probe diameter to be confirmed
    thermistor_wall: float = 0.6          # copper left between bore tip and groove wall (sample-adjacent sensing)
    thermistor_y_offset: float = 0.0      # on the cold-zone centre line, beside the capillary under the viewing slot

    @property
    def thermistor_depth(self) -> float:
        return self.cb_xy / 2 - self.groove_w / 2 - self.thermistor_wall
    # clamp
    pad_d: float = 6.0                    # PEEK insulating pad
    pad_h: float = 2.0
    pad_dx: float = 15.0
    pad_dy: float = 17.0
    bar_w: float = 10.0
    bar_t: float = 5.0
    spring_k: float = 5.0                 # N/mm ASM (select catalogue spring to match)
    spring_free: float = 16.0
    spring_solid: float = 4.5
    spring_target_n: float = 37.5         # 4 x 37.5 = 150 N total (ASM, confirm vs Marlow installation guide)
    column_length: float = 30.0           # standard M3 M-F hex standoff (5.5 AF) = rigid travel stop
    spring_id_min: float = 6.6            # clears 5.5 AF hex corners (6.35)
    washer_t: float = 0.5
    # lid / window
    lid_wall: float = 3.0
    lid_roof_t: float = 3.0
    gasket_free: float = 3.0
    gasket_compressed: float = 2.0
    lid_top_standoff_l: float = 6.0
    well_id_low: float = 20.0
    well_wall: float = 1.2                # 3 perimeters at 0.4 mm nozzle
    well_id_high: float = 38.0
    ledge_t: float = 1.2
    ledge_gap: float = 1.5                # keeper top -> window ledge underside (V2 lowers this for the 50x objective)
    ledge_aperture_d: float = 9.0
    window_d: float = 12.7                # UV fused silica, low Raman background
    window_t: float = 1.0
    window_n: float = 1.458
    objective_tip_clearance: float = 0.5
    # environment (ASM)
    t_amb_c: float = 22.0
    rh_amb: float = 0.5
    t_water_c: float = 15.0
    purge_slpm: float = 0.5
    purge_ppmv: float = 5.0


P = StackParams()


def tec_thickness(key: str) -> tuple[float, float]:
    return INPUTS["tec_thickness_lapped" if key == "lapped" else "tec_thickness_standard"][0]


# --------------------------------------------------------------------------------------------
# Nominal stack
# --------------------------------------------------------------------------------------------
def nominal_stack(p: StackParams = P, tec_key: str | None = None, shim: float | None = None) -> dict:
    """Heights (z, mm) of every interface, bottom-up. The shim is chosen from the design target unless given."""
    tec_key = tec_key or p.tec_key
    floor = INPUTS["v5_floor_z"][0] - p.pocket_depth
    block_t = INPUTS["block_size"][0][2]
    tec_t = tec_thickness(tec_key)[0]
    cb_bottom_target = p.groove_floor_target_z - p.cb_floor_t
    if shim is None and not p.shim_fitted:
        shim = 0.0
    if shim is None:
        ideal = cb_bottom_target - p.tim_t - tec_t - p.tim_t - block_t - floor
        shim = round(round(ideal / p.shim_step) * p.shim_step, 3)
    block_bottom = floor + shim
    block_top = block_bottom + block_t
    tec_bottom = block_top + p.tim_t
    tec_top = tec_bottom + tec_t
    cb_bottom = tec_top + p.tim_t
    groove_floor = cb_bottom + p.cb_floor_t
    cb_t = p.cb_top_target_z - cb_bottom_target           # machined thickness (fixed part dimension)
    cb_top = cb_bottom + cb_t
    keeper_top = cb_top + p.keeper_t
    pad_top = cb_top + p.pad_h
    bar_top = pad_top + p.bar_t
    column_top = INPUTS["v5_top_z"][0] + p.column_length   # rigid stop column (M-F standoff) top
    spring_installed = column_top - bar_top                  # spring between bar top and washer underside
    spring_force = p.spring_k * (p.spring_free - spring_installed)
    cap_bottom = INPUTS["v5_floor_z"][0] + INPUTS["sleeve_bore_center_above_base"][0] - INPUTS["sleeve_bore_d"][0] / 2
    od_ref = 2.05
    lid_roof_under = column_top + p.washer_t + p.lid_top_standoff_l
    ledge_bottom = keeper_top + p.ledge_gap
    window_bottom = ledge_bottom + p.ledge_t
    window_top = window_bottom + p.window_t
    return {
        "tec_key": tec_key, "pocket_floor": floor, "shim": shim, "block_bottom": block_bottom, "block_top": block_top,
        "tec_bottom": tec_bottom, "tec_top": tec_top, "cb_bottom": cb_bottom, "groove_floor": groove_floor,
        "cb_t": round(cb_t, 3), "cb_top": cb_top, "keeper_top": keeper_top, "pad_top": pad_top, "bar_top": bar_top,
        "spring_installed": spring_installed, "spring_force_N": spring_force, "spring_margin_to_solid": spring_installed - p.spring_solid,
        "column_top": column_top, "column_length": column_top - INPUTS["v5_top_z"][0],
        "capillary_bottom": cap_bottom, "capillary_center_ref": cap_bottom + od_ref / 2, "capillary_top_max": cap_bottom + 2.2,
        "lid_roof_under": lid_roof_under, "lid_roof_top": lid_roof_under + p.lid_roof_t,
        "ledge_bottom": ledge_bottom, "window_bottom": window_bottom, "window_top": window_top,
        "gasket_bottom": INPUTS["v5_top_z"][0], "skirt_bottom": INPUTS["v5_top_z"][0] + p.gasket_compressed,
        "clear_floor_to_capillary": round(cap_bottom - groove_floor, 3),
        "clear_capillary_top_to_keeper_min": round(cb_top - (cap_bottom + 2.2), 3),
        "clear_keeper_to_bar": round(pad_top - keeper_top, 3),
        "clear_keeper_to_ledge": round(ledge_bottom - keeper_top, 3),
    }


# --------------------------------------------------------------------------------------------
# Tolerance stack (Monte Carlo + worst case)
# --------------------------------------------------------------------------------------------
TOL = {  # +/- half ranges (uniform) or sigma (normal); ASM unless measured
    "pocket_floor_print": 0.10,
    "block_thickness": 0.20,      # VP nominal only - untoleranced
    "tim": P.tim_t_tol,
    "cb_machined": 0.02,
    "sleeve_bore_bottom_print": 0.10,
    "height_measurement": 0.02,
}


def _sample(rng, half):
    return rng.uniform(-half, half)


def tolerance_stack(p: StackParams = P, n: int = 20000, seed: int = 7) -> dict:
    """Clearances around the floating capillary for three build cases.

    blind      - nominal shim, no measurements
    shimmed    - TEC-top height measured on a dry stack, shim chosen to 0.1 mm (procedure in report)
    tec_swap   - shimmed for a lapped TEC, then a standard -01 TEC (4.04 +/- 0.13) fitted WITHOUT re-shimming
    """
    rng = random.Random(seed)
    nom = nominal_stack(p)
    t_l, tol_l = tec_thickness("lapped")
    t_s, tol_s = tec_thickness("standard")
    cases = {}
    for case in (("blind", "shimmed", "tec_swap") if p.shim_fitted else ("blind", "pocket_matched", "tec_swap")):
        bot, top, force = [], [], []
        for _ in range(n):
            od = rng.uniform(*INPUTS["kimble_od"][0])
            cap_bottom = nom["capillary_bottom"] + _sample(rng, TOL["sleeve_bore_bottom_print"])
            tims = _sample(rng, TOL["tim"]) + _sample(rng, TOL["tim"])
            cb = _sample(rng, TOL["cb_machined"])
            if case == "blind":
                err = (_sample(rng, TOL["pocket_floor_print"]) + _sample(rng, TOL["block_thickness"])
                       + _sample(rng, tol_l) + tims + cb)
            else:
                # shimmed: residual after measuring TEC-top vs sleeve-bore bottom and rounding the shim
                # pocket_matched (no shim): water block + TEC measured, pocket depth printed to suit -> print tolerance
                set_err = _sample(rng, p.shim_step / 2) if p.shim_fitted else _sample(rng, TOL["pocket_floor_print"])
                err = set_err + _sample(rng, TOL["height_measurement"]) * 2 + tims + cb
                if case == "tec_swap":
                    err += (t_s + _sample(rng, tol_s)) - (t_l + _sample(rng, tol_l))
            floor = nom["groove_floor"] + err
            cb_top = nom["cb_top"] + err
            bot.append(cap_bottom - floor)
            top.append(cb_top - (cap_bottom + od))
            force.append(p.spring_k * (p.spring_free - (nom["spring_installed"] - err)))  # bar rises with err
        bot.sort(); top.sort(); force.sort()

        def q(a, f):
            return round(a[int(f * (len(a) - 1))], 3)

        cases[case] = {
            "floor_clearance_mm": {"min": round(bot[0], 3), "p0.135": q(bot, 0.00135), "median": q(bot, 0.5), "max": round(bot[-1], 3)},
            "top_clearance_mm": {"min": round(top[0], 3), "p0.135": q(top, 0.00135), "median": q(top, 0.5)},
            "p_floor_contact": sum(1 for b in bot if b < 0) / n,
            "p_keeper_contact": sum(1 for t in top if t < 0) / n,
            "spring_force_per_screw_N": {"min": q(force, 0.0), "max": q(force, 1.0)},
        }
    # worst-case interference -> glass stress if contact occurred (sleeve-to-cold-block span)
    span = min(abs(-22.0 - (-42.5)), abs(38.0 - 18.0))
    for c in cases.values():
        interference = max(0.0, -c["floor_clearance_mm"]["min"], -c["top_clearance_mm"]["min"])
        c["worst_glass_stress_MPa"] = round(glass_bend_stress(interference, span, 2.2) / 1e6, 2)
    return {"inputs_half_range_mm": TOL, "n": n, "cases": cases, "contact_span_mm": span}


def glass_bend_stress(interference_mm: float, span_mm: float, od_mm: float) -> float:
    """Fixed-guided beam (capillary clamped in sleeve, displaced at cold-block edge): sigma = 6 E c d / L^2 [Pa]."""
    if interference_mm <= 0:
        return 0.0
    return 6 * INPUTS["glass_E"][0] * (od_mm / 2e3) * (interference_mm / 1e3) / (span_mm / 1e3) ** 2


def capillary_self_sag_mm(span_mm: float = 80.5) -> float:
    """Water-filled KIMBLE capillary, simply supported between sleeves (upper bound)."""
    od, idd = 2.05e-3, 1.65e-3
    a_glass = math.pi / 4 * (od**2 - idd**2)
    w = (a_glass * 2230 + math.pi / 4 * idd**2 * 1000) * 9.81
    i = math.pi / 64 * (od**4 - idd**4)
    L = span_mm / 1e3
    return 5 * w * L**4 / (384 * INPUTS["glass_E"][0] * i) * 1e3


# --------------------------------------------------------------------------------------------
# Thermal model
# --------------------------------------------------------------------------------------------
def tec_params() -> dict:
    """Standard single-stage parameter extraction from datasheet maxima at Th = 27 C (dry N2)."""
    e = INPUTS["tec_electrical"][0]
    th = 27.0 + T0
    s = e["Vmax_27C"] / th
    r = e["Vmax_27C"] / e["Imax"] * (th - e["dTmax_27C"]) / th
    k = e["Imax"] * e["Vmax_27C"] * (th - e["dTmax_27C"]) / (2 * th * e["dTmax_27C"])
    qmax_model = s * th * e["Imax"] - 0.5 * e["Imax"] ** 2 * r
    return {"S_V_per_K": s, "R_ohm": r, "K_W_per_K": k, "Qmax_model_W": qmax_model, "Qmax_datasheet_W": e["Qmax_27C"]}


def cold_zone_conductances(p: StackParams = P) -> dict:
    """Linear heat-leak conductances [W/K] into the cold block/keeper (ASM coefficients)."""
    nom = nominal_stack(p)
    a_top = (p.cb_xy**2) * 1e-6
    a_side = 4 * p.cb_xy * nom["cb_t"] * 1e-6 + 2 * (p.keeper_w + p.keeper_l) * p.keeper_t * 1e-6
    a_exp = a_top + a_side
    h_n2 = 4.0
    g_pads = 4 * 0.25 * (math.pi / 4 * (p.pad_d * 1e-3) ** 2) / (p.pad_h * 1e-3)
    a_glass = math.pi / 4 * (2.05e-3**2 - 1.65e-3**2)
    g_glass = 2 * 1.1 * a_glass / 0.020
    g_flow = 10e-9 / 60 * 1000 * 4180                                    # 10 uL/min water (ASM)
    g_purge = p.purge_slpm / 60000 * 1.25 * 1040                         # upper bound: purge fully cooled
    gap = nom["window_bottom"] - nom["keeper_top"]
    g_window = 0.025 / (gap * 1e-3) * math.pi / 4 * (p.ledge_aperture_d * 1e-3) ** 2
    return {"area_exposed_m2": a_exp, "conv": h_n2 * a_exp, "pads": g_pads, "glass": g_glass, "flow": g_flow,
            "purge_upper": g_purge, "window": g_window, "eps_metal_ASM": MATERIALS[p.metal]["eps"]}


def cold_load_w(t_c: float, p: StackParams = P) -> float:
    g = cold_zone_conductances(p)
    ta = p.t_amb_c
    lin = (g["conv"] + g["pads"] + g["glass"] + g["flow"] + g["purge_upper"] + g["window"]) * (ta - t_c)
    rad = g["eps_metal_ASM"] * SIGMA * g["area_exposed_m2"] * ((ta + T0) ** 4 - (t_c + T0) ** 4)
    return lin + rad


def tec_operating_point(t_sample_c: float, p: StackParams = P, t_water_c: float | None = None, r_hot: float = 0.06) -> dict:
    """Current/voltage to hold the cold block at t_sample_c. r_hot: hot TIM + water block [K/W] (ASM 0.06).
    Cooling when t_sample < water temperature, heating (reversed polarity) otherwise."""
    tp = tec_params()
    s, r, k = tp["S_V_per_K"], tp["R_ohm"], tp["K_W_per_K"]
    tw = (p.t_water_c if t_water_c is None else t_water_c) + T0
    r_cold = p.tim_t * 1e-3 / (3.0 * (INPUTS["tec_ceramic"][0][0] * 1e-3) ** 2)   # grease k = 3 W/mK ASM
    q_load = cold_load_w(t_sample_c, p)                    # + heat into sample side (cooling), - heat out (heating)
    ts = t_sample_c + T0
    tb = tw
    mode = "cool" if ts < tw else "heat"
    current = volts = 0.0
    feasible = True
    for _ in range(60):
        if mode == "cool":
            tc = ts - q_load * r_cold                         # TEC cold face slightly colder than sample
            dt = tb - tc
            disc = (s * tc) ** 2 - 2 * r * (q_load + k * dt)
            if disc < 0:
                feasible = False
                break
            current = (s * tc - math.sqrt(disc)) / r
            qh = s * tb * current + 0.5 * current**2 * r - k * dt
            tb_new = tw + qh * r_hot
            volts = s * dt + current * r
        else:
            q_out = -q_load                                   # heat the sample side must supply
            tf = ts + q_out * r_cold
            dt = tf - tb
            disc = (s * tf) ** 2 + 2 * r * (q_out + k * dt)
            current = (-s * tf + math.sqrt(disc)) / r
            qb = s * tb * current - 0.5 * current**2 * r - k * dt  # absorbed from block side
            tb_new = tw - qb * r_hot
            volts = s * dt + current * r
        if abs(tb_new - tb) < 1e-6:
            tb = tb_new
            break
        tb = tb_new
    power = current * volts if feasible else float("nan")
    return {"t_sample_C": t_sample_c, "mode": mode, "load_W": round(q_load, 3), "feasible": feasible,
            "current_A": round(current, 3), "voltage_V": round(volts, 3), "power_W": round(power, 2),
            "within_limits_5p5A_15V": feasible and current <= 5.5 and volts <= 15.0,
            "block_side_C": round(tb - T0, 2)}


def min_temperature_at_current(i_lim: float = 5.5, p: StackParams = P, t_water_c: float | None = None) -> float:
    lo, hi = -80.0, p.t_water_c if t_water_c is None else t_water_c
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        op = tec_operating_point(mid, p, t_water_c)
        if op["feasible"] and op["current_A"] <= i_lim and op["voltage_V"] <= 15.0:
            hi = mid
        else:
            lo = mid
    return round(hi, 1)


def window_temperature(t_cold_c: float, p: StackParams = P, ledge_coupled: bool = False, heater_w: float = 0.0) -> float:
    """Lumped outer-window temperature. ledge_coupled=False is the conservative case (no conduction from the lid ledge)."""
    nom = nominal_stack(p)
    gap = (nom["window_bottom"] - nom["keeper_top"]) * 1e-3
    a_in = math.pi / 4 * (p.ledge_aperture_d * 1e-3) ** 2
    a_out = math.pi / 4 * (p.window_d * 1e-3) ** 2
    tm = 0.5 * (t_cold_c + p.t_amb_c) + T0
    eps_eff = 1 / (1 / 0.9 + 1 / MATERIALS[p.metal]["eps"] - 1)
    g_in = (0.025 / gap + 4 * SIGMA * tm**3 * eps_eff) * a_in
    g_out = 10.0 * a_out
    g_ledge = (0.2 / (p.ledge_t * 1e-3)) * (math.pi / 4 * ((p.window_d * 1e-3) ** 2 - (p.ledge_aperture_d * 1e-3) ** 2)) if ledge_coupled else 0.0
    return (g_in * t_cold_c + (g_out + g_ledge) * p.t_amb_c + heater_w) / (g_in + g_out + g_ledge)


def room_dew_point_c(p: StackParams = P) -> float:
    a, b = 17.62, 243.12
    g = math.log(p.rh_amb) + a * p.t_amb_c / (b + p.t_amb_c)
    return b * g / (a - g)


def window_heater_required_w(t_cold_c: float, margin_c: float = 3.0, p: StackParams = P) -> float:
    target = room_dew_point_c(p) + margin_c
    lo, hi = 0.0, 2.0
    if window_temperature(t_cold_c, p) >= target:
        return 0.0
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if window_temperature(t_cold_c, p, heater_w=mid) >= target:
            hi = mid
        else:
            lo = mid
    return round(hi, 4)


# --------------------------------------------------------------------------------------------
# Optical clearance
# --------------------------------------------------------------------------------------------
def optical_clearance(p: StackParams = P, slot_w: float | None = None) -> dict:
    """Unvignetted NA through the keeper slot (narrow direction) and ledge aperture, focus at capillary centre.
    Paraxial air-path geometry; refraction by the cylindrical capillary wall is NOT modelled."""
    nom = nominal_stack(p)
    sw = p.slot_w if slot_w is None else slot_w
    f = nom["capillary_center_ref"]
    h_bot = nom["cb_top"] - f
    h_top = nom["keeper_top"] - f
    half_top = sw / 2 + p.keeper_t * math.tan(math.radians(p.slot_chamfer_deg))
    tan_lim = min(sw / 2 / h_bot, half_top / h_top)
    na_slot = math.sin(math.atan(tan_lim))
    h_ledge = nom["ledge_bottom"] - f
    na_ledge = math.sin(math.atan(p.ledge_aperture_d / 2 / h_ledge))
    focal_shift = p.window_t * (1 - 1 / p.window_n)
    wd_required = nom["window_top"] + p.objective_tip_clearance - f - focal_shift
    return {
        "focus_z": round(f, 3), "slot_w": sw, "na_unvignetted_slot": round(na_slot, 3), "na_unvignetted_ledge": round(na_ledge, 3),
        "na_limit": round(min(na_slot, na_ledge), 3), "field_along_capillary_mm": p.slot_l,
        "objective_wd_required_mm": round(wd_required, 2),
        "objective_envelope_required": {
            "nose_max_d_mm_over_last_mm": [round(p.well_id_low - 1.0, 1), round(nom["bar_top"] - nom["window_top"] - p.objective_tip_clearance, 1)],
            "max_d_mm_above": round(p.well_id_high - 1.0, 1),
        },
        "slot_retains_capillary": sw < INPUTS["kimble_od"][0][0],
        "relative_raman_collection_vs_na0p5": round((min(na_slot, na_ledge) / 0.5) ** 2, 2),
    }


def slot_trade(p: StackParams = P) -> list:
    return [{"slot_w": w, **{k: v for k, v in optical_clearance(p, w).items() if k in ("na_limit", "slot_retains_capillary")}}
            for w in (1.2, 1.4, 1.6, 1.8)]


# --------------------------------------------------------------------------------------------
# Humidity / purge
# --------------------------------------------------------------------------------------------
def purge_performance(p: StackParams = P) -> dict:
    from mh100.calculations import moisture_balance as mb

    perim = 2 * ((48.0 - -30.0) + (38.0 + 3 - -42.0)) * 1e-3
    paths = [
        mb.slit_path("lid gasket (foam, 20 um effective)", 20e-6, perim, 3e-3),
        mb.slit_path("block side slits to open channel (2 x 0.25 mm)", 0.25e-3, 2 * 80e-3, 12e-3),
        mb.slit_path("capillary / TEC-lead notches (sealed, 0.5 mm2 residual)", 0.1e-3, 5e-3, 3e-3),
    ]
    rows = []
    for slpm in (0.1, 0.2, 0.5, 1.0):
        st = mb.layout_state(paths, slpm, t_amb_k=p.t_amb_c + T0, rh_amb=p.rh_amb, purge_ppmv=p.purge_ppmv)
        rows.append({"purge_slpm": slpm, "dp_Pa": round(st["dp_Pa"], 2), "dew_point_C": round(st["dew_point_C"], 1),
                     "Pe_min": round(st["Pe_min"], 2)})
    nom = nominal_stack(p)
    vol = (78.0 * 83.0 * (nom["lid_roof_under"] - 15.5)) * 1e-9 * 0.6   # 60 % free volume ASM
    from mh100.calculations.moisture_balance import conc_at_dew_point, purge_down_time_s, vapour_conc_kg_m3
    t_purge = purge_down_time_s(vol, p.purge_slpm, vapour_conc_kg_m3(p.t_amb_c + T0, p.rh_amb), conc_at_dew_point(-40.0, p.t_amb_c + T0), p.t_amb_c + T0)
    return {"paths": [x["name"] for x in paths], "table": rows, "free_volume_mL": round(vol * 1e6, 1),
            "purge_down_to_minus40C_s": round(t_purge, 0),
            "rule": "enclosure dew point <= cold-block setpoint - 5 C before cooling below room dew point"}


# --------------------------------------------------------------------------------------------
# Insert / clamp structural checks
# --------------------------------------------------------------------------------------------
def insert_checks(p: StackParams = P) -> dict:
    rails = INPUTS["rail_x"][0]
    edge = min(min(abs(x - r[0]), abs(r[1] - x)) for x in p.insert_xs for r in rails if r[0] <= x <= r[1]) - p.insert_hole_d / 2
    flange = INPUTS["flange_y"][0]
    under_support = all(flange[0] < y < flange[1] for y in p.insert_ys)
    load = nominal_stack(p)["spring_force_N"] + 10.0                        # spring + share of lid gasket (ASM)
    pullout_ASM = 400.0                                                     # N, M3 heat-set in PLA/PETG order of magnitude (ASM)
    return {"spring_force_per_insert_N": round(nominal_stack(p)["spring_force_N"], 2), "hole_d": p.insert_hole_d, "hole_depth": p.insert_hole_depth, "min_edge_distance_mm": round(edge, 3),
            "edge_distance_ok": edge >= 1.5 * p.insert_hole_d, "material_below_hole_mm": round(INPUTS["v5_top_z"][0] - p.insert_hole_depth, 2),
            "flange_under_inserts": under_support, "design_load_per_insert_N": load, "pullout_ASM_N": pullout_ASM,
            "pullout_margin": round(pullout_ASM / load, 1), "pattern_mm": [round(p.insert_xs[1] - p.insert_xs[0], 3), p.insert_ys[1] - p.insert_ys[0]],
            "pattern_center": [round(sum(p.insert_xs) / 2, 3), sum(p.insert_ys) / 2],
            "bar_deflection_mm": round(nominal_stack(p)["spring_force_N"] * ((p.insert_xs[1] - (p.axis_x + p.pad_dx))) ** 3 /
                                       (3 * 69000 * p.bar_w * p.bar_t**3 / 12), 4)}


def sensor_placement(p: StackParams = P) -> dict:
    """MP-2444 bore geometry relative to the capillary (V5 frame, mm)."""
    n = nominal_stack(p)
    z = 0.5 * (n["cb_bottom"] + n["cb_top"])
    tip_x = p.axis_x + p.groove_w / 2 + p.thermistor_wall
    return {"bore_d": p.thermistor_d, "bore_depth": round(p.thermistor_depth, 3), "entry": "+X face", "y": p.center_y + p.thermistor_y_offset,
            "z": round(z, 3), "tip_x": round(tip_x, 3), "copper_to_groove_mm": p.thermistor_wall,
            "tip_to_capillary_axis_mm": round(tip_x - p.axis_x, 3), "y_from_sample_centre_mm": p.thermistor_y_offset,
            "evidence": "CALC; probe length/diameter UR (confirm MP-2444 drawing >= bore depth)"}


def as_dict(p: StackParams = P) -> dict:
    return {**asdict(p), "thermistor_depth": p.thermistor_depth}
