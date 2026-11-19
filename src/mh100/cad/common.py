"""Shared CAD helpers. cadquery is imported lazily so the calculation package never requires it."""
from __future__ import annotations

from dataclasses import dataclass, field

import cadquery as cq

MATERIALS = {  # name: (rgb, alpha)
    "aluminium": ((0.72, 0.74, 0.78), 1.0),
    "copper": ((0.85, 0.50, 0.30), 1.0),
    "stainless": ((0.55, 0.57, 0.62), 1.0),
    "peek": ((0.86, 0.76, 0.42), 1.0),
    "insulation": ((0.93, 0.90, 0.55), 0.85),
    "tec": ((0.20, 0.22, 0.30), 1.0),
    "fused_silica": ((0.55, 0.80, 1.00), 0.35),
    "borosilicate": ((0.68, 0.88, 0.94), 0.38),
    "teflon_af": ((0.95, 0.95, 0.95), 0.45),
    "optical_glass": ((0.60, 0.92, 1.00), 0.30),
    "enclosure_polymer": ((0.70, 0.85, 0.75), 0.25),
    "sensor": ((0.85, 0.15, 0.15), 1.0),
    "tubing": ((0.45, 0.45, 0.50), 1.0),
}


@dataclass
class Part:
    name: str
    wp: "cq.Workplane"
    material: str
    role: str                     # structure | thermal | optical | fluidic | sensor | enclosure | reference
    transparent: bool = False     # optical element: allowed inside the objective cone
    provisional: bool = False
    notes: str = ""

    @property
    def color(self):
        return MATERIALS[self.material][0]

    @property
    def alpha(self):
        return MATERIALS[self.material][1]

    @property
    def volume(self):
        return float(self.wp.val().Volume())

    def bbox(self):
        b = self.wp.val().BoundingBox()
        return (b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax)


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cyl_x(x0, x1, y, z, d):
    """Cylinder along X from x0 to x1, axis through (y, z), diameter d."""
    return cq.Workplane("YZ").center(y, z).circle(d / 2).extrude(x1 - x0).translate((x0, 0, 0))


def cyl_y(y0, y1, x, z, d):
    return cq.Workplane("XZ").center(x, z).circle(d / 2).extrude(-(y1 - y0)).translate((0, y0, 0))


def cyl_z(z0, z1, x, y, d):
    return cq.Workplane("XY").center(x, y).circle(d / 2).extrude(z1 - z0).translate((0, 0, z0))


def tube_x(x0, x1, y, z, d_out, d_in):
    return cyl_x(x0, x1, y, z, d_out).cut(cyl_x(x0 - 1, x1 + 1, y, z, d_in))


def overlap_volume(a, b) -> float:
    try:
        r = a.intersect(b)
        vals = r.vals()
        if not vals:
            return 0.0
        return float(sum(v.Volume() for v in vals))
    except Exception:
        return 0.0
