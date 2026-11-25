"""Build low-profile humidity-case V3 print-fit CAD from original Rev B lid geometry.

Preserves V2 sample/window Z via separate committed window_carrier_v2 STEP.
Three geometry trials: A single-piece, B separable low skirt + removable upper,
C recessed objective-well upper rim. These are NONFUNCTIONAL dry-fit prototypes.

Run:
  python scripts/build_humidity_case_v3.py

CAVEAT: seal and objective clearances are unverified. No pressure use.
"""
from __future__ import annotations

import json
import pathlib
import cadquery as cq

ROOT=pathlib.Path(__file__).resolve().parents[1]
SOURCE=ROOT/"outputs/kimble_stack_revb/step/lid_PRINT.step"
V2_CARRIER=ROOT/"outputs/kimble_stack_v2/step/window_carrier_v2.step"
OUT=ROOT/"outputs/kimble_stack_v3/humidity_case"
AX,CY=9.0,-2.0
SPLIT_Z=40.0  # provisional, above clamp bars z=36.51; below upper standoff zone
WINDOW_BOTTOM_V2=31.31
WINDOW_TOP_V2=32.31
# Original lid's window ledge belongs to Rev B (z 32.01..33.21).
# Clear it for the separate V2 carrier at the V2 datum.
ORIGINAL_LEDGE_CLEAR_RADIUS=6.65
FIT_ONLY="DRY_FIT_ONLY_NONPRESSURIZED_NOT_SEALED_NOT_FOR_LAB_OPERATION"


def limits(shape):
    b=shape.val().BoundingBox()
    return [round(v,3) for v in (b.xmin,b.xmax,b.ymin,b.ymax,b.zmin,b.zmax)]


def solids(body):
    """Normalize STEP import to a CadQuery workplane."""
    return cq.Workplane("XY").add(body.val())


def cylinder(x,y,r,z0,z1):
    return cq.Workplane("XY").workplane(offset=z0).center(x,y).circle(r).extrude(z1-z0)


def cut_rev_b_ledge(lid):
    # Cut the obsolete original window ledge and retain external sealing wall.
    bore=cylinder(AX,CY,ORIGINAL_LEDGE_CLEAR_RADIUS,30.8,34.6)
    return lid.cut(bore)


def trim_objective_rim(lid, rim_top):
    # Remove only high central well wall above rim_top.
    # Limit to R<=21.2, so the external 78x83 frame and bolt bosses stay untouched.
    outer=cylinder(AX,CY,21.2,rim_top,57.0)
    inner=cylinder(AX,CY,18.2,rim_top-0.1,57.1)
    return lid.cut(outer.cut(inner))


def halfspace(z0,z1):
    return cq.Workplane("XY").box(200,220,z1-z0,centered=(True,True,False)).translate((9,-2,z0))


def write(shape,name):
    if shape.val().Volume()<=0 or not shape.val().isValid():
        raise ValueError(f"Invalid or empty CAD: {name}")
    cq.exporters.export(shape,str(OUT/"step"/(name+".step")))
    cq.exporters.export(shape,str(OUT/"stl"/(name+".stl")),tolerance=0.02,angularTolerance=0.14)
    return {"bbox_mm":limits(shape),"volume_mm3":round(shape.val().Volume(),2),"step":"step/"+name+".step","stl":"stl/"+name+".stl"}


def build():
    OUT.joinpath("step").mkdir(parents=True,exist_ok=True)
    OUT.joinpath("stl").mkdir(parents=True,exist_ok=True)
    if not SOURCE.is_file() or not V2_CARRIER.is_file():
        raise FileNotFoundError("Must preserve committed Rev B lid and V2 optical carrier STEP")
    existing=cq.importers.importStep(str(SOURCE))
    carrier=cq.importers.importStep(str(V2_CARRIER))
    lid=cut_rev_b_ledge(existing)
    # A: single-piece lowered objective-well rim; rest of the sealing skirt unchanged.
    a=trim_objective_rim(lid,43.0)
    # B: preferred removable upper: interface split and replaceable trial flat gasket.
    # No seal joint qualification; two split solids must be aligned and fastened after fit.
    b_lo=lid.intersect(halfspace(10,SPLIT_Z))
    b_hi=trim_objective_rim(lid,41.5).intersect(halfspace(SPLIT_Z,60))
    # A 0.6-mm flat sealing gasket prototype around the perimeter; dimensions unverified.
    gasket=(cq.Workplane("XY").workplane(offset=SPLIT_Z-0.3)
            .center(AX,CY).rect(76,81).rect(69,74).extrude(0.6))
    # C: alternative deeper clearance around the turret while retaining original outer walls.
    c=trim_objective_rim(lid,39.0)
    parts={
        "humidity_v3_A_single_lid_FIT_ONLY":a,
        "humidity_v3_B_lower_frame_FIT_ONLY":b_lo,
        "humidity_v3_B_removable_upper_FIT_ONLY":b_hi,
        "humidity_v3_B_trial_gasket_FIT_ONLY":gasket,
        "humidity_v3_C_recessed_well_FIT_ONLY":c,
        "humidity_v3_V2_window_carrier_REFERENCE":carrier,
    }
    results={name:write(shape,name) for name,shape in parts.items()}
    manifest={
        "status":FIT_ONLY,
        "design":"A low-profile one-piece; B two-piece; C deeper objective-well recess",
        "preferred":"B for capillary servicing, pending optical and humidity seal checks",
        "source_lid":str(SOURCE.relative_to(ROOT)),
        "v2_carrier":str(V2_CARRIER.relative_to(ROOT)),
        "original_source_lid_bbox_mm":limits(existing),
        "v2_window_bottom_z_mm":WINDOW_BOTTOM_V2,
        "v2_window_top_z_mm":WINDOW_TOP_V2,
        "split_plane_z_mm":SPLIT_Z,
        "not_verified":["objective tip/rotation clearance","capillary/window collisions",
                        "perimeter split-gasket sealing and purge leakage",
                        "window heater electrical and adhesion",
                        "screw access/retention","dew-point performance","printer slicing",
                        "pressure qualification"],
        "no_changes_to":["platform_v2 main body","elongated chiller receiver",
                         "TEC/water-block receiver","KIMBLE sleeve alignment"],
        "parts":results,
    }
    (OUT/"MANIFEST_V3_HUMIDITY_FIT_ONLY.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print(json.dumps({"output":str(OUT),"parts":results},indent=2))


if __name__=="__main__":
    build()
