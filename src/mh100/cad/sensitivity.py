"""Phase 4: one-at-a-time sensitivity of the CAD checks to the open dimensions. Run: python -m mh100.cad.sensitivity (CAD env).

For each case the full assembly is rebuilt and checked (interference, objective cone, 31 mm barrel envelope, cartridge lift) so the
table shows which open dimensions actually break the design, not just how derived numbers move.
"""
from __future__ import annotations

import json
import pathlib

import pandas as pd

from . import assembly as A, replacement as R
from .parameters import Params
from mh100.calculations import optics as o

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs" / "calculations"

CASES = [
    ("baseline", {}),
    ("od_scenario B", {"od_scenario": "B"}),
    ("frame_thickness 1.0", {"frame_thickness": 1.0}),
    ("frame_thickness 3.0", {"frame_thickness": 3.0}),
    ("lid_gap 2.0", {"enclosure_lid_gap": 2.0}),
    ("lid_thickness 3.0", {"enclosure_lid_thickness": 3.0}),
    ("cover_gap 0.3", {"cover_gap": 0.3}),
    ("cover_gap 1.0", {"cover_gap": 1.0}),
    ("cover 0.7 (collar limit with 0.5 window)", {"cover_thickness": 0.7}),
    ("cover 1.0", {"cover_thickness": 1.0}),
    ("window_length 36 (full 30 mm scan)", {"window_length": 36.0, "visible_length": 30.0}),
    ("window_length 45, visible 40", {"window_length": 45.0, "visible_length": 40.0, "cooled_length": 60.0}),
    ("window_width 5", {"window_width": 5.0}),
    ("cooled_length 30", {"cooled_length": 30.0, "visible_length": 20.0, "window_length": 24.0}),
    ("cooled_length 70", {"cooled_length": 70.0}),
    ("capillary_id 0.05", {"capillary_id": 0.050}),
    ("capillary_id 0.20", {"capillary_id": 0.200}),
    ("WD 3.76 (Edmund listing)", {"obj_wd_min": o.OBJ_WD_EDMUND_CONFLICT_MM[0]}),
    ("slots closed", {"enclosure_slot_open_top": False}),
    ("10x objective (WD 10.6, NA 0.25; Chen)", {"obj_wd_min": 10.6, "obj_na": 0.25}),
    ("imaging envelopes off", {"imaging_config": "none"}),
    ("PEEK screws", {"fastener_material": "peek"}),
    ("8 spacers 8x8x3", {"isolation_n": 8, "isolation_size": (8.0, 8.0, 3.0)}),
]


def evaluate(name, kw):
    p = Params(**kw)
    parts = A.build_parts(p)
    clr = A.clearance_summary(p, parts)
    return {
        "case": name,
        "interference_pairs": len(A.interference(parts)),
        "cone_vignetted_parts": len(A.cone_vignetting(p, parts)),
        "barrel_collisions": len(A.barrel_collisions(p, parts)),
        "lift_blocked_pieces": len(R.lift_sweep(parts)),
        "margin_to_front_plane_mm": round(clr["margin_to_front_plane"], 3),
        "margin_ok_vs_placeholder": clr["margin_to_front_plane"] >= p.obj_margin,
        "cover_retention_mm": round(p.cover_retention, 3),
        "cover_retained": p.cover_retention >= 0.5,
        "glass_in_path_mm": round(p.total_glass_in_path, 3),
        "glass_within_collar": p.total_glass_in_path <= o.OBJ_COVER_RANGE_MM[1],
        "scan_limit_frame_mm": round(p.scan_limit_frame, 2),
        "visible_length_mm": p.visible_length,
        "scan_ok": p.scan_limit_frame >= p.visible_length - 1e-9,
        "z_lid_top_mm": round(p.z_lid_top, 3),
        "z_front_lens_mm": round(p.z_front_lens, 3),
        "rail_length_mm": p.rail_length,
    }


def main():
    rows = []
    for name, kw in CASES:
        try:
            rows.append(evaluate(name, kw))
        except Exception as e:  # invalid parameter sets are results too
            rows.append({"case": name, "error": f"{type(e).__name__}: {e}"})
    df = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "cad_sensitivity.csv", index=False)
    pd.set_option("display.width", 250)
    print(df.drop(columns=[c for c in ("z_front_lens_mm", "rail_length_mm") if c in df]).to_string(index=False))
    return df


if __name__ == "__main__":
    main()
