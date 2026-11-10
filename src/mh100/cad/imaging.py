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


def objective_solid(z_front, x=0.0, profile=None):
    """Stepped rotational envelope of the LCPLN50XIR from the Olympus components guide drawing (o.OBJ_PROFILE_RH): Ø25 nose face, chamfer to
    Ø29.5 barrel, Ø31 collar, Ø28 upper body, Ø20.32 thread neck. The 17.7 mm front feature is NOT used; no nose-tip depth is invented."""
    pts = [(r, h + z_front) for r, h in (profile or o.OBJ_PROFILE_RH)]
    return cq.Workplane("XZ").polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0)).translate((x, 0, 0))


def build(p):
    if p.imaging_config == "none":
        return []
    parts = []
    nm = "objective_50x_envelope" if p.objective == "50x" else "objective_10x_envelope"
    parts.append(Part(nm, objective_solid(p.z_front_lens, 0.0, p.objective_profile), "stainless", "imaging", provisional=True,
                      notes=(f"Olympus LCPLN50XIR stepped envelope from the published drawing (front plane = cover top + conservative WD {p.obj_wd_min} mm; exact WD unverified); shown at x = 0"
                             if p.objective == "50x" else
                             f"Olympus MPlanN 10x envelope: PLACEHOLDER cylinder (assumed max diameter and parfocal length; no drawing); WD {p.obj_wd_min} mm published by Chen 2017")))
    if p.imaging_config != "full":
        return parts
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
    obj = next((x for x in parts if x.name.startswith("objective_")), None)
    out = {}
    if not any(x.name == "widefield_lens" for x in parts):
        out["transmission_from_below_blocked_by"] = sorted({x.name for x in phys if x.name not in ("capillary_silica", "capillary_coating") and overlap_volume(cq.Workplane("XY").circle(1.0).extrude(-60.0), x.wp) > 1e-4})
        out["note"] = "oblique camera and LED not in this configuration"
        return out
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
