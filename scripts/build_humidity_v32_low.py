"""Generate V3.2 LOW HEIGHT humidity upper, from the actual V3-B upper STEP.

This is a geometric dry-fit / optical-sweep trial. Its external top is reduced
from Z~55.0 to Z=49.5 mm (5.5 mm). Lower frame, V2 window datum, clamping
features at Z<=46.0 and printed main body are NOT modified.

IMPORTANT: clipping the existing tall upper roof can open the enclosure and
change its purge/condensation behavior. This version MUST NOT be treated as
sealed, functional humidity control or an operational reactor.
"""
from __future__ import annotations
import json
from pathlib import Path
import cadquery as cq

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"outputs/kimble_stack_v3/humidity_case/step/humidity_v3_B_removable_upper_FIT_ONLY.step"
LOWER=ROOT/"outputs/kimble_stack_v3/humidity_case/step/humidity_v3_B_lower_frame_FIT_ONLY.step"
OUT=ROOT/"outputs/kimble_stack_v3/humidity_case_v32_low"
TOP_Z_MM=49.5
LOWER_FRAME_BOTTOM_Z_MM=17.5
SPLIT_Z_MM=40.0
PROTECTED_TOP_Z_MM=46.0
BASE_NAME="humidity_v3_2_B_LOW_32mm_UPPER_FIT_ONLY"

def volume(w):
    if not w.solids().size(): return 0.0
    return sum(s.Volume() for s in w.solids().vals())

def bounds(w):
    b=w.val().BoundingBox()
    return [round(x,4) for x in (b.xmin,b.xmax,b.ymin,b.ymax,b.zmin,b.zmax)]

def halfspace(z0,z1):
    return (cq.Workplane("XY").box(200,220,z1-z0,centered=(True,True,False))
            .translate((9,-2,z0)))

def build():
    if not SOURCE.is_file() or not LOWER.is_file():
        raise FileNotFoundError("Committed V3-B STEP sources required")
    upper=cq.importers.importStep(str(SOURCE))
    lower=cq.importers.importStep(str(LOWER))
    original_bounds=bounds(upper)
    lower_bounds=bounds(lower)
    if abs(original_bounds[5]-55)>0.1 or abs(lower_bounds[5]-40)>0.1:
        raise RuntimeError("V3-B source dimensions changed: re-review geometry")
    # Intersect with upper-height envelope, no new invented holes, fittings,
    # windows, roofs or attachment features. Preserve all material below Z46.
    modified=upper.intersect(halfspace(-10,TOP_Z_MM))
    if volume(modified)<=0 or not modified.val().isValid():
        raise RuntimeError("V3.2 upper CAD invalid or empty")
    kept_region=halfspace(-10,PROTECTED_TOP_Z_MM)
    original_low=upper.intersect(kept_region)
    modified_low=modified.intersect(kept_region)
    removed_lower=volume(original_low.cut(modified_low))
    added_lower=volume(modified_low.cut(original_low))
    if removed_lower>0.001 or added_lower>0.001:
        raise AssertionError("Z <= 46 protected zone changed")
    new_bounds=bounds(modified)
    if max(abs(x-y) for x,y in zip(original_bounds[:4],new_bounds[:4]))>0.1:
        raise AssertionError("Enclosure external XY footprint changed")
    if abs(new_bounds[5]-TOP_Z_MM)>0.03:
        raise AssertionError("Height reduction failed")
    if abs(bounds(lower)[5]-SPLIT_Z_MM)>0.1:
        raise AssertionError("Original unmodified lower frame is not the expected model")

    OUT.mkdir(parents=True,exist_ok=True)
    cq.exporters.export(modified,str(OUT/(BASE_NAME+".step")))
    cq.exporters.export(modified,str(OUT/(BASE_NAME+".stl")),tolerance=0.015,angularTolerance=0.1)
    info={
      "status":"DRY_FIT_ONLY__LOW_PROFILE_NOT_SEALED_NOT_OPERATIONAL_NONPRESSURIZED",
      "source":str(SOURCE.relative_to(ROOT)),
      "kept_lower":str(LOWER.relative_to(ROOT)),
      "upper_stl":BASE_NAME+".stl",
      "upper_step":BASE_NAME+".step",
      "preferred_pair":"unchanged V3-B lower frame + new V3.2 low-height upper",
      "original_upper_bbox_mm":original_bounds,
      "new_upper_bbox_mm":new_bounds,
      "lower_original_bbox_mm":lower_bounds,
      "original_total_enclosure_height_mm":round(original_bounds[5]-LOWER_FRAME_BOTTOM_Z_MM,3),
      "new_total_enclosure_height_mm":round(new_bounds[5]-LOWER_FRAME_BOTTOM_Z_MM,3),
      "top_height_reduction_mm":round(original_bounds[5]-new_bounds[5],3),
      "protected_all_geometry_at_or_below_z_mm":PROTECTED_TOP_Z_MM,
      "changed_volume_mm3":round(volume(upper)-volume(modified),3),
      "protected_geometry_removed_mm3":round(removed_lower,5),
      "protected_geometry_added_mm3":round(added_lower,5),
      "v2_optical_window_bottom_z_mm":31.31,
      "v2_optical_window_top_z_mm":32.31,
      "warnings":[
          "Height chosen as a 5.5-mm reduction trial, not certified microscope clearance",
          "Truncating roof may expose/open humidity enclosure; requires redesigned seal and purge lid",
          "Objective and camera obstruction not physically measured",
          "Spring top/standoff nominal near Z45.5; direct clash test still required",
          "No retaining screws, qualified gasket or purge leak measurement",
          "No methane pressure operation or powered TEC operation approved",
          "Print-slicing and physical fit must be independently verified"
      ]
    }
    (OUT/"MANIFEST_V3_2_LOW_HEIGHT_FIT_ONLY.json").write_text(json.dumps(info,indent=2))
    print(json.dumps(info,indent=2))

if __name__=="__main__":
    build()
