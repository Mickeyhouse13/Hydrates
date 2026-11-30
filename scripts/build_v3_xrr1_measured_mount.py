"""Evidence-based mounting holes cut in the SQUARE PART of the original body.

No XRR1/M measurements, inferred screw positions or unchecked center offsets.
This generator is optional: all existing FIT_ONLY STLs remain unchanged.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import cadquery as cq

ROOT = Path(__file__).resolve().parents[1]
V2_STEP = ROOT / "outputs/kimble_stack_v2/step/platform_v2.step"
# The existing XRR1 trial underside disc is NOT a final attachment interface.
SQUARE_X=(-42.0,60.0)
SQUARE_Y=(-44.0,58.0)
RECEIVER_Y=(-77.0,-44.0)
OUT = ROOT / "outputs/kimble_stack_v3/verified_mount_trial"

def parse_evidence(data: dict):
    if data.get("stage_model") != "XRR1":
        raise ValueError("Only imperial XRR1 is accepted; XRR1/M is NOT interchangeable")
    if data.get("source_type") not in ("manufacturer_imperial_drawing", "owner_measured"):
        raise ValueError("Missing imperial-model source type")
    if not data.get("source_reference") or data.get("verified") is not True:
        raise ValueError("Measured or manufacturer-issued evidence and verification required")
    if data.get("axis_verified") is not True:
        raise ValueError("The rotor axis relative to the body must be physically verified")
    if not isinstance(data.get("stage_axis_body_xy_mm"), list) or len(data["stage_axis_body_xy_mm"]) != 2:
        raise ValueError("Stage-axis XY relative to existing printed body required")
    if not data.get("thread_spec") or not 0 < float(data.get("engagement_mm", 0)) <= 8:
        raise ValueError("Imperial thread and manufacturer-supported engagement required")
    xy = data.get("hole_centres_rotor_xy_mm")
    if not isinstance(xy, list) or len(xy) < 3:
        raise ValueError("At least three rotor hole coordinates required")
    holes = [tuple(float(v) for v in point) for point in xy]
    if any(len(h) != 2 for h in holes) or len(set(holes)) != len(holes):
        raise ValueError("Finite distinct XY hole coordinates required")
    if not all(math.isfinite(v) for p in holes for v in p):
        raise ValueError("Hole coordinates must be finite")
    a, b, c = holes[:3]
    if abs((b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])) < 1e-5:
        raise ValueError("Hole pattern cannot be collinear")
    d=float(data.get("clearance_d_mm",0))
    if not 2.5 <= d <= 7:
        raise ValueError("Clearance hole diameter must be specified, 2.5..7 mm")
    if any(math.hypot(x,y)+d/2>=40.5 for x,y in holes):
        raise ValueError("Hole extends outside the nominal Ø81 mm rotating stage")
    origin=tuple(map(float,data["stage_axis_body_xy_mm"]))
    if len(origin)!=2 or not all(math.isfinite(v) for v in origin):
        raise ValueError("Invalid rotor axis coordinate")
    return holes,d,origin

def build(data: dict):
    holes,d,(cx,cy)=parse_evidence(data)
    # The printed square remains the ONLY editable zone.
    # The current locating spigot is provisionally centered at (9,7);
    # refusing to drill at another center prevents fake fit confirmation.
    if abs(cx-9.0)>0.01 or abs(cy-7.0)>0.01:
        raise ValueError("Rotor center differs from the V3 trial boss center; regenerate body first")
    if not V2_STEP.is_file():
        raise FileNotFoundError(V2_STEP)
    body=cq.importers.importStep(str(V2_STEP))
    original=body
    # This is a pilot fit artifact, NOT a mounting approval: check all
    # counterbores, screw-head/washer seats and optical/thermal clearances.
    for x,y in holes:
        px,py=x+cx,y+cy
        if not (-42<px-d/2 and px+d/2<60 and -44<py-d/2 and py+d/2<58):
            raise ValueError("A mounting hole crosses the preserved square-body region")
        # Pilot bore confined to square-region lower mounting web, never
        # through the 19-mm high optical/cooling hardware stack.
        depth=float(data.get("square_mount_web_thickness_mm",0))
        if not 1.5<=depth<=6.0 or data.get("square_mount_web_measured") is not True:
            raise ValueError("Measure local square-body mounting-web thickness before cutting pilot bores")
        bore=cq.Workplane("XY").workplane(offset=-0.1).center(px,py).circle(d/2).extrude(depth+0.1)
        body=body.cut(bore)
    # Geometrically prove no solids were removed or added in the receiver.
    receiver_mask=(cq.Workplane("XY").box(102,33,100,centered=(True,True,False))
                   .translate((9,-60.5,-10)))
    before_receiver=original.intersect(receiver_mask)
    after_receiver=body.intersect(receiver_mask)
    if before_receiver.cut(after_receiver).val().Volume()>0.001 or after_receiver.cut(before_receiver).val().Volume()>0.001:
        raise ValueError("Protected elongated chiller receiver geometry changed")
    if not body.val().isValid():
        raise ValueError("Resulting CAD is invalid")
    OUT.mkdir(parents=True,exist_ok=True)
    base="platform_v3_SQUARE_ONLY_XRR1_MEASURED_HOLES_FIT_ONLY"
    cq.exporters.export(body,str(OUT/(base+".stl")),tolerance=0.02,angularTolerance=0.14)
    cq.exporters.export(body,str(OUT/(base+".step")))
    report={
        "status":"FIT_ONLY_NOT_MOUNT_QUALIFIED_NOT_PRESSURE_RATED",
        "source":"outputs/kimble_stack_v2/step/platform_v2.step",
        "changed_region":"SQUARE_BODY_ONLY",
        "elongated_receiver":"GEOMETRY_PRESERVED_BY_CAD_BOOLEAN_COMPARISON",
        "verified_evidence":{k:data[k] for k in ("stage_model","source_type","source_reference","thread_spec","engagement_mm")},
        "rotor_holes_xy":holes,
        "rotor_axis_body_xy_mm":[cx,cy],
        "critical_checks_pending":["mounting screws and load spreading","wall thickness around bores",
            "counterbore seating","objective turret and lid","hose sweep during rotation",
            "XRR1 fine adjust/locking access","coolant load and TEC retention"]
    }
    (OUT/"MOUNT_EVIDENCE_FIT_ONLY.json").write_text(json.dumps(report,indent=2))
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verified-xrr1",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(build(json.loads(a.verified_xrr1.read_text())),indent=2))

if __name__=="__main__":
    main()
