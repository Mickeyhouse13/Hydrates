"""Generate print-fit V3 variants from the EXISTING KIMBLE V2 main body.

This does not redesign the elongated chiller receiver or upper optical features.
The square region's provisional circular locating spigot is a *fit coupon*:
NO screw holes, no positive attachment, not load-bearing, no approval to operate.
After exact XRR1 rotating-top geometry and hole coordinates are confirmed, the
separate fastening operation must be implemented and verified before use.

Usage:
    python scripts/build_platform_v3_xrr1.py
    python scripts/build_platform_v3_xrr1.py --center-x 9 --center-y 7 --sizes 78.5 79.5 80.5

Generated artifacts: outputs/kimble_stack_v3/step and stl.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import cadquery as cq

ROOT = pathlib.Path(__file__).resolve().parents[1]
V2_STEP = ROOT / "outputs/kimble_stack_v2/step/platform_v2.step"
OUT = ROOT / "outputs/kimble_stack_v3"
BASELINE_BOUNDS = (-42.0, 60.0, -77.0, 58.0, 0.0, 19.0)
# The prior CAD outer envelope is X [-42,60], Y [-77,58].
# The *candidate* square region is Y [-44,58], X [-42,60].
# Its centre is X=9, Y=7; requires owner verification on the real part.
SQUARE_CENTRE_PROVISIONAL = (9.0, 7.0)
# 81mm rotary platform is a published nominal envelope, not a measured mating surface.
DEFAULT_PRINT_DIAMETERS = (78.5, 79.5, 80.5)


def extent(shape):
    bb = shape.val().BoundingBox()
    return (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax)


def check_upper_preserved(before, after, z=1.0, tol=0.01):
    """Checks no material was REMOVED at/above z, including chiller-receiver region."""
    # Performing boolean cut on the original shape is an invalid redesign.
    if before.cut(after).val().Volume() > tol:
        raise AssertionError("V2 material removed: chiller/main-body preservation failed")
    if after.val().isValid() is False:
        raise AssertionError("CAD solid invalid")


def build_variant(body, center_x, center_y, diameter, boss_depth=2.0, overlap=0.4):
    if diameter <= 0 or boss_depth <= 0 or overlap <= 0:
        raise ValueError("Positive fit geometry required")
    if diameter > 80.5:
        raise ValueError("Fit coupon exceeds experimental envelope; measure XRR1 before enlarging")
    if not (-42 <= center_x - diameter/2 and center_x + diameter/2 <= 60):
        raise ValueError("Spigot would extend beyond protected square X envelope")
    if not (-44 <= center_y - diameter/2 and center_y + diameter/2 <= 58):
        raise ValueError("Spigot would extend beyond protected square Y envelope")
    base_z = extent(body)[4]
    boss = (cq.Workplane("XY").workplane(offset=base_z - boss_depth)
            .center(center_x, center_y).circle(diameter/2).extrude(boss_depth+overlap))
    result = body.union(boss)
    if not result.val().isValid():
        raise AssertionError("V3 union did not form a valid solid")
    check_upper_preserved(body, result)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--center-x", type=float, default=SQUARE_CENTRE_PROVISIONAL[0])
    ap.add_argument("--center-y", type=float, default=SQUARE_CENTRE_PROVISIONAL[1])
    ap.add_argument("--sizes", type=float, nargs="+", default=list(DEFAULT_PRINT_DIAMETERS))
    args = ap.parse_args()
    if not V2_STEP.exists():
        raise SystemExit(f"Missing committed V2 CAD source: {V2_STEP}")
    body = cq.importers.importStep(str(V2_STEP))
    if not body.val().isValid():
        raise SystemExit("V2 STEP geometry invalid")
    original = extent(body)
    (OUT / "step").mkdir(parents=True, exist_ok=True)
    (OUT / "stl").mkdir(parents=True, exist_ok=True)
    results = {}
    for diameter in args.sizes:
        variant = build_variant(body, args.center_x, args.center_y, diameter)
        tag = f"d{diameter:.1f}".replace(".", "p")
        name = f"platform_v3_xrr1_FIT_ONLY_{tag}"
        cq.exporters.export(variant, str(OUT / "step" / f"{name}.step"))
        cq.exporters.export(variant, str(OUT / "stl" / f"{name}.stl"),
                            tolerance=0.015, angularTolerance=0.1)
        results[name] = {
            "stl": f"stl/{name}.stl", "step": f"step/{name}.step",
            "diameter_mm": diameter, "boss_depth_mm": 2.0,
            "body_original_volume_mm3": round(body.val().Volume(), 3),
            "new_volume_mm3": round(variant.val().Volume(), 3),
            "bbox_mm": [round(x, 3) for x in extent(variant)],
            "status": "PRINT_FIT_ONLY; NOT MOUNTABLE; NO XRR1 SCREW HOLES",
        }
    manifest = {
        "source": "outputs/kimble_stack_v2/step/platform_v2.step",
        "original_bbox_mm": original,
        "mount_xy_assumed_mm": [args.center_x, args.center_y],
        "mount_datum": "centre of inferred square portion, NEEDS PHYSICAL VERIFICATION",
        "geometry_change": "ADDITIVE underside disc only; elongated chiller receiver and V2 upper geometry unchanged",
        "not_approved_for_use": ["no verified mounting bolt pattern", "no mechanical retention",
                                 "no structural load/cooling qualification", "no pressure qualification"],
        "variants": results,
    }
    (OUT / "MANIFEST_V3_FIT_ONLY.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
