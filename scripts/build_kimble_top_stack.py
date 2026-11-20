"""KIMBLE cold cap for the standalone PlatformV5 stack (separate, removable part).

Geometry is set by the physically tested parts (UR 2026-11-20), never the reverse:
  * connector-sleeve bore: dia 2.2 mm, centre 17.0 mm above sleeve base (from both sleeve STLs)
  * sleeves sit on the V5 floor z = 11.0  ->  capillary centreline z = 28.0, x = 9.0, along V5 Y
  * water block 12.0 mm (VP nominal) on the channel floor -> block top z = 23.0
  * Marlow TR060-6.5-40 on the block: 4.04 mm (-01/-01S) or 3.91 mm (-01L/-01LS lapped)

The capillary therefore rests on (or within ~0.15 mm of) the TEC cold face. The cold cap
sits on the TEC and wraps the upper half of the capillary in an underside groove; a top
viewing slot narrower than the capillary OD gives the top camera access to the liquid.

Run with the CadQuery environment:  .venv-cad/Scripts/python.exe scripts/build_kimble_top_stack.py
Status: PLANNING_ONLY.
"""
from __future__ import annotations

import argparse
import json
import pathlib

import cadquery as cq

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "kimble_top_stack"

# --- tested / published inputs ---------------------------------------------------------
V5_FLOOR_Z = 11.0                  # ED, PlatformV5 mesh
SLEEVE_BORE_D = 2.2                # ED, both sleeve STLs
SLEEVE_BORE_CENTER_ABOVE_BASE = 17.0
AXIS_X = 9.0                       # ED, channel/sleeve centre
BLOCK_THICKNESS = 12.0             # VP, retailer nominal, no tolerance
BLOCK_Y = (-42.0, 38.0)            # ASM placement against closed channel end (owner photo)
TEC_CERAMIC = 40.13                # MP
TEC_THICKNESS = {"-01/-01S": 4.04, "-01L/-01LS (lapped)": 3.91}  # MP
KIMBLE_OD = {"min": 1.9, "ref": 2.05, "max": 2.2}  # MP-derived K1, unverified
KIMBLE_ID_MIN = 1.5
GLASS_E_PA = 63e9                  # borosilicate, handbook
GLASS_ALLOW_PA = 7e6               # conservative design stress for annealed glass (ASM)

# --- cold-cap design parameters ----------------------------------------------------------
SELECTED_TEC = "-01L/-01LS (lapped)"
CAP_XY = 40.0
CAP_T = 4.0
GROOVE_W = 2.4                     # covers max OD 2.2 + 0.1 radial
GROOVE_CLEAR_ABOVE_CAPILLARY = 0.15
SLOT_W = 1.4                       # < ID min 1.5 and < OD min 1.9: retains capillary, views liquid
SLOT_L = 12.0
VIEW_POCKET = (6.0, 16.0, 1.0)     # top relief for objective cone (W, L, depth)
THERMISTOR_D = 2.5                 # ASM: MP-2444 probe diameter to be confirmed
THERMISTOR_DEPTH = 14.0
THERMISTOR_OFFSET_Y = 6.0
PRELOAD_PAD = (15.0, 3.0, 0.4)     # 4 locating dimples for clamp screws: (offset, dia, depth)


def stack_heights(tec_key: str) -> dict:
    cap_center = V5_FLOOR_Z + SLEEVE_BORE_CENTER_ABOVE_BASE
    tec_top = V5_FLOOR_Z + BLOCK_THICKNESS + TEC_THICKNESS[tec_key]
    out = {"capillary_center_z": cap_center, "tec_top_z": round(tec_top, 3), "per_od": {}}
    for name, od in KIMBLE_OD.items():
        bottom = cap_center - od / 2
        gap = round(bottom - tec_top, 3)  # >0 clearance, <0 capillary pushed up by TEC
        out["per_od"][name] = {"od": od, "capillary_bottom_z": round(bottom, 3), "gap_to_tec": gap}
    return out


def glass_bend_stress(interference_mm: float, span_mm: float, od_mm: float) -> float:
    """Fixed-guided beam: sigma = 6 E c delta / L^2 (capillary clamped in sleeve, lifted at TEC edge)."""
    if interference_mm <= 0:
        return 0.0
    return 6 * GLASS_E_PA * (od_mm / 2e3) * (interference_mm / 1e3) / (span_mm / 1e3) ** 2


def build_cold_cap(tec_top: float, cap_center: float) -> cq.Workplane:
    block_cy = sum(BLOCK_Y) / 2
    groove_top = cap_center + KIMBLE_OD["max"] / 2 + GROOVE_CLEAR_ABOVE_CAPILLARY
    groove_depth = groove_top - tec_top
    cap = (cq.Workplane("XY").workplane(offset=tec_top)
           .center(AXIS_X, block_cy).rect(CAP_XY, CAP_XY).extrude(CAP_T)
           .edges("|Z").fillet(1.0))
    groove = (cq.Workplane("XY").workplane(offset=tec_top)
              .center(AXIS_X, block_cy).rect(GROOVE_W, CAP_XY + 2).extrude(groove_depth))
    slot = (cq.Workplane("XY").workplane(offset=tec_top)
            .center(AXIS_X, block_cy).slot2D(SLOT_L, SLOT_W, angle=90).extrude(CAP_T + 1))
    pocket = (cq.Workplane("XY").workplane(offset=tec_top + CAP_T - VIEW_POCKET[2])
              .center(AXIS_X, block_cy).slot2D(VIEW_POCKET[1], VIEW_POCKET[0], angle=90).extrude(VIEW_POCKET[2] + 1))
    therm_z = tec_top + CAP_T / 2 + 0.3
    thermistor = (cq.Workplane("YZ").workplane(offset=AXIS_X + CAP_XY / 2 - THERMISTOR_DEPTH)
                  .center(block_cy + THERMISTOR_OFFSET_Y, therm_z).circle(THERMISTOR_D / 2).extrude(THERMISTOR_DEPTH + 1))
    pads = (cq.Workplane("XY").workplane(offset=tec_top + CAP_T - PRELOAD_PAD[2])
            .pushPoints([(AXIS_X + sx * PRELOAD_PAD[0], block_cy + sy * PRELOAD_PAD[0]) for sx in (-1, 1) for sy in (-1, 1)])
            .circle(PRELOAD_PAD[1] / 2).extrude(PRELOAD_PAD[2] + 1))
    return cap.cut(groove).cut(slot).cut(pocket).cut(thermistor).cut(pads), groove_depth, therm_z


def marlow_capability() -> dict:
    """Ideal single-stage estimate from datasheet Qmax/dTmax at Imax (hot side 27 C, dry N2)."""
    qmax, dtmax, th = 61.0, 76.0, 27.0
    rows = []
    for q in (0.0, 2.0, 5.0, 10.0):
        dt = dtmax * (1 - q / qmax)
        rows.append({"heat_load_W": q, "ideal_cold_side_C": round(th - dt, 1)})
    return {"datasheet": {"Imax_A": 6.5, "Vmax_V_at_27C": 15.8, "dTmax_C_at_27C": 76, "Qmax_W_at_27C": 61, "R_ac_ohm": 2.1},
            "ideal_cold_side_at_Imax": rows,
            "note": "Ideal datasheet line; real cold side is warmer by interface and water-block resistance. Plan on about -20 to -30 C "
                    "until measured."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tec", default=SELECTED_TEC, choices=list(TEC_THICKNESS))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    heights = {key: stack_heights(key) for key in TEC_THICKNESS}
    sel = heights[args.tec]
    cap, groove_depth, therm_z = build_cold_cap(sel["tec_top_z"], sel["capillary_center_z"])
    cq.exporters.export(cap, str(OUT / "kimble_cold_cap.step"))
    cq.exporters.export(cap, str(OUT / "kimble_cold_cap.stl"), tolerance=0.02, angularTolerance=0.1)

    span = (-22.0) - (-42.5)  # inlet sleeve inner face to TEC ceramic edge (V5 frame), ASM
    stress = {key: {name: round(glass_bend_stress(-v["gap_to_tec"], span, v["od"]) / 1e6, 1)
                    for name, v in h["per_od"].items()} for key, h in heights.items()}
    bb = cap.val().BoundingBox()
    report = {
        "release_state": "PLANNING_ONLY",
        "selected_tec": f"TR060-6.5-40{args.tec.split()[0].split('/')[-1]}",
        "stack_heights_mm": heights,
        "glass_bend_stress_MPa_if_tec_lifts_capillary": stress,
        "glass_allowable_MPa_ASM": GLASS_ALLOW_PA / 1e6,
        "cold_cap": {
            "material": "copper C110 (alt. 6061-T6 aluminium)",
            "bbox_mm": [round(v, 3) for v in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)],
            "groove_w_mm": GROOVE_W, "groove_depth_mm": round(groove_depth, 3),
            "view_slot_mm": [SLOT_W, SLOT_L], "view_slot_retains_capillary": SLOT_W < KIMBLE_OD["min"],
            "view_slot_vs_id_min": SLOT_W <= KIMBLE_ID_MIN,
            "thermistor_bore": {"dia_mm": THERMISTOR_D, "depth_mm": THERMISTOR_DEPTH, "z_mm": round(therm_z, 3),
                                "note": "MP-2444 probe diameter ASM - confirm before machining"},
            "optical_axis_ASM": "slot centred on TEC/block centre; confirm against M-013",
        },
        "marlow_tr060_6_5_40": marlow_capability(),
        "controller_requirements": {
            "type": "bipolar (heat/cool) linear or PWM PID - Marlow cautions against ON/OFF",
            "min_current_A": 6.5, "min_voltage_V": 16.0,
            "recommended_limits": {"current_A": 5.5, "voltage_V": 15.0},
            "existing": "TE Technology RS485 PID (model unidentified) + MP-2444 thermistor; TC-720 (20 A/28 V) or TC-36-25 class both cover this TEC",
        },
        "humidity_control": {
            "method": "dry N2 purge into sealed lid + dew-point sensor; enclosure dew point must stay below cold-cap setpoint by >= 5 C",
            "status": "lid/purge part pending hold-down decision",
        },
        "pressure": "KIMBLE glass path is NONPRESSURIZED only; pressurised methane hydrate requires the fused-silica cartridge.",
        "open_items": [
            "Measure water-block thickness and TEC suffix: capillary-to-TEC gap is within +/-0.15 mm and sets glass bending stress.",
            "Confirm MP-2444 probe diameter and controller model/limits.",
            "Clamp/lid hold-down: PlatformV5 has no fastener points (mesh genus 0).",
            "Printed parts near the cap: limit heating setpoint (PLA softens ~55 C) or print in PETG/ASA/PC.",
        ],
    }
    (OUT / "kimble_top_stack_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("stack_heights_mm", "glass_bend_stress_MPa_if_tec_lifts_capillary")}, indent=1))
    print(json.dumps(report["cold_cap"], indent=1))


if __name__ == "__main__":
    main()
