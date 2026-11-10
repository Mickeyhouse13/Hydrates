"""Real-time imaging architecture as SIMPLIFIED ENVELOPES: 50x objective (conservative 31 mm cylinder), oblique wide-field camera
(macro lens + body) and one oblique LED bar. Camera, relay optics and illumination hardware are UNKNOWN: these are placeholders.

Checks (on solids): the oblique chief-ray bundle and the LED bundle against the objective envelope and every physical part; the
lens/body/LED envelopes against everything; and whether transmitted (bottom) illumination can pass the cooled stack at all.
"""
from __future__ import annotations

import math

import cadquery as cq

from mh100.calculations import optics as o
from .common import Part, box, overlap_volume


def _along_axis_cylinder(d0, d1, diameter, deg_x):
    """Cylinder from distance d0 to d1 along +Z, then rotated about the X axis through the focus (origin) by deg_x."""
    wp = cq.Workplane("XY").circle(diameter / 2).extrude(d1 - d0).translate((0, 0, d0))
    return wp.rotate((0, 0, 0), (1, 0, 0), deg_x)


def _along_axis_box(d0, d1, sx, sy, deg_x):
    wp = box(-sx / 2, sx / 2, -sy / 2, sy / 2, d0, d1)
    return wp.rotate((0, 0, 0), (1, 0, 0), deg_x)


def build(p):
    if p.imaging_config != "full":
        return []
    parts = []
    R = p.obj_barrel_d / 2
    z0 = p.z_front_lens
    env = cq.Workplane("XY").add(cq.Solid.makeCylinder(R, o.OBJ_LENGTH_MM, cq.Vector(0, 0, z0), cq.Vector(0, 0, 1)))
    parts.append(Part("objective_50x_envelope", env, "stainless", "imaging", provisional=True,
                      notes="Olympus LCPLN50XIR as a 31 mm x 40.5 mm cylinder from the front-lens plane (nose profile unknown); shown at x = 0"))
    th = p.oblique_deg
    d = p.camera_wd_mm
    lens_d, lens_l = p.camera_lens
    parts.append(Part("widefield_lens", _along_axis_cylinder(d, d + lens_l, lens_d, -th), "aluminium", "imaging", provisional=True,
                      notes=f"macro/wide-field lens envelope at {th:.0f} deg from vertical (+Y side), WD {d:.0f} mm placeholder; lens and camera NOT selected"))
    bx, by, bz = p.camera_body
    parts.append(Part("widefield_camera_body", _along_axis_box(d + lens_l, d + lens_l + bz, bx, by, -th), "tec", "imaging", provisional=True,
                      notes="camera body envelope; sensor, pixel size, frame rate NOT selected; compatibility with the Raman microscope unchecked"))
    sx, sy, sz = p.led_size
    parts.append(Part("led_bar_oblique", _along_axis_box(p.led_dist_mm, p.led_dist_mm + sz, sx, sy, th_led(p)), "sensor", "imaging", provisional=True,
                      notes=f"oblique LED bar at {p.led_deg:.0f} deg from vertical (-Y side); stable adjustable illumination; epi-illumination through the objective is UNKNOWN"))
    return parts


def th_led(p):
    return p.led_deg          # +X rotation sends +Z toward -Y


def _bundle(p, deg_x, aperture_r, dist):
    """Converging cone: apex at the focus (origin), radius aperture_r at distance `dist` along the tilted axis, extended to dist."""
    cone = cq.Solid.makeCone(0.0, aperture_r, dist, pnt=cq.Vector(0, 0, 0), dir=cq.Vector(0, 0, 1))
    return cq.Workplane("XY").add(cone).rotate((0, 0, 0), (1, 0, 0), deg_x)


def imaging_checks(p, parts):
    """Dictionary of imaging feasibility results on the actual solids."""
    phys = [x for x in parts if x.role != "imaging" and not x.transparent and x.role != "reference"]
    obj = next((x for x in parts if x.name == "objective_50x_envelope"), None)
    out = {}
    # 1) oblique wide-field chief-ray bundle (+Y side, rotation -theta) vs physical parts and the objective envelope
    ray = _bundle(p, -p.oblique_deg, p.camera_aperture_r, p.camera_wd_mm)
    out["oblique_bundle_blocked_by"] = sorted({x.name for x in phys if overlap_volume(ray, x.wp) > 1e-4})
    out["oblique_bundle_hits_objective_envelope"] = bool(obj and overlap_volume(ray, obj.wp) > 1e-4)
    # 2) LED bundle (-Y side, rotation +theta)
    led = _bundle(p, p.led_deg, p.led_aperture_r, p.led_dist_mm)
    out["led_bundle_blocked_by"] = sorted({x.name for x in phys if overlap_volume(led, x.wp) > 1e-4})
    out["led_bundle_hits_objective_envelope"] = bool(obj and overlap_volume(led, obj.wp) > 1e-4)
    # 3) transmitted illumination from below: vertical ray through the capillary
    below = cq.Workplane("XY").circle(1.0).extrude(-60.0)
    out["transmission_from_below_blocked_by"] = sorted({x.name for x in phys if x.name not in ("capillary_silica", "capillary_coating") and overlap_volume(below, x.wp) > 1e-4})
    # 4) envelopes vs physical parts and each other
    out["imaging_envelope_overlaps"] = sorted({(a.name, b.name) for a in parts if a.role == "imaging" for b in parts if b is not a and overlap_volume(a.wp, b.wp) > 1e-4})
    return out
