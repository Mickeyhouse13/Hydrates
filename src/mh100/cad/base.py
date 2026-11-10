"""9.1 Structural base: 120 x 70 x 8 mm preliminary envelope (not manufacturer-derived)."""
from .common import Part, box, cyl_z
from . import cartridge


def build(p):
    L, W, T = p.base
    z1, z0 = p.z_base_top, p.z_base_bottom
    wp = box(-L / 2, L / 2, -W / 2, W / 2, z0, z1)
    # microscope-stage mounting interface placeholders: 4 x M3 clearance holes near the corners (provisional)
    for sx in (-1, 1):
        for sy in (-1, 1):
            wp = wp.cut(cyl_z(z0 - 1, z1 + 1, sx * (L / 2 - 4.0), sy * (W / 2 - 4.0), 3.4))
    if p.thermal_topology == "T2":
        for c in cartridge.seat_cuts(p):           # kinematic cone and vee seats for the cartridge adjusters
            wp = wp.cut(c)
    elif p.isolation_n > 0 and p.fastener_material != "none":
        for (x, y) in p.isolation_positions:       # blind clearance holes for the isolation fasteners
            wp = wp.cut(cyl_z(z1 - p.fastener_embed, z1 + 1, x, y, p.fastener_hole_d))
    return [Part("base", wp, "aluminium", "structure", provisional=True,
                 notes="preliminary envelope; mounting holes are placeholders; stage interface not defined")]
