"""MH-100 Path A: independent CONCEPT-ONLY monolithic cold spreader / T-rail.

Geometry-only research artifact, 2026-11-17. This is NOT a repository patch,
not an engineering release, not a pressure or TEC mounting qualification.

A 60 x 12 x 4 mm raised copper rib (same top geometry as MH100 Rev A rail)
sits integrally atop a 60 x 50 x 3 mm copper spreader. The 40 x 40 mm Tark TEC
contacts the full bottom of the spreader. Four potential M2 bolt locations are
on the side flanges, not through the capillary/rail/optical frame. The bolt-hole
positions are dimensional feasibility candidates, not fastener specifications.

Coordinate system: X capillary length, Y across, Z up; capillary axis z=0.
The module, hot plate, and screw envelopes are nonfunctional placeholders.

To generate:
 python mh100_pathA_coldspreader.py
Requires cadquery.
"""
from pathlib import Path
import cadquery as cq
import math

OUT = Path(__file__).resolve().parent
# Active rev_a.py figures, in mm (repo commit f571422)
RAIL_LENGTH = 60.0
RAIL_WIDTH = 12.0
RAIL_HEIGHT = 4.0
SPREADER_WIDTH = 50.0          # needs enclosure/insulation reassessment
SPREADER_LENGTH = 60.0
SPREADER_THICKNESS = 3.0        # illustrative only, structural thickness unqualified
TEC_WIDTH = 40.0
TEC_LENGTH = 40.0
TEC_HEIGHT = 3.81
HOT_PLATE_SIZE = (60.0, 50.0, 6.0)
BOLT_X = 27.0
BOLT_Y = 22.5
BOLT_HOLE_D = 2.2             # candidate M2 clearance, not a final bolt choice
BOLT_WASHER_D = 4.0
FINISHED_OD_MAX = 0.373
FINISHED_OD_NOM = 0.363
GROOVE_CLEARANCE = 0.05
GROOVE_WIDTH = FINISHED_OD_MAX + 2*GROOVE_CLEARANCE
Z_RAIL_TOP = -(FINISHED_OD_MAX/2 + GROOVE_CLEARANCE) + 0.6*FINISHED_OD_MAX
Z_RAIL_BOTTOM = Z_RAIL_TOP - RAIL_HEIGHT
Z_SPREAD_BOTTOM = Z_RAIL_BOTTOM - SPREADER_THICKNESS
Z_TEC_BOTTOM = Z_SPREAD_BOTTOM - TEC_HEIGHT
Z_HOT_BOTTOM = Z_TEC_BOTTOM - HOT_PLATE_SIZE[2]
Z_GROOVE_FLOOR = -FINISHED_OD_NOM/2


def bx(dx,dy,dz, cx=0,cy=0,cz=0):
    return cq.Workplane('XY').box(dx,dy,dz).translate((cx,cy,cz))


def build():
    spreader=bx(SPREADER_LENGTH,SPREADER_WIDTH,SPREADER_THICKNESS,
                cz=(Z_RAIL_BOTTOM+Z_SPREAD_BOTTOM)/2)
    rib=bx(RAIL_LENGTH,RAIL_WIDTH,RAIL_HEIGHT, cz=(Z_RAIL_BOTTOM+Z_RAIL_TOP)/2)
    copper=spreader.union(rib)
    # Lower rectangular U-floor of the capillary seat, matches repository's provisional slot model.
    groove=bx(RAIL_LENGTH+2,GROOVE_WIDTH,Z_RAIL_TOP-Z_GROOVE_FLOOR+2,
              cz=(Z_GROOVE_FLOOR+Z_RAIL_TOP+2)/2)
    copper=copper.cut(groove)
    # Rail-side PT100 pockets (3 locations), on the -Y face at mid-height.
    zmid=(Z_RAIL_TOP+Z_RAIL_BOTTOM)/2
    pocket_x=[-22.0,0.0,22.0]
    for x in pocket_x:
        # 1.7 mm = pocket diameter in repo CAD's cyl_y helper, not radius
        start_y=-RAIL_WIDTH/2-1
        end_y=-GROOVE_WIDTH/2-0.6
        cyl=cq.Solid.makeCylinder(1.7/2,end_y-start_y,
                 cq.Vector(x,start_y,zmid),cq.Vector(0,1,0))
        copper=copper.cut(cq.Workplane('XY').add(cyl))
    fastener_xy=[(sx*BOLT_X,sy*BOLT_Y) for sx in (-1,1) for sy in (-1,1)]
    for x,y in fastener_xy:
        hole=cq.Workplane('XY').center(x,y).circle(BOLT_HOLE_D/2).extrude(SPREADER_THICKNESS+2).translate((0,0,Z_SPREAD_BOTTOM-1))
        copper=copper.cut(hole)
    tec=bx(TEC_LENGTH,TEC_WIDTH,TEC_HEIGHT,cz=(Z_SPREAD_BOTTOM+Z_TEC_BOTTOM)/2)
    hot=bx(*HOT_PLATE_SIZE,cz=(Z_TEC_BOTTOM+Z_HOT_BOTTOM)/2)
    for x,y in fastener_xy:
        hole=cq.Workplane('XY').center(x,y).circle(BOLT_HOLE_D/2).extrude(HOT_PLATE_SIZE[2]+2).translate((0,0,Z_HOT_BOTTOM-1))
        hot=hot.cut(hole)
    # Real thin-wall capillary envelope: reference only, NOT 3D printable.
    cap=cq.Workplane('YZ').circle(FINISHED_OD_NOM/2).extrude(110,both=True).translate((0,0,0))
    cap=cap.cut(cq.Workplane('YZ').circle(.100/2).extrude(111,both=True))
    return copper,tec,hot,cap,fastener_xy


def checks(fastener_xy):
    # Verified geometric (nominal) edge clearances; no structural safety factor claimed.
    r_h=BOLT_HOLE_D/2
    r_w=BOLT_WASHER_D/2
    min_tec_to_hole=min(math.hypot(max(abs(x)-TEC_LENGTH/2,0), max(abs(y)-TEC_WIDTH/2,0))-r_h for x,y in fastener_xy)
    min_washer_to_flange=min(SPREADER_LENGTH/2-abs(x)-r_w for x,y in fastener_xy)
    min_washer_to_flange=min(min_washer_to_flange,min(SPREADER_WIDTH/2-abs(y)-r_w for x,y in fastener_xy))
    pt100_x=[-22,0,22]
    min_side_signal_to_washer=min(abs(x-x_pt)-r_w-.8 for x,y in fastener_xy if y<0 for x_pt in pt100_x)
    assert min_tec_to_hole>0, 'Bolt intersects TEC footprint'
    assert min_washer_to_flange>=0, 'Washer extends outside copper spreader'
    assert min_side_signal_to_washer>0, 'Bolt envelope overlaps negative-Y sensor cable at same Z projection'
    return {'min_tec_to_bolt_hole_mm':min_tec_to_hole,
            'min_washer_edge_ligament_mm':min_washer_to_flange,
            'min_planar_clearance_to_negY_pt100_cable_mm':min_side_signal_to_washer,
            'total_z_stack_addition_mm':SPREADER_THICKNESS,
            'new_hot_plate_width_mm':HOT_PLATE_SIZE[1],
            'remaining_internal_shell_y_clearance_per_side_mm':(62.0-SPREADER_WIDTH)/2,
            'rail_z_top_mm':Z_RAIL_TOP,
            'spreader_z_bottom_mm':Z_SPREAD_BOTTOM,
            'hot_plate_z_bottom_mm':Z_HOT_BOTTOM,
            }


def export():
    copper,tec,hot,cap,holes=build()
    for name,obj in [('01_copper_T_spreader',copper),('02_Tark_TEC_ENVELOPE_ONLY',tec),('03_hot_plate_ENVELOPE_ONLY',hot),('04_capillary_ENVELOPE_NOT_FOR_PRINT',cap)]:
        cq.exporters.export(obj,str(OUT/(name+'.step')))
        if not name.startswith('04'):
            cq.exporters.export(obj,str(OUT/(name+'.stl')),tolerance=0.01)
    assembly=cq.Assembly(name='MH100_PathA_EXPLORATORY')
    assembly.add(copper,name='MONOLITHIC_COPPER_T_RAIL',color=cq.Color(0.80,0.45,0.25))
    assembly.add(tec,name='TARK_40x40_TEC_REFERENCE',color=cq.Color(0.90,0.90,0.85))
    assembly.add(hot,name='HOT_PLATE_REFERENCE_NOT_COOLANT_READY',color=cq.Color(0.55,0.60,0.64))
    assembly.add(cap,name='GLASS_CAPILLARY_REFERENCE',color=cq.Color(0.52,0.85,0.94,0.5))
    assembly.save(str(OUT/'MH100_PathA_exploratory_assembly.step'))
    return checks(holes)


if __name__=='__main__':
    import json
    result=export()
    (OUT/'geometry_check.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
