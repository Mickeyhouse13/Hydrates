"""MH-100 Rev B custom-stage cartridge sizing + tolerance sensitivity (ECR §5/§6; CAP500 removed).

The Rev B correction removes the Linkam CAP500 as a design constraint: MH-100 now has its own
heating/cooling stage designed AROUND the selected KIMBLE glass capillary and the HORIBA
microscopy/Raman equipment. So the question is no longer "does the glass tube fit the old 0.363 mm
silica groove" (it does not, and that is fine) — it is "what must the CUSTOM stage/cartridge provide
for this tube, and how do those requirements move across the manufacturer OD tolerance range."

This module computes, parametrically from a ``CapillaryPlatform``:
  * the cartridge seating the custom stage must provide (groove width, seat depth) for the tube;
  * the OPTICAL/mechanical requirements that are RETAINED from the microscope side (objective
    front-lens clearance, observation-window span) — these still bound the design even without
    CAP500; and
  * a tolerance-sensitivity sweep across the manufacturer OD range (1.9–2.2 mm for K1, midpoint
    2.05 mm), per the ECR's request to use the range for sensitivity studies.

Geometric frame (``parameters``): z = 0 is the capillary centreline at mid cooled length; the tube is
assumed centred on the optical axis (z = 0), so the tube top is at z = +OD/2.

This is a sizing/clearance assessment from PUBLISHED-UNVERIFIED dimensions, not a measurement and not
a redesign of OCC geometry. Glass pressure integrity and any fitting seal stay BLOCKED (ECR §13).
"""
from __future__ import annotations

from .parameters import Params
from .revb_capillary import CapillaryPlatform


def _od_points(platform: CapillaryPlatform):
    lo, hi = platform.od_range_mm
    mid = round(0.5 * (lo + hi), 3)
    return {"od_min": lo, "od_mid": mid, "od_max": hi}


def _requirements_at(od: float, p: Params, seat_clearance_mm: float) -> dict:
    R = od / 2.0
    obj_clearance = p.z_front_lens - R
    return {
        "od_mm": round(od, 3),
        "groove_width_needed_mm": round(od + 2.0 * seat_clearance_mm, 3),
        "seat_half_depth_mm": round(R, 3),
        "objective_front_lens_clearance_mm": round(obj_clearance, 3),
        "objective_margin_ok": obj_clearance >= p.obj_margin,
        "window_width_spans_od": od <= p.window_width,
    }


def custom_stage_sizing(platform: CapillaryPlatform, p: Params | None = None,
                        seat_clearance_mm: float = 0.10) -> dict:
    """Custom-stage cartridge requirements + OD tolerance-sensitivity for a capillary platform (ECR §5/§6)."""
    p = p or Params()
    pts = _od_points(platform)
    sweep = {k: _requirements_at(od, p, seat_clearance_mm) for k, od in pts.items()}

    # Retained microscope-side requirements must hold across the whole OD range.
    objective_ok_all = all(sweep[k]["objective_margin_ok"] for k in sweep)
    window_ok_all = all(sweep[k]["window_width_spans_od"] for k in sweep)

    # How much bigger the custom seating is vs the old silica groove (scale of the cartridge change).
    groove_growth = round(sweep["od_max"]["groove_width_needed_mm"] - p.groove_width, 3)

    return {
        "platform": platform.summary(),
        "cap500_constraint": "REMOVED — custom MH-100 stage designed around this tube (ECR §1,§5)",
        "seat_clearance_mm": seat_clearance_mm,
        "od_tolerance_sweep": sweep,
        "retained_requirements": {
            "objective_front_lens_clearance_ok_across_range": objective_ok_all,
            "observation_window_spans_od_across_range": window_ok_all,
            "note": "objective working distance, FOV, optical access and thermal control are retained "
                    "requirements even with CAP500 removed (ECR §1)",
        },
        "custom_stage_implications": {
            "groove_width_growth_vs_silica_mm": groove_growth,
            "message": "the custom stage must seat a ~{:.2f} mm tube (vs the 0.363 mm silica): the "
                       "cartridge groove, rail seat and thermal-contact geometry are a redesign, not a "
                       "scale — which is expected and is now in scope (CAP500 removed).".format(pts["od_mid"]),
        },
        "status": "parametric sizing from PUBLISHED-UNVERIFIED manufacturer dimensions; confirm by "
                  "receiving inspection. Pressure/seal qualification BLOCKED (ECR §13).",
    }
