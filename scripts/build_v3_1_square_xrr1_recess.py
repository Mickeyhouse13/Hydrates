"""V3.1 square-main-body-only XRR1 rotating-disc fit trial.

Creates a shallow circular FEMALE relief on the underside of the EXISTING V2
printed square (not the chiller receiver). XRR1 rotating disc nominal diameter
is 81.0 mm. Printed clearance +0.4 mm DIAMETRAL is an explicit trial assumption,
not an as-measured or manufacturer-approved fit. No inferred screw holes.

Preserves exactly all existing material beyond Y=-44 mm and at Z>=2 mm.
This is NOT an operational mounting or pressure-qualified assembly.
"""
from __future__ import annotations

import json
from pathlib import Path
import cadquery as cq

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"outputs/kimble_stack_v2/step/platform_v2.step"
OUT=ROOT/"outputs/kimble_stack_v3/xrr1_square_recess_v31"
SQUARE_X=(-42.0,60.0)
SQUARE_Y=(-44.0,58.0)
RECEIVER_Y=(-77.0,-44.0)
CENTER=(9.0,7.0)  # Derived from the source square envelope; physical axis offset still unverified.
XRR1_DISC_DIAMETER_MM=81.0
PRINT_FIT_DIAMETRAL_CLEARANCE_MM=0.4  # Explicit trial assumption, not manufacturer tolerance
RELIEF_DIAMETER_MM=XRR1_DISC_DIAMETER_MM+PRINT_FIT_DIAMETRAL_CLEARANCE_MM
RELIEF_DEPTH_MM=1.5
RETAINED_UPPER_DATUM_Z_MM=2.0
NAME="main_body_V3_1_SQUARE_ONLY_XRR1_D81p4_RECESS_FIT_ONLY"

def bounds(shape):
    bb=shape.val().BoundingBox()
    return [round(v,4) for v in (bb.xmin,bb.xmax,bb.ymin,bb.ymax,bb.zmin,bb.zmax)]

def volume(shape):
    return shape.val().Volume()

def make():
    if not SOURCE.is_file(): raise FileNotFoundError(SOURCE)
    original=cq.importers.importStep(str(SOURCE))
    if not original.val().isValid(): raise RuntimeError("Source STEP is invalid")
    x,y=CENTER
    radius=RELIEF_DIAMETER_MM/2
    if not (x-radius>SQUARE_X[0] and x+radius<SQUARE_X[1] and
            y-radius>SQUARE_Y[0] and y+radius<SQUARE_Y[1]):
        raise RuntimeError("Cut must remain entirely within square body footprint")
    # The XY disc touches the underside. No disc or add-on adapter is fused.
    relief=(cq.Workplane("XY").workplane(offset=-0.01)
            .center(x,y).circle(radius).extrude(RELIEF_DEPTH_MM+0.01))
    result=original.cut(relief)
    if not result.val().isValid(): raise RuntimeError("Recess breaks CAD validity")
    removed=volume(original)-volume(result)
    if removed<=1.0: raise RuntimeError("No real underside material removed: need inspect body geometry")
    # The entire elongated receiver Y<-44, all Z, must be precisely unchanged.
    receiver_mask=(cq.Workplane("XY").box(102,33,100,centered=(True,True,False))
                   .translate((9,-60.5,-20)))
    orig_receiver=original.intersect(receiver_mask)
    new_receiver=result.intersect(receiver_mask)
    receiver_loss=volume(orig_receiver.cut(new_receiver))
    receiver_gain=volume(new_receiver.cut(orig_receiver))
    if receiver_loss>0.001 or receiver_gain>0.001:
        raise RuntimeError(f"PROTECTED CHILLER RECEIVER CHANGED: loss {receiver_loss}, gain {receiver_gain} mm3")
    # Protected optical/sample zone must be geometrically unchanged at Z>=2mm.
    upper_mask=(cq.Workplane("XY").box(300,300,100,centered=(True,True,False))
                .translate((9,-2,RETAINED_UPPER_DATUM_Z_MM)))
    upper_loss=volume(original.intersect(upper_mask).cut(result))
    if upper_loss>0.001: raise RuntimeError(f"Upper body modified by {upper_loss:.4f} mm3")
    if any(abs(a-b)>0.01 for a,b in zip(bounds(original),bounds(result))):
        raise RuntimeError("Existing overall envelope unexpectedly changed")
    OUT.mkdir(parents=True,exist_ok=True)
    cq.exporters.export(result,str(OUT/(NAME+".step")))
    cq.exporters.export(result,str(OUT/(NAME+".stl")),tolerance=0.015,angularTolerance=0.1)
    report={
        "part":NAME,"status":"PRINT_FIT_TRIAL_ONLY__NO_ROTOR_BOLT_HOLES__NOT_OPERATIONAL",
        "source":str(SOURCE.relative_to(ROOT)),
        "edited_region":"original printed square underside only",
        "protected_receiver":"elongated original Y[-77,-44] physically unchanged by boolean comparison",
        "xrr1_rotor_diameter_mm":XRR1_DISC_DIAMETER_MM,
        "provisional_print_diametral_clearance_mm":PRINT_FIT_DIAMETRAL_CLEARANCE_MM,
        "trial_recess_diameter_mm":RELIEF_DIAMETER_MM,
        "trial_recess_depth_mm":RELIEF_DEPTH_MM,
        "assumed_center_xy_mm":list(CENTER),
        "original_bbox_mm":bounds(original),"new_bbox_mm":bounds(result),
        "removed_material_mm3":round(removed,3),
        "protected_receiver_loss_mm3":round(receiver_loss,6),
        "protected_receiver_gain_mm3":round(receiver_gain,6),
        "upper_loss_mm3":round(upper_loss,6),
        "not_verified":["rotor axis from photographs","true rotor interface profile/clearance",
                        "imperial tapped hole pattern","mechanical retention","lower web remaining thickness",
                        "objective clearance","hose torque","Bambu slicing","pressurized operation"],
        "stl":NAME+".stl","step":NAME+".step"
    }
    (OUT/"V3_1_SQUARE_ONLY_MANIFEST.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))

if __name__=="__main__":make()
