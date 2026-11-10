"""9.2 / 9.6 Thermal stack: cold rail (grooved), TEC envelope, heat-rejection interface, insulation, PT100 sensors.

TEC and heat-rejection parts are generic ENVELOPES. No Peltier module is selected (README 9.2).
The groove is sized from the larger finished-OD bound of the chosen OD scenario and is PROVISIONAL.
"""
from .common import Part, box, cyl_x, cyl_y, cyl_z
from . import penetrations


def build(p):
    parts = []
    L = p.rail_length
    # cold rail with U-groove along X (partial contact: capillary NOT glued, NOT fully embedded)
    rail = box(-L / 2, L / 2, -p.rail_width / 2, p.rail_width / 2, p.z_rail_bottom, p.z_rail_top)
    groove = box(-L / 2 - 1, L / 2 + 1, -p.groove_width / 2, p.groove_width / 2, p.z_groove_bottom, p.z_rail_top + 1)
    rail = rail.cut(groove)
    # PT100 pockets (3 mm from groove side, along Y from the -Y side, mid-thickness) at inlet / middle / outlet of cooled length
    zs = (p.z_rail_top + p.z_rail_bottom) / 2
    sensor_x = (-p.cooled_length / 2 + 3.0, 0.0, p.cooled_length / 2 - 3.0)
    for x in sensor_x:
        rail = rail.cut(cyl_y(-p.rail_width / 2 - 1, -p.groove_width / 2 - 0.6, x, zs, 1.7))
    parts.append(Part("cold_rail", rail, "copper", "thermal", provisional=True,
                      notes="60 x 12 x 4 starting geometry; groove provisional (OD unconfirmed); partial-contact groove"))
    for i, x in enumerate(sensor_x):
        y_in = -p.groove_width / 2 - 0.6
        s = cyl_y(-p.rail_width / 2 - 4.0, y_in, x, zs, 1.5)
        parts.append(Part(f"pt100_{('inlet', 'mid', 'outlet')[i]}", s, "sensor", "sensor", provisional=True,
                          notes="PT100 envelope near the capillary; measures rail, NOT fluid temperature; wiring omitted"))
    tx, ty, tz = p.tec_size
    parts.append(Part("tec_envelope", box(-tx / 2, tx / 2, -ty / 2, ty / 2, p.z_tec_bottom, p.z_rail_bottom), "tec", "thermal",
                      provisional=True, notes="generic envelope; module not selected; cooling power unknown"))
    hx, hy, hz = p.heat_block
    heat = box(-hx / 2, hx / 2, -hy / 2, hy / 2, p.z_heat_bottom, p.z_tec_bottom)
    if p.isolation_n > 0 and p.fastener_material != "none":
        for (x, y) in p.isolation_positions:
            heat = heat.cut(cyl_z(p.z_heat_bottom - 1, p.z_heat_bottom + p.fastener_embed, x, y, p.fastener_hole_d))
    parts.append(Part("heat_rejection_block", heat, "aluminium", "thermal", provisional=True,
                      notes="placeholder for liquid/air heat sink; interface to be designed; the hot-side heat path to a sink is NOT yet designed"))
    ix, iy = p.insulation_outer
    if p.isolation_n > 0:
        # PEEK spacers (with fastener holes) and simplified screws carry the cooled assembly; the rest of the gap is AIR
        sa, sb, sl = p.isolation_size
        for i, (x, y) in enumerate(p.isolation_positions, start=1):
            sp = box(x - sa / 2, x + sa / 2, y - sb / 2, y + sb / 2, p.z_ins_bottom, p.z_heat_bottom)
            if p.fastener_material != "none":
                sp = sp.cut(cyl_z(p.z_ins_bottom - 1, p.z_heat_bottom + 1, x, y, p.fastener_hole_d))
                mat = {"stainless": "stainless", "titanium": "stainless", "peek": "peek", "nylon": "peek"}[p.fastener_material]
                parts.append(Part(f"isolation_fastener_{i}",
                                  cyl_z(p.z_ins_bottom - p.fastener_embed + 0.3, p.z_heat_bottom + p.fastener_embed - 0.3, x, y, p.fastener_d),
                                  mat, "structure", provisional=True,
                                  notes=f"simplified {p.fastener_material} screw: a PARALLEL thermal bridge across the spacer (thermal_phase4c.md)"))
            parts.append(Part(f"isolation_spacer_{i}", sp, "peek", "thermal", provisional=True,
                              notes="PEEK (k about 0.29 W/m.K baseline, grade to verify); parametric concept size, not finalized"))
    else:
        plate = box(-ix / 2, ix / 2, -iy / 2, iy / 2, p.z_ins_bottom, p.z_heat_bottom)
        parts.append(Part("insulation_plate", plate, "insulation", "thermal", provisional=True, notes="material not selected"))
    lat = box(-ix / 2, ix / 2, -iy / 2, iy / 2, p.z_heat_bottom, p.z_rail_top)
    lat = lat.cut(box(-hx / 2, hx / 2, -hy / 2, hy / 2, p.z_heat_bottom - 0.1, p.z_rail_bottom))
    lat = lat.cut(box(-L / 2, L / 2, -p.rail_width / 2, p.rail_width / 2, p.z_rail_bottom - 0.1, p.z_rail_top + 0.1))
    # capillary relief channel along the full insulation length (insulation extends beyond the rail ends)
    lat = lat.cut(box(-ix / 2 - 1, ix / 2 + 1, -p.groove_width / 2, p.groove_width / 2, p.z_groove_bottom, p.z_rail_top + 1))
    # sensor wiring pockets (diameter 2.4 mm) from the rail side to the outer -Y face
    for x in sensor_x:
        lat = lat.cut(cyl_y(-iy / 2 - 1, -p.rail_width / 2 + 0.1, x, zs, 2.4))
    for c in penetrations.insulation_channels(p):               # hot-side strap channel and TEC lead holes
        lat = lat.cut(c)
    parts.append(Part("insulation_lateral", lat, "insulation", "thermal", provisional=True,
                      notes="surrounds TEC, heat block and rail; sensor wiring slots omitted"))
    return parts
