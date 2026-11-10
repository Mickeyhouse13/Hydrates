"""Removable capillary cartridge (T2): rail + two PEEK end carriers + three ball-end adjusters on a kinematic (cone / vee / flat) seat set in the base.

The carriers butt against the rail end faces and carry the rail independently of the TEC; the TEC is only a thermal path (the liquid cold plate is
spring-loaded up against it). Concept geometry: the capillary groove, ferrules, pressure seals, clamp fasteners and preload springs' force are NOT
designed (finished OD unconfirmed). Positions, seat angles and sizes are parameters (cart_*). Not fabrication-ready.
"""
from __future__ import annotations

import math

import cadquery as cq

from .common import Part, box, cyl_z


def _block_box(p, sgn):
    bx, by = p.cart_block
    x0, x1 = (p.rail_length / 2, p.rail_length / 2 + bx) if sgn > 0 else (-(p.rail_length / 2 + bx), -p.rail_length / 2)
    return x0, x1


def insulation_cuts(p):
    """Footprints to subtract from the lateral insulation (T2 only)."""
    if p.thermal_topology != "T2":
        return []
    by = p.cart_block[1]
    z0 = min(p.cart_block_bottom, p.z_heat_bottom) - 0.3
    return [box(*_block_box(p, s), -by / 2 - 0.3, by / 2 + 0.3, z0, p.z_rail_top + 0.1) for s in (-1, 1)]


def seat_cuts(p):
    """Cone and vee seats to subtract from the base (T2 only); the third support rests on the flat base top."""
    if p.thermal_topology != "T2":
        return []
    d = p.cart_seat_depth
    ztop = p.z_base_top
    cuts = []
    (xc, yc, _, _), (xv, yv, _, _), _flat = p.cart_adjusters
    cone = cq.Solid.makeCone(0.0, d + 0.1, d + 0.1, pnt=cq.Vector(xc, yc, ztop - d), dir=cq.Vector(0, 0, 1))
    cuts.append(cq.Workplane("XY").add(cone))
    L = 8.0
    pts = [(-(d + 0.1), ztop + 0.1), (0.0, ztop - d), (d + 0.1, ztop + 0.1)]
    vee = cq.Workplane("YZ").polyline(pts).close().extrude(L).translate((-L / 2, 0, 0))
    ang = math.degrees(math.atan2(yv - yc, xv - xc))            # groove axis points at the cone seat
    vee = vee.rotate((0, 0, 0), (0, 0, 1), ang).translate((xv, yv, 0))
    cuts.append(vee)
    return cuts


def build(p):
    if p.thermal_topology != "T2":
        return []
    parts = []
    by = p.cart_block[1]
    z0, z1 = p.cart_block_bottom, p.z_rail_top
    adj = p.cart_adjusters
    for sgn, tag in ((-1, "inlet"), (1, "outlet")):
        x0, x1 = _block_box(p, sgn)
        blk = box(x0, x1, -by / 2, by / 2, z0, z1)
        blk = blk.cut(box(x0 - 1, x1 + 1, -p.groove_width / 2, p.groove_width / 2, p.z_groove_bottom, z1 + 1))     # capillary relief channel
        for (x, y, kind, zc) in adj:
            if x0 <= x <= x1:
                blk = blk.cut(cyl_z(z0 - 1, z1 - p.cart_adjuster_top_gap + 0.5, x, y, p.cart_adjuster_d + 0.2))       # threaded-insert hole (clearance model)
        parts.append(Part(f"cartridge_end_{tag}", blk, "peek", "structure", provisional=True,
                          notes="PEEK end carrier butted to the rail end face (clamp fasteners omitted); carries the rail on kinematic adjusters, independent of the TEC; "
                                "capillary clearance channel only: groove/ferrule/seal NOT designed"))
    for i, (x, y, kind, zc) in enumerate(adj, start=1):
        screw = cyl_z(zc, z1 - p.cart_adjuster_top_gap, x, y, p.cart_adjuster_d)
        ball = cq.Workplane("XY").add(cq.Solid.makeSphere(p.cart_ball_r, cq.Vector(x, y, zc), angleDegrees1=-90, angleDegrees2=90))
        parts.append(Part(f"cartridge_adjuster_{i}", screw.union(ball), "peek", "structure", provisional=True,
                          notes=f"ball-end adjuster resting in a {'90 deg cone seat (3 DOF)' if kind == 'cone' else '90 deg vee groove aimed at the cone (2 DOF)' if kind == 'vee' else 'flat (1 DOF)'}; "
                                "PEEK screw + ceramic ball ASSUMED (a stainless screw would add a large cold-node leak); thread, lock and range NOT designed"))
    return parts
