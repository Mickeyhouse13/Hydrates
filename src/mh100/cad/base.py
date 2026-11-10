"""9.1 Structural base: 120 x 70 x 8 mm preliminary envelope (not manufacturer-derived)."""
from .common import Part, box, cyl_z


def build(p):
    L, W, T = p.base
    z1, z0 = p.z_base_top, p.z_base_bottom
    wp = box(-L / 2, L / 2, -W / 2, W / 2, z0, z1)
    # microscope-stage mounting interface placeholders: 4 x M3 clearance holes near the corners (provisional)
    for sx in (-1, 1):
        for sy in (-1, 1):
            wp = wp.cut(cyl_z(z0 - 1, z1 + 1, sx * (L / 2 - 4.0), sy * (W / 2 - 4.0), 3.4))
    return [Part("base", wp, "aluminium", "structure", provisional=True,
                 notes="preliminary envelope; mounting holes are placeholders; stage interface not defined")]
