"""Lid seal: O-ring groove in the shell rim with a flush gasket loop, and split silicone plugs sealing the capillary in the open-top end notches
(lower half on the shell, upper half carried by the lid). Concept geometry only: compression, material, leak rate and the penetration seals are
NOT designed; the gasket is flush so it does not use the stack-height budget."""
from __future__ import annotations

from .common import Part, box, cyl_x


def _geom(p):
    ex, ey = p.base[0] - 2 * p.enclosure_inset, p.base[1] - 2 * p.enclosure_inset
    return ex, ey


def _loop(p, z0, z1, wall=None):
    ex, ey = _geom(p)
    g_w, g_d = p.gasket_groove
    w = p.enclosure_wall if wall is None else wall
    a = (w - g_w) / 2                      # distance from the outer face to the groove
    outer = box(-ex / 2 + a, ex / 2 - a, -ey / 2 + a, ey / 2 - a, z0, z1)
    inner = box(-ex / 2 + a + g_w, ex / 2 - a - g_w, -ey / 2 + a + g_w, ey / 2 - a - g_w, z0 - 1, z1 + 1)
    return outer.cut(inner)


def groove(p):
    """Solid to subtract from the shell top rim. V0.2, 2026-11-17: uses enclosure_rim_wall (the shell's
    local, thicker rim-band wall -- see enclosure.py build()), not the plain enclosure_wall, so the groove
    sits centred in the wall it is ACTUALLY cut into and leaves a printable margin on each side (was 0.4 mm
    centred in the thin 2.0 mm wall; now ~1.4 mm centred in the 4.0 mm rim boss)."""
    z1 = p.z_lid_bottom
    return _loop(p, z1 - p.gasket_groove[1], z1 + 0.1, wall=p.enclosure_rim_wall)


def build(p):
    ex, ey = _geom(p)
    z1 = p.z_lid_bottom
    parts = []
    ring = _loop(p, z1 - p.gasket_groove[1], z1, wall=p.enclosure_rim_wall)   # must match groove()'s rim wall to actually fit the slot it seats in
    for sgn in (-1, 1):                    # keep the ring clear of the end-wall notches (y within +/-2.5 of the capillary)
        ring = ring.cut(box(sgn * ex / 2 - 3, sgn * ex / 2 + 3, -2.5, 2.5, z1 - 3, z1 + 1))
    parts.append(Part("lid_gasket", ring, "insulation", "enclosure", provisional=True,
                      notes="flush O-ring/gasket loop in the shell rim groove (compression, material and leak rate NOT designed); interrupted at the capillary notches, where the split plugs seal"))
    bore = p.finished_od_max + 0.1
    w = p.enclosure_wall
    for sgn, tag in ((-1, "inlet"), (1, "outlet")):
        x0, x1 = (-ex / 2, -ex / 2 + w) if sgn < 0 else (ex / 2 - w, ex / 2)
        lower = box(x0, x1, -1.95, 1.95, -2.0, 0.0).cut(box(x0 - 1, x1 + 1, -bore / 2, bore / 2, -bore / 2, 0.1))      # square-bottom groove (clears the tube bounding box)
        upper = box(x0, x1, -1.95, 1.95, 0.0, z1).cut(box(x0 - 1, x1 + 1, -bore / 2, bore / 2, -0.1, bore / 2))
        parts.append(Part(f"notch_seal_lower_{tag}", lower, "insulation", "enclosure", provisional=True,
                          notes="silicone/foam half plug with a capillary half-groove, seated in the shell notch; leaves the cartridge liftable"))
        parts.append(Part(f"notch_seal_upper_{tag}", upper, "insulation", "enclosure", provisional=True,
                          notes="upper half plug carried by the lid; removed with the lid"))
    return parts
